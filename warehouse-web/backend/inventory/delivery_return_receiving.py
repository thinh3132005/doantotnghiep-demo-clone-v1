"""Receive inspected portions traceable to the original shipment."""

import hashlib
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from access_audit.models import AuditEntry, StaffProfile
from access_audit.policy import has_action_at_location
from sales.quantities import validate_positive_base_quantity, validate_sku_quantity

from .business_time import business_date
from .delivery_return_permissions import RECEIVE_ACTION
from .ledger import apply_stock_change
from .models import (DeliveryReturn, DeliveryReturnReceiptLine, InventoryCommandResult,
                     StockPosition, StockReservation, StockReservationAllocation)
from .qc import effective_policy
from .reservations import _code


REQUIRED_CHECKS = {'sku', 'quantity', 'lot', 'expiry', 'product_condition', 'packaging'}


def _quantity(raw):
    if not isinstance(raw, str) or len(raw) > 40:
        raise ValidationError('Lượng thực nhận phải là chuỗi thập phân.')
    try:
        quantity = Decimal(raw)
    except InvalidOperation as error:
        raise ValidationError('Lượng thực nhận không hợp lệ.') from error
    return validate_positive_base_quantity(quantity)


def _prepare_portion(portion):
    if not isinstance(portion, dict) or type(portion.get('allocation_id')) is not int:
        raise ValidationError('Cần chọn phân bổ lô đã xuất.')
    quantity = _quantity(portion.get('quantity'))
    checks = portion.get('checks')
    if not isinstance(checks, dict) or checks.keys() != REQUIRED_CHECKS:
        raise ValidationError('Phải ghi đủ kết quả checklist.')
    for name, value in checks.items():
        allowed = ('PASS', 'FAIL', 'NA') if name in ('expiry', 'packaging') else ('PASS', 'FAIL')
        if value not in allowed:
            raise ValidationError('Kết quả checklist không hợp lệ.')
    if any(checks[name] != 'PASS' for name in ('sku', 'quantity', 'lot')):
        raise ValidationError('Sai lệch SKU, lượng hoặc lô cần ghi hồ sơ đối soát ngoài sổ.')
    checks = dict(checks)
    if checks['packaging'] == 'NA':
        checks['packaging_na_reason'] = _code(portion.get('packaging_na_reason'), 'lý do không áp dụng bao bì', 1000)
    return {'allocation_id': portion['allocation_id'], 'quantity': f'{quantity:.6f}', 'checks': checks}


def _expiry_check(lot, product, today, result):
    if lot.expires_on is not None:
        if result == 'NA':
            raise ValidationError('Lô có hạn dùng phải được kiểm tra hạn.')
        return lot.expires_on >= today and result == 'PASS'
    policy = effective_policy(product, today)
    no_expiry = policy is not None and policy.product_id == product.pk and policy.expiry_mode == 'NOT_APPLICABLE'
    if result == 'NA' and not no_expiry:
        raise ValidationError('SKU chưa có khai báo không áp dụng hạn dùng.')
    return no_expiry and result == 'NA'


