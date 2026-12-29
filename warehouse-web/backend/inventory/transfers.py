"""Transactional central-to-store transfers; all stock writes use the shared ledger."""
import hashlib
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from access_audit.models import AuditEntry
from sales.models import Product
from sales.quantities import validate_sku_quantity
from .business_time import business_date
from .ledger import apply_stock_change
from .location_activity import require_active_locations
from .models import (StockLocation, Store, StockPosition, QCDecision, InventoryCommandResult,
    StockTransfer, TransferLine, TransferAllocation, TransferSourcePlan, TransferReceipt, TransferReceiptLine, TransferIssue)
from .qc import effective_policy
from .transfer_permissions import allowed, require

ZERO = Decimal('0')
SHIPPED = ['IN_TRANSIT', 'PARTIAL', 'REVIEW']


def text(value, label, limit=4000):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValidationError(f'{label} không hợp lệ.')
    return value.strip()


def amount(value, product=None, zero=False):
    if not isinstance(value, str):
        raise ValidationError('Lượng phải là chuỗi thập phân theo đơn vị cơ sở.')
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise ValidationError('Lượng không hợp lệ.') from error
    if not result.is_finite() or result < ZERO or (not zero and result == ZERO) or result >= Decimal('1000000000000') or result.as_tuple().exponent < -6:
        raise ValidationError('Lượng ngoài miền hợp lệ NUMERIC(18,6).')
    if product and result:
        validate_sku_quantity(product, result)
    return result


def audit(actor, action, target, before, after, reason, location):
    AuditEntry.objects.create(actor=actor, action='inventory.transfer.' + action,
        target_kind=type(target).__name__, target_id=str(target.pk), location=location,
        before_state=before, after_state=after, reason=reason)


def pending(allocation):
    return allocation.quantity - allocation.received - allocation.closed_shortage


def effective_source_plans(source, today):
    return TransferSourcePlan.objects.filter(source=source, effective_from__lte=today).filter(
        Q(effective_until__isnull=True) | Q(effective_until__gte=today)).order_by('-effective_from', '-pk')


def effective_source_plan(product, source, *, as_of=None):
    return effective_source_plans(source, as_of or business_date()).filter(product=product).first()


def source_plan(product, source):
    plan = effective_source_plan(product, source)
    if plan is None:
        raise ValidationError(f'{product.sku}: chưa có kế hoạch và tồn an toàn hiệu lực bảo vệ nguồn.')
    return plan


def valid_lot(lot, *, as_of=None):
    policy = effective_policy(lot.product, on_date=as_of)
    if policy is None or not lot.supplier_lot_code:
        return False
    if lot.expires_on is not None and lot.expires_on < (as_of or business_date()):
        return False
    if policy.expiry_mode == 'REQUIRED' and lot.expires_on is None:
        return False
    if not QCDecision.objects.filter(part__lot=lot, outcome='RELEASE').exists():
        return False
    return True


def lock_source_positions(source, **filters):
    # Same stable position lock order as the Sales ledger contract.
    return list(StockPosition.objects.select_for_update(of=('self',)).filter(
        location=source, **filters).select_related('lot__product').order_by('pk'))


def source_stock(source, product):
    return [position for position in lock_source_positions(source, lot__product=product) if valid_lot(position.lot)]


def protection(source, product, positions, quantity, own_hold=ZERO):
    plan = source_plan(product, source)
    available = sum((p.available for p in positions), ZERO) + own_hold
    floor = plan.planned_demand + plan.safety_stock
    if available - quantity < floor:
        raise ValidationError(f'{product.sku}: không đủ lượng khả dụng sau khi bảo vệ nhu cầu kế hoạch và tồn an toàn.')
    return {'plan_id': plan.pk, 'planned_demand': str(plan.planned_demand), 'safety_stock': str(plan.safety_stock),
        'available_before': str(available), 'requested': str(quantity), 'business_date': business_date().isoformat(), 'basis': 'MANUAL_DISTRIBUTION_PLAN'}


def update_state(transfer):
    allocations = list(TransferAllocation.objects.filter(line__transfer=transfer))
    if any(pending(row) for row in allocations):
        state = 'PARTIAL' if any(row.received or row.closed_shortage for row in allocations) else 'IN_TRANSIT'
    elif transfer.issues.filter(resolved_at__isnull=True).exists():
        state = 'REVIEW'
    else:
        state = 'CLOSED' if any(row.closed_shortage for row in allocations) else 'COMPLETED'
    transfer.status = state
    transfer.save(update_fields=['status'])


