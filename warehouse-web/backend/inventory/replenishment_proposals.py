"""Versioned replenishment decisions. Transfer approval owns the stock hold."""

import hashlib
import json
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from access_audit.models import AuditEntry, StaffLocationGrant, StaffProfile
from access_audit.policy import has_action_at_location
from sales.models import Product

from .business_time import business_date
from .models import (
    InventoryCommandResult, PurchaseOrder, ReplenishmentProposal, ReplenishmentTransferDraft,
    StockLocation, StockPosition, Store,
)
from .location_activity import require_active_locations
from .permissions import can_view_stock
from .purchase_replenishment import overlapping_purchase_proposals, planning_quantity_issue, preview_purchase
from .replenishment_preview import preview_central_allocation, read_central_capacity
from .transfer_permissions import allowed as transfer_allowed
from .transfers import amount, execute as execute_transfer, text


CREATE = 'inventory.replenishment.create'
REVIEW = 'inventory.replenishment.review'
Status = ReplenishmentProposal.Status
Kind = ReplenishmentProposal.Kind


class StaleProposal(Exception):
    def __init__(self, changes):
        self.changes = changes


def can_act(actor, action, source, destinations):
    profiles = (StaffProfile.MANAGEMENT,) if action == REVIEW else (StaffProfile.POINT_OPERATIONS, StaffProfile.MANAGEMENT)
    return all(can_view_stock(actor, point) and any(has_action_at_location(actor, p, action, point) for p in profiles)
               for point in [source, *destinations])


def visible_stores(actor, *, lock=False):
    scope = StaffLocationGrant.objects.filter(user=actor).values('location_id')
    stores = Store.objects.filter(stock_location_id__in=scope, stock_location__is_central=False, stock_location__is_active=True)
    if lock:
        stores = stores.select_for_update(of=("self",))
    return [store for store in stores.select_related('stock_location').order_by('pk')
            if can_view_stock(actor, store.stock_location)]


def can_read(actor, proposal):
    return all(can_view_stock(actor, point) for point in [proposal.source, *proposal.destinations.all()])


def purchase_conflict_messages(actor, source, product, snapshot, exclude_id=None):
    return list(dict.fromkeys(
        f'#{item.pk}: {reason}' if can_read(actor, item) else f'{reason} Hồ sơ thuộc phạm vi khác.'
        for item, reason in overlapping_purchase_proposals(source, product, snapshot, exclude_id)
    ))


def _lock_positions(product, points):
    list(StockPosition.objects.select_for_update(of=('self',)).filter(
        location_id__in=points, lot__product=product,
    ).order_by('pk').values_list('pk', flat=True))


def _calculate(source, product, stores, kind):
    if kind == Kind.PURCHASE:
        # Receipts lock the PO before stock positions.
        list(PurchaseOrder.objects.select_for_update(of=('self',)).filter(
            destination=source, lines__product=product,
        ).order_by('pk').values_list('pk', flat=True))
    _lock_positions(product, [source.pk, *(store.stock_location_id for store in stores)])
    if kind == Kind.PURCHASE:
        return preview_purchase(source=source, product=product, stores=stores)
    return preview_central_allocation(source=source, product=product, stores=stores, include_basis=True)


def _original_stores(proposal):
    mappings = {row['store_id']: row['location_id'] for row in proposal.snapshot['basis']}
    stores = list(Store.objects.select_for_update(of=('self',)).filter(
        pk__in=mappings,
    ).select_related('stock_location').order_by('pk'))
    if {store.pk: store.stock_location_id for store in stores} != mappings:
        raise StaleProposal(['Ánh xạ cửa hàng–điểm tồn đã đổi. Cần lập hồ sơ với phạm vi hiện tại.'])
    return stores


