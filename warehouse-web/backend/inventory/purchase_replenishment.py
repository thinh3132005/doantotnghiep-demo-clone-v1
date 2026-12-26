"""Calculate a purchase recommendation without reserving stock or creating a PO."""

from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, OuterRef, Prefetch, Subquery
from django.utils import timezone

from access_audit.models import AuditEntry

from .business_time import BUSINESS_TIMEZONE, business_date
from .models import (
    PurchaseOrder, PurchaseOrderLine, PurchaseOrderSupplierResponse, PurchaseReplenishmentPolicy, ReplenishmentProposal,
    StockTransfer, TransferAllocation,
)
from .qc import effective_policy
from .purchase_closure import net_received, closed_quantity
from .replenishment_preview import ZERO, allocate_surplus, preview_store_replenishment, read_central_capacity
from .transfers import amount, pending, text


@transaction.atomic
def configure_purchase_policy(*, source, product, effective_from, lead_time_days, minimum_order, pack_multiple, reason):
    if not source.is_central or type(lead_time_days) is not int or not 1 <= lead_time_days <= 30:
        raise ValidationError('Cần kho trung tâm và thời gian giao từ 1 đến 30 ngày.')
    values = {
        'lead_time_days': lead_time_days,
        'minimum_order': amount(minimum_order, product) if minimum_order is not None else None,
        'pack_multiple': amount(pack_multiple, product) if pack_multiple is not None else None,
        'reason': text(reason, 'Căn cứ cấu hình'),
    }
    policy, created = PurchaseReplenishmentPolicy.objects.get_or_create(
        source=source, product=product, effective_from=effective_from, defaults=values,
    )
    if not created and any(getattr(policy, key) != value for key, value in values.items()):
        raise ValidationError('Đã có phiên bản tại ngày này. Tạo phiên bản có ngày khác.')
    if created:
        AuditEntry.objects.create(
            system_actor='inventory.purchase_replenishment.configure', action='inventory.purchase_replenishment.policy_created',
            target_kind='PurchaseReplenishmentPolicy', target_id=str(policy.pk), location=source,
            before_state={}, after_state=_policy_snapshot(policy), reason=values['reason'],
        )
    return policy


def _policy_snapshot(policy):
    return {'id': policy.pk, 'effective_from': policy.effective_from.isoformat(),
            'lead_time_days': policy.lead_time_days,
            'minimum_order': str(policy.minimum_order) if policy.minimum_order is not None else None,
            'pack_multiple': str(policy.pack_multiple) if policy.pack_multiple is not None else None}


def _incoming_po(source, product, today, due):
    latest = PurchaseOrderSupplierResponse.objects.filter(order_id=OuterRef('order_id')).order_by('-recorded_at', '-pk')
    lines = PurchaseOrderLine.objects.filter(order__destination=source, order__status=PurchaseOrder.Status.APPROVED,
                                             product=product).select_related('order', 'closed_remainder').annotate(
        actual=net_received(),
        response_id=Subquery(latest.values('pk')[:1]), eta=Subquery(latest.values('expected_delivery_date')[:1]),
    ).order_by('pk')
    rows = []
    for line in lines:
        remaining = line.quantity - line.actual - closed_quantity(line)
        if remaining <= ZERO:
            continue
        rows.append({'line_id': line.pk, 'code': line.order.code, 'response_id': line.response_id,
                     'eta': line.eta.isoformat() if line.eta else None,
                     'remaining': str(remaining), 'counted': bool(line.eta and today <= line.eta <= due)})
    return rows


def planning_quantity_issue(policy, quantity):
    minimum = Decimal(policy.get('minimum_order') or '0')
    multiple = policy.get('pack_multiple')
    if quantity < minimum:
        return 'Lượng thấp hơn MOQ lập kế hoạch.'
    if multiple and quantity % Decimal(multiple):
        return 'Lượng không khớp bội đóng gói lập kế hoạch.'
    return None


def _demand_windows(snapshot):
    remaining = {row['store']: Decimal(row['remaining_shortfall']) for row in snapshot.get('allocations', [])}
    windows = {
        row['location_id']: (row['forecast']['window_start'], row['forecast']['window_end'])
        for row in snapshot.get('basis', []) if remaining.get(row['store'], ZERO) > ZERO
    }
    if Decimal(snapshot.get('calculation', {}).get('central_safety_gap', '0')) > ZERO:
        windows[None] = (snapshot['as_of'], snapshot['purchase_due'])
    return windows


def purchase_basis_expired(snapshot, today):
    windows = _demand_windows(snapshot)
    return bool(windows) and max(end for _, end in windows.values()) < today.isoformat()