def _configure(actor, data, source):
    product = Product.objects.filter(sku__iexact=text(data.get('sku'), 'SKU', 128)).first()
    if product is None:
        raise ValidationError('SKU không tồn tại trong danh mục chung.')
    start = parse_date(data.get('effective_from', ''))
    end = parse_date(data['effective_until']) if data.get('effective_until') else None
    if start is None or start < business_date() or (data.get('effective_until') and end is None) or end and end < start:
        raise ValidationError('Hiệu lực phải từ hôm nay hoặc tương lai, ngày kết thúc không trước ngày bắt đầu.')
    plan = TransferSourcePlan.objects.create(source=source, product=product,
        planned_demand=amount(data.get('planned_demand'), product, zero=True), safety_stock=amount(data.get('safety_stock'), product, zero=True),
        effective_from=start, effective_until=end, reason=text(data.get('reason'), 'Lý do'), created_by=actor)
    amount(str(plan.planned_demand + plan.safety_stock), product, zero=True)
    audit(actor, 'plan.created', plan, {}, {'sku': product.sku, 'planned_demand': str(plan.planned_demand), 'safety_stock': str(plan.safety_stock), 'effective_from': start.isoformat(), 'effective_until': end.isoformat() if end else None}, plan.reason, source)
    return plan


def _create(actor, data, source):
    if 'source' in data and text(data['source'], 'Điểm xuất', 128).casefold() != source.code.casefold():
        raise ValidationError('Tuyến hiện tại chỉ hỗ trợ xuất từ kho trung tâm.')
    destination = StockLocation.objects.filter(code__iexact=text(data.get('destination'), 'Điểm nhận', 128), store__isnull=False, is_central=False).first()
    if destination is None:
        raise ValidationError('Đích phải là điểm tồn cửa hàng đã ánh xạ.')
    # Creating a route requires assigned scope at both ends, without implicitly granting receipt rights.
    from .warehouse_access import points_for, route_points
    if not (points_for(actor).filter(pk=destination.pk).exists()
            or route_points(actor, source, lock=True).filter(pk=destination.pk).exists()):
        raise PermissionError('Chưa được phân công phạm vi điểm nhận để lập tuyến này.')
    require_active_locations([source.pk, destination.pk])
    if not StockLocation.objects.filter(pk=destination.pk, code__iexact=data['destination'].strip(), store__isnull=False).exists():
        raise ValidationError('Điểm nhận đã thay đổi. Hãy tra cứu lại.')
    rows = data.get('lines')
    if not isinstance(rows, list) or not rows:
        raise ValidationError('Cần ít nhất một dòng SKU.')
    code = text(data.get('code'), 'Mã phiếu', 128)
    if StockTransfer.objects.filter(code__iexact=code).exists():
        raise ValidationError('Mã phiếu đã tồn tại, kiểm tra kết quả trước khi gửi lại.')
    transfer = StockTransfer.objects.create(code=code, source=source, destination=destination, created_by=actor, reason=text(data.get('reason'), 'Lý do'))
    seen, lines, catalog_quantities = set(), [], {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValidationError('Dòng SKU không hợp lệ.')
        product = Product.objects.filter(sku__iexact=text(row.get('sku'), 'SKU', 128)).first()
        if product is None or product.pk in seen:
            raise ValidationError('SKU chưa có hoặc bị lặp trên phiếu.')
        seen.add(product.pk)
        quantity = amount(row.get('quantity'), product)
        if 'catalog_product_id' in row:
            identity = row['catalog_product_id']
            if type(identity) is not int or identity != product.pk:
                raise ValidationError('SKU đã thay đổi. Hãy tra cứu lại sản phẩm.')
            catalog_quantities[product] = quantity
        lines.append((product, quantity))
    if catalog_quantities:
        eligible = defaultdict(list)
        for position in lock_source_positions(source, lot__product__in=catalog_quantities):
            if valid_lot(position.lot):
                eligible[position.lot.product_id].append(position)
        for product, quantity in catalog_quantities.items():
            protection(source, product, eligible[product.pk], quantity)
    for product, quantity in lines:
        TransferLine.objects.create(transfer=transfer, product=product, quantity=quantity)
    audit(actor, 'created', transfer, {}, {'status': transfer.status, 'destination': destination.code}, transfer.reason, source)
    return transfer


def _approve(actor, data, transfer):
    from .counter_demand import require_pos_basis
    from .models import ReplenishmentTransferDraft
    link = ReplenishmentTransferDraft.objects.filter(transfer=transfer).select_related('proposal').first()
    if link:
        require_pos_basis(link.proposal)
    if transfer.status != 'DRAFT' or transfer.created_by_id == actor.pk:
        raise ValidationError('Chỉ người khác được duyệt phiếu đang chờ.')
    list(StockPosition.objects.select_for_update().filter(location=transfer.source).order_by('pk'))
    snapshot = {}
    for line in transfer.lines.select_related('product').order_by('product_id'):
        positions = source_stock(transfer.source, line.product)
        snapshot[line.product.sku] = protection(transfer.source, line.product, positions, line.quantity)
        needed = line.quantity
        for position in sorted(positions, key=lambda p: (p.lot.expires_on is None, p.lot.expires_on or business_date(), p.lot_id)):
            held = min(needed, position.available)
            if held <= ZERO:
                continue
            TransferAllocation.objects.create(line=line, lot=position.lot, quantity=held)
            apply_stock_change(location=transfer.source, lot=position.lot, reserved_delta=held, actor=actor, reason='Giữ cho điều chuyển ' + transfer.code, reference='TRANSFER:' + str(transfer.pk))
            needed -= held
            if needed == ZERO:
                break
        if needed:
            raise ValidationError('Không phân bổ đủ toàn phiếu.')
    transfer.status, transfer.approved_by, transfer.approved_at = 'APPROVED', actor, timezone.now()
    transfer.protection_snapshot = snapshot
    transfer.save(update_fields=['status','approved_by','approved_at','protection_snapshot'])
    audit(actor, 'approved', transfer, {'status': 'DRAFT'}, {'status': transfer.status, 'protection': snapshot}, text(data.get('reason'), 'Lý do duyệt'), transfer.source)
    return transfer


def _dispatch(actor, data, transfer):
    from .counter_demand import require_pos_basis
    from .models import ReplenishmentTransferDraft
    link = ReplenishmentTransferDraft.objects.filter(transfer=transfer).select_related('proposal').first()
    if link:
        require_pos_basis(link.proposal)
    if transfer.status != 'APPROVED':
        raise ValidationError('Chỉ xuất phiếu đã duyệt và giữ đủ hàng.')
    list(StockPosition.objects.select_for_update().filter(location=transfer.source).order_by('pk'))
    snapshots = {}
    for line in transfer.lines.select_related('product').order_by('product_id'):
        positions = source_stock(transfer.source, line.product)
        allocations = list(line.allocations.select_related('lot__product').order_by('lot_id'))
        available_ids = {p.lot_id for p in positions}
        if any(a.lot_id not in available_ids for a in allocations) or sum((a.quantity for a in allocations), ZERO) != line.quantity:
            raise ValidationError('Lô đã giữ không còn hợp lệ; chưa xuất, không tự thay lô.')
        snapshots[line.product.sku] = protection(transfer.source, line.product, positions, line.quantity, own_hold=line.quantity)
        for allocation in allocations:
            apply_stock_change(location=transfer.source, lot=allocation.lot, physical_delta=-allocation.quantity, reserved_delta=-allocation.quantity, actor=actor, reason=text(data.get('reason'), 'Lý do xuất'), reference='TRANSFER:' + str(transfer.pk))
    transfer.status, transfer.dispatched_by, transfer.dispatched_at = 'IN_TRANSIT', actor, timezone.now()
    transfer.save(update_fields=['status','dispatched_by','dispatched_at'])
    audit(actor, 'dispatched', transfer, {'status': 'APPROVED'}, {'status': transfer.status, 'protection': snapshots}, text(data.get('reason'), 'Lý do xuất'), transfer.source)
    return transfer


def _cancel(actor, data, transfer):
    if transfer.status not in ['DRAFT', 'APPROVED']:
        raise ValidationError('Không hủy/đảo xuất phiếu đã vận chuyển.')
    if data.get('action') == 'reject' and transfer.status != 'DRAFT':
        raise ValidationError('Chỉ từ chối phiếu đang chờ duyệt; phiếu đã duyệt dùng hủy trước xuất.')
    old = transfer.status
    if old == 'APPROVED':
        list(StockPosition.objects.select_for_update().filter(location=transfer.source, lot_id__in=TransferAllocation.objects.filter(line__transfer=transfer).values('lot_id')).order_by('pk'))
        for a in TransferAllocation.objects.filter(line__transfer=transfer).select_related('lot__product'):
            apply_stock_change(location=transfer.source, lot=a.lot, reserved_delta=-a.quantity, actor=actor, reason=text(data.get('reason'), 'Lý do hủy'), reference='TRANSFER:' + str(transfer.pk))
    transfer.status = 'REJECTED' if data.get('action') == 'reject' else 'CANCELLED'
    transfer.save(update_fields=['status'])
    audit(actor, 'cancelled', transfer, {'status': old}, {'status': transfer.status}, text(data.get('reason'), 'Lý do'), transfer.source)
    return transfer


def _receive(actor, data, transfer):
    if transfer.status not in SHIPPED:
        raise ValidationError('Chưa xuất hoặc phiếu đã kết thúc.')
    rows = data.get('lines')
    if not isinstance(rows, list) or not rows:
        raise ValidationError('Cần dòng thực nhận.')
    code = text(data.get('code'), 'Mã phiếu nhận', 128)
    if TransferReceipt.objects.filter(code__iexact=code).exists():
        raise ValidationError('Mã phiếu nhận đã có; không ghi trùng.')
    reason = text(data.get('reason'), 'Lý do nhận')
    allocations = {a.pk: a for a in TransferAllocation.objects.select_for_update().filter(line__transfer=transfer).select_related('lot__product').order_by('pk')}
    list(StockPosition.objects.select_for_update().filter(location=transfer.destination, lot_id__in=[a.lot_id for a in allocations.values()]).order_by('pk'))
    receipt = TransferReceipt.objects.create(code=code, transfer=transfer, received_by=actor, reason=reason)
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValidationError('Dòng nhận không hợp lệ.')
        key = row.get('allocation_id')
        if type(key) is not int and not (isinstance(key, str) and key.isascii() and key.isdecimal()):
            raise ValidationError('Mã phân bổ không hợp lệ.')
        if len(str(key)) > 19:
            raise ValidationError('Mã phân bổ không hợp lệ.')
        allocation = allocations.get(int(key))
        if allocation is None or allocation.pk in seen:
            raise ValidationError('Phân bổ không thuộc phiếu hoặc bị lặp.')
        product = allocation.lot.product
        expected = {'sku': product.sku, 'unit': product.base_unit.code, 'lot_id': allocation.lot_id,
                    'lot_code': allocation.lot.supplier_lot_code,
                    'expires_on': allocation.lot.expires_on.isoformat() if allocation.lot.expires_on else None}
        scoped = 'store_code' in data or 'stock_location_code' in data
        if any((scoped or key in row) and (key not in row or type(row[key]) is not type(value)
                or row[key] != value) for key, value in expected.items()):
            raise ValidationError('SKU, đơn vị, lô hoặc hạn không khớp phân bổ.')
        seen.add(allocation.pk)
        good = amount(row.get('good'), allocation.lot.product, zero=True)
        damaged = amount(row.get('damaged'), allocation.lot.product, zero=True)
        total = good + damaged
        if total <= ZERO or total > pending(allocation):
            raise ValidationError('Thực nhận phải dương và không vượt lượng đã xuất còn lại.')
        expired = allocation.lot.expires_on is not None and allocation.lot.expires_on < business_date()
        if expired:
            damaged, good = total, ZERO
        TransferReceiptLine.objects.create(receipt=receipt, allocation=allocation, good=good, damaged=damaged)
        apply_stock_change(location=transfer.destination, lot=allocation.lot, physical_delta=total, quarantined_delta=damaged, actor=actor, reason=reason, reference='TRANSFER-RECEIPT:' + str(receipt.pk))
        allocation.received += total
        allocation.save(update_fields=['received'])
        if damaged:
            TransferIssue.objects.create(transfer=transfer, allocation=allocation, kind='DAMAGE', quantity=damaged, observed_sku=allocation.lot.product.sku, quantity_unit=allocation.lot.product.base_unit.code, holding_location=transfer.destination.code, description=('Quá hạn khi thực nhận. ' if expired else 'Hàng hỏng thực nhận. ') + reason, recorded_by=actor)
    update_state(transfer)
    audit(actor, 'received', receipt, {}, {'transfer': transfer.code, 'status': transfer.status}, reason, transfer.destination)
    return receipt


def _issue(actor, data, transfer):
    if transfer.status not in SHIPPED:
        raise ValidationError('Chỉ ghi sai lệch khi phiếu đang được nhận/đối soát.')
    kind = data.get('kind')
    if kind not in ['SHORTAGE','EXCESS','WRONG_SKU']:
        raise ValidationError('Lỗi hỏng được ghi từ dòng thực nhận; chọn thiếu/thừa/sai SKU.')
    allocation = None
    if kind == 'SHORTAGE':
        allocation = TransferAllocation.objects.select_for_update().filter(pk=data.get('allocation_id'), line__transfer=transfer).select_related('lot__product').first()
        if allocation is None:
            raise ValidationError('Thiếu cần xác định dòng lô đã xuất.')
    quantity = amount(data.get('quantity'), allocation.lot.product if allocation else None)
    if allocation and quantity > pending(allocation):
        raise ValidationError('Lượng thiếu vượt phần chưa nhận.')
    item = TransferIssue.objects.create(transfer=transfer, allocation=allocation, kind=kind, quantity=quantity,
        observed_sku=allocation.lot.product.sku if allocation else text(data.get('observed_sku'), 'SKU quan sát', 128),
        quantity_unit=allocation.lot.product.base_unit.code if allocation else text(data.get('quantity_unit'), 'Đơn vị', 64),
        holding_location=text(data.get('holding_location'), 'Vị trí giữ', 255), description=text(data.get('reason'), 'Mô tả'), recorded_by=actor)
    audit(actor, 'issue.recorded', item, {}, {'transfer': transfer.code, 'kind': kind, 'quantity': str(quantity)}, item.description, transfer.destination)
    update_state(transfer)
    return item


def late_receipt_match(item, allocation):
    """Use only uniquely attributable posted receipts. Recheck under the transfer lock on write."""
    if (item.kind != 'SHORTAGE' or item.resolved_at or allocation is None
            or allocation.line.transfer_id != item.transfer_id or allocation.pk != item.allocation_id
            or allocation.closed_shortage or allocation.received != allocation.quantity):
        return []
    if TransferIssue.objects.filter(allocation=allocation, kind='SHORTAGE').exclude(pk=item.pk).exists():
        return []
    lines = list(TransferReceiptLine.objects.filter(
        allocation=allocation, receipt__transfer_id=item.transfer_id,
    ).select_related('receipt').order_by('receipt_id'))
    if sum((line.good + line.damaged for line in lines), ZERO) != allocation.received:
        return []
    later = [line for line in lines if line.receipt.received_at > item.recorded_at]
    if sum((line.good + line.damaged for line in later), ZERO) != item.quantity:
        return []
    return [{'id': line.receipt_id, 'code': line.receipt.code, 'line_id': line.pk,
             'good': str(line.good), 'quarantined': str(line.damaged)} for line in later]


def _resolve(actor, data, transfer):
    item = TransferIssue.objects.select_for_update().filter(pk=data.get('issue_id'), transfer=transfer).first()
    if item is None or item.resolved_at or item.recorded_by_id == actor.pk:
        raise ValidationError('Sai lệch không còn mở hoặc người ghi đang tự xác nhận.')
    reason = text(data.get('reason'), 'Căn cứ xác nhận xử lý')
    late = data.get('disposition') == 'RECEIVED_LATE'
    if ('disposition' in data or 'receipt_ids' in data) and not (late and item.kind == 'SHORTAGE'):
        raise ValidationError('Chỉ đối chiếu nhận bù cho sai lệch thiếu.')
    result = {'resolved': True, 'closed_shortage': '0', 'stock_changed': False}
    resolution = reason
    if item.kind == 'SHORTAGE':
        allocation = TransferAllocation.objects.select_for_update().get(pk=item.allocation_id)
        if late:
            matches = late_receipt_match(item, allocation)
            ids = data.get('receipt_ids')
            if (not matches or not isinstance(ids, list) or any(type(pk) is not int for pk in ids)
                    or ids != [row['id'] for row in matches]):
                raise ValidationError('Chưa khớp đủ phiếu nhận bù của phân bổ. Hãy tải lại và đối chiếu.')
            result.update(disposition='RECEIVED_LATE', receipts=matches, allocation_id=allocation.pk,
                          transfer_id=transfer.pk, quantity=str(item.quantity), lot_id=allocation.lot_id)
            resolution = 'Đã nhận bù qua ' + ', '.join(f"#{row['id']} ({row['code']})" for row in matches) + '. ' + reason
        else:
            if item.quantity > pending(allocation):
                raise ValidationError('Không đủ lượng chờ để đóng thiếu. Hãy kiểm tra các phiếu nhận bù.')
            allocation.closed_shortage += item.quantity
            allocation.save(update_fields=['closed_shortage'])
            result['closed_shortage'] = str(item.quantity)
    item.resolved_by, item.resolved_at, item.resolution = actor, timezone.now(), resolution
    item.save(update_fields=['resolved_by','resolved_at','resolution'])
    update_state(transfer)
    audit(actor, 'issue.resolved', item, {'resolved': False}, result, reason, transfer.destination)
    return item


@transaction.atomic
def execute(*, actor, action, event_id, data):
    source = StockLocation.objects.select_for_update(no_key=True).filter(is_central=True).first()
    if source is None:
        raise ValidationError('Chưa cấu hình trung tâm.')
    transfer = None
    if action in ['configure','create']:
        require(actor, action, source)
    else:
        if 'store_code' in data or 'stock_location_code' in data:
            if action not in ('receive', 'issue') or type(data.get('transfer_id')) is not int or not 0 < data['transfer_id'] < 2**63:
                raise ValidationError('Thao tác hoặc mã phiếu nhận không hợp lệ.')
        transfer = StockTransfer.objects.select_for_update(of=('self',)).select_related('source','destination').filter(pk=data.get('transfer_id'), source=source).first()
        if transfer is None:
            raise PermissionError('Không có phiếu trong phạm vi yêu cầu.')
        if action in ['approve','reject']:
            require(actor, 'approve', source)
            require(actor, 'approve', transfer.destination)
            if action == 'reject' and transfer.created_by_id == actor.pk:
                raise PermissionError('Người lập không tự quyết định duyệt/từ chối.')
        elif action == 'cancel':
            if actor.pk == transfer.created_by_id:
                require(actor, 'create', source)
            else:
                require(actor, 'approve', source)
                require(actor, 'approve', transfer.destination)
        elif action == 'dispatch':
            require(actor, 'dispatch', source)
        elif action in ['receive','issue']:
            require(actor, 'receive', transfer.destination)
            if 'store_code' in data or 'stock_location_code' in data:
                store = Store.objects.select_for_update().select_related('stock_location').filter(
                    stock_location_id=transfer.destination_id, stock_location__is_active=True,
                    stock_location__is_central=False).first()
                if (not store or data.get('store_code') != store.code
                        or data.get('stock_location_code') != store.stock_location.code):
                    raise PermissionError('Cặp cửa hàng và điểm nhận không khớp phiếu.')
        elif action == 'resolve':
            require(actor, 'resolve', source)
            require(actor, 'resolve', transfer.destination)
        else:
            raise ValidationError('Thao tác điều chuyển không hợp lệ.')
    event_id = text(event_id, 'Mã yêu cầu', 128)
    digest = hashlib.sha256(json.dumps({'action': action, 'data': data}, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    command, created = InventoryCommandResult.objects.get_or_create(source='transfer:' + str(actor.pk), event_id=event_id,
        defaults={'operation': action, 'payload_hash': digest})
    if not created:
        if command.operation != action or command.payload_hash != digest:
            raise ValidationError('Mã yêu cầu đã dùng với nội dung khác.')
        return command.result
    handlers = {'configure': _configure, 'create': _create, 'approve': _approve, 'reject': _cancel, 'cancel': _cancel,
        'dispatch': _dispatch, 'receive': _receive, 'issue': _issue, 'resolve': _resolve}
    payload = dict(data, action=action)
    item = handlers[action](actor, payload, transfer if transfer else source)
    command.result = {'id': item.pk, 'action': action, 'transfer_id': transfer.pk if transfer else item.pk if action == 'create' else None}
    command.save(update_fields=['result'])
    return command.result