@transaction.atomic
def receive_expected_return(*, actor, event_id, return_ref, portions, reason):
    """Post verified portions once. Other observations require a separate workflow."""
    event_id = _code(event_id, 'event ID')
    return_ref = _code(return_ref, 'return reference')
    reason = _code(reason, 'inspection reason', 4000)
    if not isinstance(portions, list) or not portions:
        raise ValidationError('Cần ít nhất một phần hàng đã kiểm tra.')
    portions = [_prepare_portion(portion) for portion in portions]
    item = DeliveryReturn.objects.select_related('reservation__location').filter(reference=return_ref).first()
    if item is None:
        raise PermissionError('Hồ sơ không thuộc phạm vi thực nhận.')
    location = item.reservation.location
    if not has_action_at_location(actor, StaffProfile.POINT_OPERATIONS, RECEIVE_ACTION, location):
        raise PermissionError('Không có quyền thực nhận tại điểm tồn này.')

    payload = {'return_ref': return_ref, 'reason': reason, 'portions': portions}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()
    operation = 'receive_expected_delivery_return'
    command, created = InventoryCommandResult.objects.get_or_create(
        source=f'delivery-return:{actor.pk}', event_id=event_id,
        defaults={'operation': operation, 'payload_hash': digest},
    )
    if not created:
        if command.operation != operation or command.payload_hash != digest:
            raise ValidationError('Mã sự kiện đã dùng với nội dung khác.')
        return command.result

    StockReservation.objects.select_for_update().get(pk=item.reservation_id)
    lines = {line.shipped_line_id: line for line in item.lines.select_related('shipped_line')}
    allocations = StockReservationAllocation.objects.filter(line_id__in=lines).select_related('lot', 'line__product').in_bulk()
    by_line = defaultdict(Decimal, DeliveryReturnReceiptLine.objects.filter(return_line__delivery_return=item)
                          .values('return_line_id').annotate(total=Sum('quantity')).values_list('return_line_id', 'total'))
    by_allocation = defaultdict(Decimal, DeliveryReturnReceiptLine.objects.filter(allocation_id__in=allocations)
                                .values('allocation_id').annotate(total=Sum('quantity')).values_list('allocation_id', 'total'))

    today = business_date()
    received = []
    deltas = defaultdict(lambda: [Decimal('0'), Decimal('0')])
    result_lines = []
    for portion in portions:
        allocation = allocations.get(portion['allocation_id'])
        if allocation is None:
            raise ValidationError('Lô không thuộc lần xuất hoặc dòng hàng chờ nhận.')
        line = lines[allocation.line_id]
        product = allocation.line.product
        quantity = validate_sku_quantity(product, Decimal(portion['quantity']))
        by_line[line.pk] += quantity
        by_allocation[allocation.pk] += quantity
        if by_line[line.pk] > line.expected - line.closed_shortage or by_allocation[allocation.pk] > allocation.quantity:
            raise ValidationError('Lượng thực nhận vượt hồ sơ chờ nhận hoặc lượng đã xuất của lô.')
        checks = portion['checks']
        expiry_ok = _expiry_check(allocation.lot, product, today, checks['expiry'])
        quarantined = not expiry_ok or any(checks[name] == 'FAIL' for name in REQUIRED_CHECKS)
        received.append(DeliveryReturnReceiptLine(command=command, return_line=line, allocation=allocation,
                                                 quantity=quantity, quarantined=quarantined, checks=checks))
        deltas[allocation.lot_id][0] += quantity
        deltas[allocation.lot_id][1] += quantity if quarantined else Decimal('0')
        result_lines.append({'order_line_ref': allocation.line.order_line_ref, 'lot_id': allocation.lot_id,
                             'received': str(quantity), 'available': str(0 if quarantined else quantity),
                             'quarantined': str(quantity if quarantined else 0)})

    positions = list(StockPosition.objects.select_for_update(of=('self',)).select_related('lot').filter(
        location=location, lot_id__in=deltas,
    ).order_by('pk'))
    if len(positions) != len(deltas):
        raise ValidationError('Thiếu vị thế lô đã xuất tại điểm thực nhận.')
    for position in positions:
        physical, quarantined = deltas[position.lot_id]
        apply_stock_change(location=location, lot=position.lot, physical_delta=physical,
                           quarantined_delta=quarantined, actor=actor, reason=reason,
                           reference=f'DELIVERY-RETURN:{command.pk}')
    DeliveryReturnReceiptLine.objects.bulk_create(received)
    pending = {line.shipped_line.order_line_ref: str(line.expected - line.closed_shortage - by_line[line.pk])
               for line in lines.values()}
    command.result = {'return_ref': return_ref, 'receipt_id': command.pk, 'received_at': timezone.now().isoformat(),
                      'lines': result_lines, 'pending': pending}
    command.save(update_fields=['result'])
    AuditEntry.objects.create(actor=actor, action='inventory.delivery_return.received', target_kind='DeliveryReturn',
                              target_id=str(item.pk), location=location, before_state={},
                              after_state=command.result, reason=reason)
    return command.result