def purchase_allocation_lines():
    return PurchaseOrderLine.objects.select_related('order', 'closed_remainder').annotate(
        received=net_received(),
    ).order_by('id')


def purchase_allocation_quantities(proposal, lines):
    approved = Decimal(proposal.accepted['quantity'])
    released = sum((closed_quantity(line) for line in lines), ZERO)
    allocated = sum((line.quantity for line in lines), ZERO) - released
    draft = sum((line.quantity for line in lines if line.order.status == PurchaseOrder.Status.DRAFT), ZERO)
    return {
        'approved': approved, 'allocated': allocated, 'draft': draft,
        'committed': allocated - draft, 'received': sum((line.received for line in lines), ZERO),
        'remaining': approved - allocated, 'released': released,
    }


def overlapping_purchase_proposals(source, product, snapshot, exclude_id=None):
    windows = _demand_windows(snapshot)
    if not windows:
        return []
    candidates = ReplenishmentProposal.objects.filter(
        source=source, product=product, kind=ReplenishmentProposal.Kind.PURCHASE,
        status__in=(ReplenishmentProposal.Status.PENDING, ReplenishmentProposal.Status.ACCEPTED),
    ).exclude(pk=exclude_id).prefetch_related(
        'destinations',
        Prefetch('purchase_order_lines', queryset=purchase_allocation_lines(), to_attr='allocation_lines'),
    ).order_by('pk')
    result = []
    for proposal in candidates:
        previous = _demand_windows(proposal.snapshot)
        if not any(start <= previous[point][1] and previous[point][0] <= end
                   for point, (start, end) in windows.items() if point in previous):
            continue
        if proposal.status == ReplenishmentProposal.Status.PENDING:
            result.append((proposal, 'Đề xuất chờ quyết định có nhu cầu giao nhau.'))
            continue
        amounts = purchase_allocation_quantities(proposal, proposal.allocation_lines)
        if amounts['remaining'] > ZERO or amounts['received'] < amounts['approved']:
            result.append((proposal, 'Đề xuất đã chấp nhận còn hạn mức hoặc còn lượng chưa nhận trong phạm vi nhu cầu giao nhau.'))
    return result


def _open_transfer_commitments(location, product, policy, today, window_end):
    statuses = (StockTransfer.Status.APPROVED, StockTransfer.Status.IN_TRANSIT,
                StockTransfer.Status.PARTIAL, StockTransfer.Status.REVIEW)
    rows = TransferAllocation.objects.filter(
        line__product=product, line__transfer__destination=location, line__transfer__status__in=statuses,
        quantity__gt=F('received') + F('closed_shortage'),
    ).select_related('line__transfer', 'lot').order_by('pk')
    expiry_policy = effective_policy(product, on_date=today)
    no_expiry = expiry_policy is not None and expiry_policy.expiry_mode == 'NOT_APPLICABLE'
    result = []
    for row in rows:
        transfer = row.line.transfer
        # The transfer document has no confirmed arrival date.
        dispatch = (timezone.localtime(transfer.dispatched_at, ZoneInfo(BUSINESS_TIMEZONE)).date()
                    if transfer.dispatched_at and transfer.status != StockTransfer.Status.APPROVED else None)
        eta = dispatch + timedelta(days=policy.lead_time_days) if dispatch else None
        sufficient_life = (no_expiry if row.lot.expires_on is None else row.lot.expires_on >= window_end)
        counted = bool(eta and today <= eta <= window_end and sufficient_life)
        result.append({'id': row.pk, 'code': transfer.code, 'status': transfer.status,
                       'quantity': str(pending(row)), 'counted': counted,
                       'estimated_arrival': eta.isoformat() if eta else None,
                       'expiry': row.lot.expires_on.isoformat() if row.lot.expires_on else None})
    return result


def _store_basis(store, product, today, purchase_lead):
    commitments = []

    def timed_incoming(policy, window_end):
        commitments.extend(_open_transfer_commitments(store.stock_location, product, policy, today, window_end))
        return sum((Decimal(row['quantity']) for row in commitments if row['counted']), ZERO)

    preview = preview_store_replenishment(
        store=store, product=product, as_of=today, purchase_lead=purchase_lead, timed_incoming=timed_incoming,
    )
    return {**preview, 'store_id': store.pk, 'location_id': store.stock_location_id,
            'transfer_commitments': commitments}