def _changes(original, current):
    if 'source_kind' in original:
        labels = {
            'as_of': 'Ngày nghiệp vụ', 'source': 'Kế hoạch, tồn hoặc lượng cam kết tại trung tâm',
            'policy': 'Chính sách mua bổ sung', 'quantity_step': 'Bước lượng SKU',
            'basis': 'Dự báo, chính sách, tồn hoặc điều chuyển của cửa hàng',
            'orders': 'PO đang về hoặc phản hồi nhà cung cấp', 'calculation': 'Lượng mua cần bổ sung',
        }
        return ([label for key, label in labels.items() if original.get(key) != current.get(key)]
                if current['status'] == 'READY' else current['blockers'] or ['Không còn thiếu hụt cần mua.'])
    if current['status'] != 'READY':
        return [{'MISSING_PLAN': 'Kế hoạch bảo vệ nguồn không còn hiệu lực.',
                 'MISSING_QUANTITY_STEP': 'SKU không còn bước lượng hợp lệ.'}[current['status']]]
    labels = {
        'as_of': 'Ngày nghiệp vụ', 'source': 'Kế hoạch hoặc lượng dư tại nguồn',
        'quantity_step': 'Bước lượng SKU', 'basis': 'Dự báo, chính sách hoặc vị thế tồn tại cửa hàng',
        'allocations': 'Thứ tự ưu tiên hoặc hạn mức phân bổ',
    }
    return [label for key, label in labels.items() if original.get(key) != current.get(key)]


def _audit(actor, item, action, before, after, reason):
    AuditEntry.objects.create(actor=actor, action=f'inventory.replenishment.{action}',
                              target_kind='ReplenishmentProposal', target_id=str(item.pk),
                              location=item.source, before_state=before, after_state=after, reason=reason)


def _save(actor, source, product, stores, snapshot, kind, previous=None):
    if kind == Kind.PURCHASE:
        if snapshot['status'] != 'READY':
            raise ValidationError(snapshot['blockers'] or ['Không có thiếu hụt cần mua.'])
        amount(snapshot['calculation']['proposed'], product)
    elif snapshot['status'] != 'READY' or not any(Decimal(row['allocated']) for row in snapshot['allocations']):
        raise ValidationError('Cần căn cứ hợp lệ và ít nhất một dòng có lượng phân bổ dương.')
    if kind == Kind.TRANSFER:
        for row in snapshot['allocations']:
            amount(row['allocated'], product, zero=True)
    item = ReplenishmentProposal.objects.create(
        source=source, product=product, snapshot=snapshot, created_by=actor, previous=previous, kind=kind,
    )
    item.destinations.set(store.stock_location_id for store in stores)
    _audit(actor, item, 'created', {}, {'status': item.status, 'kind': kind},
           'Lưu căn cứ mua bổ sung.' if kind == Kind.PURCHASE else 'Lưu căn cứ phân bổ theo SKU.')
    return item


def _decide(actor, item, action, data, current):
    reason = text(data.get('reason'), 'Lý do')
    if action != 'reject':
        if changes := _changes(item.snapshot, current):
            raise StaleProposal(changes)
        if item.kind == Kind.PURCHASE:
            proposed = item.snapshot['calculation']['proposed']
            quantity = amount(data.get('quantity', proposed), item.product)
            policy = item.snapshot['policy']
            if quantity > Decimal(proposed):
                raise ValidationError('Lượng quyết định vượt đề xuất.')
            if issue := planning_quantity_issue(policy, quantity):
                raise ValidationError(issue)
            item.accepted = {'quantity': str(quantity)}
        else:
            item.accepted = _accepted_transfer(item, data)
    item.status = Status.REJECTED if action == 'reject' else Status.ACCEPTED
    item.reviewed_by = actor
    item.reviewed_at = timezone.now()
    item.reason = reason
    item.save(update_fields=['status', 'accepted', 'reviewed_by', 'reviewed_at', 'reason'])
    _audit(actor, item, 'decided', {'status': Status.PENDING},
           {'status': item.status, 'accepted': item.accepted}, reason)


def _accepted_transfer(item, data):
    reductions = data.get('quantities', {})
    limits = {row['store']: row['allocated'] for row in item.snapshot['allocations']}
    if not isinstance(reductions, dict) or reductions.keys() - limits.keys():
        raise ValidationError('Dòng điều chỉnh không có trong đề xuất.')
    accepted = {}
    for store, limit in limits.items():
        quantity = amount(reductions.get(store, limit), item.product, zero=True)
        if quantity > Decimal(limit):
            raise ValidationError('Chỉ được giảm lượng so với phân bổ gốc.')
        accepted[store] = format(quantity, 'f')
    if not any(Decimal(value) for value in accepted.values()):
        raise ValidationError('Cần lượng chấp nhận dương. Chọn từ chối nếu không duyệt dòng nào.')
    return accepted