def preview_purchase(*, source, product, stores, as_of=None):
    today = as_of or business_date()
    step = product.quantity_step
    result = {'as_of': today.isoformat(), 'sku': product.sku, 'product_name': product.name,
              'unit': product.base_unit.code, 'quantity_step': str(step) if step else None,
              'location': source.code, 'source_kind': 'synthetic', 'basis': [], 'blockers': []}
    policy = PurchaseReplenishmentPolicy.objects.filter(
        source=source, product=product, effective_from__lte=today,
    ).order_by('-effective_from').first()
    if not step or not policy or not stores:
        return {**result, 'status': 'BLOCKED', 'blockers': [
            *([] if step else ['SKU chưa có bước lượng.']),
            *([] if policy else ['Chưa có chính sách kỳ giao mua tại kho trung tâm.']),
            *([] if stores else ['Chưa có cửa hàng thuộc phạm vi xem.']),
        ]}
    result['policy'] = _policy_snapshot(policy)
    due = today + timedelta(days=policy.lead_time_days)
    result['purchase_due'] = due.isoformat()
    result['basis'] = [_store_basis(store, product, today, policy.lead_time_days) for store in stores]
    latest_use = max((date.fromisoformat(row['forecast']['window_end']) for row in result['basis']
                      if row['status'] == 'READY'), default=due)
    capacity = read_central_capacity(source=source, product=product, as_of=today,
                                     usable_through=latest_use)
    result['source'] = capacity
    if capacity['status'] != 'READY':
        result['blockers'].append('Chưa có kế hoạch và tồn an toàn trung tâm đang hiệu lực.')
    elif Decimal(capacity['calculation']['planned_demand']) > ZERO:
        result['blockers'].append('Chưa xác minh nhu cầu kế hoạch trung tâm có trùng với nhu cầu các cửa hàng.')

    candidates = []
    for preview in result['basis']:
        store_code = preview['store']
        if preview['status'] != 'READY':
            labels = {'MISSING_POLICY': 'thiếu chính sách bổ sung cửa hàng',
                      'MISSING_FORECAST': 'thiếu dự báo giả lập',
                      'INSUFFICIENT_HISTORY': 'dự báo thiếu lịch sử',
                      'INSUFFICIENT_FORECAST_COVERAGE': 'dự báo chưa phủ kỳ mua và điều chuyển'}
            result['blockers'].append(f"{store_code}: {labels[preview['status']]}.")
            continue
        shortfall = Decimal(preview['calculation']['shortfall'])
        if shortfall and any(row['status'] == StockTransfer.Status.APPROVED for row in preview['transfer_commitments']):
            result['blockers'].append(f'{store_code}: có hàng đã giữ cho điều chuyển nhưng chưa xuất, chưa tính được ngày đến.')
        if shortfall:
            candidates.append(({
                'store': store_code, 'location': preview['location'],
                'projected_stockout': preview['projected_stockout'],
            }, shortfall))

    result['orders'] = _incoming_po(source, product, today, due)
    if capacity['status'] != 'READY' or any(row['status'] != 'READY' for row in result['basis']):
        return {**result, 'status': 'BLOCKED'}
    central = capacity['calculation']
    surplus = Decimal(central['surplus'])
    allocations, remaining = allocate_surplus(candidates, surplus, step)
    gap = sum((Decimal(row['remaining_shortfall']) for row in allocations), ZERO)
    source_gap = max(ZERO, Decimal(central['safety_stock']) - Decimal(central['eligible_available']))
    incoming = sum((Decimal(row['remaining']) for row in result['orders'] if row['counted']), ZERO)
    shortage = max(ZERO, gap + source_gap - incoming)
    moq = policy.minimum_order or ZERO
    multiple = policy.pack_multiple or step
    if moq % step or multiple % step:
        return {**result, 'status': 'BLOCKED', 'blockers': ['MOQ hoặc bội đóng gói không còn khớp bước lượng SKU.']}
    proposed = ((max(shortage, moq) / multiple).to_integral_value(rounding=ROUND_CEILING) * multiple
                if shortage else ZERO)
    if proposed >= Decimal('1000000000000'):
        result['blockers'].append('Lượng đề xuất vượt miền số lượng được hỗ trợ.')
    status = 'BLOCKED' if result['blockers'] else 'READY' if proposed else 'NO_SHORTAGE'
    return {**result, 'status': status, 'allocations': allocations,
            'calculation': {key: str(value) for key, value in {
                'store_shortfall': sum((row[1] for row in candidates), ZERO), 'allocated': surplus - remaining,
                'after_allocation': gap, 'central_safety_gap': source_gap, 'confirmed_po': incoming,
                'shortage': shortage, 'proposed': proposed,
            }.items()}}