def _draft(actor, item, destination, event_id):
    if item.status != Status.ACCEPTED:
        raise ValidationError('Chỉ lập phiếu nháp từ đề xuất đã chấp nhận.')
    row = next((row for row in item.snapshot['basis'] if row['location_id'] == destination.pk), None)
    accepted = item.accepted.get(row['store']) if row else None
    if not accepted or Decimal(accepted) <= 0:
        raise ValidationError('Điểm nhận chưa có lượng được chấp nhận.')
    existing = item.drafts.filter(destination=destination).first()
    if existing:
        return existing.transfer_id
    from .counter_demand import require_pos_basis
    require_pos_basis(item, new_draft_at=business_date())
    _original_stores(item)
    require_active_locations([destination.pk])
    _lock_positions(item.product, [item.source_id])
    capacity = read_central_capacity(source=item.source, product=item.product, as_of=business_date())
    if capacity['status'] != 'READY' or Decimal(capacity['calculation']['surplus']) < Decimal(accepted):
        raise StaleProposal(['Kho trung tâm không còn đủ lượng dư cho dòng đã chấp nhận.'])
    result = execute_transfer(actor=actor, action='create', event_id=f'proposal:{item.pk}:{destination.pk}:{event_id}'[:128],
                              data={'code': f'RP-{item.pk}-{destination.pk}', 'destination': destination.code,
                                    'reason': f'Từ đề xuất bổ sung #{item.pk}',
                                    'lines': [{'sku': item.product.sku, 'quantity': accepted}]})
    transfer_id = result['transfer_id']
    ReplenishmentTransferDraft.objects.create(proposal=item, destination=destination, transfer_id=transfer_id)
    _audit(actor, item, 'draft_created', {}, {'transfer_id': transfer_id}, 'Lập phiếu điều chuyển nháp.')
    return transfer_id


@transaction.atomic
def execute(*, actor, action, event_id, data, kind=Kind.TRANSFER):
    if kind not in Kind.values or action not in ('create', 'refresh', 'accept', 'reject', 'draft'):
        raise ValidationError('Thao tác không hợp lệ.')
    if kind == Kind.PURCHASE and action == 'draft':
        raise ValidationError('Lập PO thực hiện riêng theo quy trình Mua hàng.')
    # Serialize decisions without blocking foreign-key checks from newly created POs.
    source = StockLocation.objects.select_for_update(no_key=True).filter(is_central=True).first()
    if source is None or not can_view_stock(actor, source):
        raise PermissionError('Không có quyền xem tồn tại kho trung tâm.')
    item = None
    destination = None
    if action == 'create':
        product = Product.objects.select_related('base_unit').filter(
            sku__iexact=text(data.get('sku'), 'SKU', 128),
        ).first()
        if product is None:
            raise ValidationError('Không tìm thấy SKU.')
        stores = visible_stores(actor, lock=True)
        if not stores or not can_act(actor, CREATE, source, [store.stock_location for store in stores]):
            raise PermissionError('Cần quyền lập đề xuất ở nguồn và các điểm đích.')
    else:
        item_id = data.get('id')
        if type(item_id) is not int or not 0 < item_id < 2**63:
            raise ValidationError('Mã hồ sơ không hợp lệ.')
        item = ReplenishmentProposal.objects.select_for_update(of=('self',)).select_related(
            'source', 'product__base_unit',
        ).prefetch_related('destinations').filter(pk=item_id, source=source, kind=kind).first()
        if item is None or not can_read(actor, item):
            raise PermissionError('Hồ sơ không thuộc phạm vi.')
        if action == 'refresh':
            if not can_act(actor, CREATE, source, list(item.destinations.all())):
                raise PermissionError('Cần quyền lập đề xuất ở nguồn và các điểm đích.')
        elif action in ('accept', 'reject'):
            if item.created_by_id == actor.pk or not can_act(actor, REVIEW, source, list(item.destinations.all())):
                raise PermissionError('Cần quản lý có quyền tại toàn bộ phạm vi và khác người lập.')
        elif action == 'draft':
            code = text(data.get('destination'), 'Điểm đích', 128)
            destination = next((point for point in item.destinations.all() if point.code == code), None)
            if destination is None or not transfer_allowed(actor, 'create', source):
                raise PermissionError('Không có quyền lập phiếu điều chuyển cho dòng này.')
        else:
            raise ValidationError('Thao tác không hợp lệ.')

    event = text(event_id, 'Mã yêu cầu', 128)
    digest = hashlib.sha256(json.dumps([action, data], sort_keys=True).encode()).hexdigest()
    command, created = InventoryCommandResult.objects.get_or_create(
        source=f'replenishment:{actor.pk}' if kind == Kind.TRANSFER else f'purchase-replenishment:{actor.pk}',
        event_id=event, defaults={'operation': action, 'payload_hash': digest},
    )
    if not created:
        if command.payload_hash != digest:
            raise ValidationError('Mã yêu cầu đã dùng với nội dung khác.')
        if command.result.get('blocked'):
            if {store.stock_location_id for store in stores} != set(command.result['locations']):
                raise PermissionError('Phạm vi đã thay đổi. Hãy gửi yêu cầu xem trước mới.')
            return command.result
        original_result = ReplenishmentProposal.objects.get(pk=command.result['id'])
        if not can_read(actor, original_result):
            raise PermissionError('Hồ sơ không thuộc phạm vi.')
        return command.result
    result = {}
    if action == 'create':
        require_active_locations([store.stock_location_id for store in stores])
        snapshot = _calculate(source, product, stores, kind)
        if kind == Kind.PURCHASE and snapshot['status'] == 'READY':
            conflicts = purchase_conflict_messages(actor, source, product, snapshot)
            if conflicts:
                snapshot = {**snapshot, 'status': 'BLOCKED', 'blockers': conflicts}
        if kind == Kind.PURCHASE and snapshot['status'] == 'BLOCKED':
            command.result = {'blocked': True, 'locations': [store.stock_location_id for store in stores],
                              'blockers': snapshot['blockers']}
            command.save(update_fields=['result'])
            AuditEntry.objects.create(
                actor=actor, action='inventory.purchase_replenishment.blocked', target_kind='InventoryCommandResult',
                target_id=str(command.pk), location=source, before_state={}, after_state=snapshot,
                reason='; '.join(snapshot['blockers']),
            )
            return command.result
        item = _save(actor, source, product, stores, snapshot, kind)
    elif action == 'draft':
        result['transfer_id'] = _draft(actor, item, destination, digest)
    else:
        if item.status != Status.PENDING:
            raise ValidationError('Hồ sơ đã có quyết định hoặc đã thay phiên bản.')
        if action == 'reject':
            _decide(actor, item, action, data, None)
        else:
            stores = _original_stores(item)
            require_active_locations([store.stock_location_id for store in stores])
            current = _calculate(source, item.product, stores, kind)
            if kind == Kind.PURCHASE and current['status'] == 'READY':
                conflicts = purchase_conflict_messages(actor, source, item.product, current, exclude_id=item.pk)
                if conflicts:
                    raise StaleProposal(conflicts)
            if action == 'refresh':
                if not _changes(item.snapshot, current):
                    raise ValidationError('Căn cứ vẫn còn hiệu lực.')
                revision = _save(actor, source, item.product, stores, current, kind, previous=item)
                item.status = Status.SUPERSEDED
                item.save(update_fields=['status'])
                _audit(actor, item, 'superseded', {'status': Status.PENDING},
                       {'status': item.status, 'revision_id': revision.pk}, 'Tính lại căn cứ đã thay đổi.')
                item = revision
            else:
                _decide(actor, item, action, data, current)
    command.result = {'id': item.pk, **result}
    command.save(update_fields=['result'])
    return command.result
