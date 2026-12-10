"""Provisional internal command for registering expected failed-delivery returns."""

import hashlib
import json
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from access_audit.models import AuditEntry
from sales.quantities import validate_sku_quantity

from .location_activity import require_active_locations
from .models import DeliveryReturn, DeliveryReturnLine, InventoryCommandResult, StockReservation
from .reservations import _code, _lines


@transaction.atomic
def open_expected_return(*, source, event_id, return_ref, order_ref, handover_event_id,
                         stock_location_code, lines):
    """Record intent only. The trusted Sales caller must establish delivery failure."""
    if source != 'sales':
        raise ValidationError('Chỉ dịch vụ Bán hàng được mở hồ sơ hàng chờ nhận.')
    event_id = _code(event_id, 'event ID')
    return_ref = _code(return_ref, 'return reference')
    order_ref = _code(order_ref, 'order reference')
    handover_event_id = _code(handover_event_id, 'handover event ID')
    location_code = _code(stock_location_code, 'stock location').casefold()
    lines = _lines(lines)
    normalized_lines = [
        {'order_line_ref': line.order_line_ref, 'sku': line.sku.casefold(),
         'quantity_base': f'{line.quantity_base:.6f}'}
        for line in lines
    ]
    payload = {'return_ref': return_ref, 'order_ref': order_ref, 'handover_event_id': handover_event_id,
               'stock_location_code': location_code, 'lines': normalized_lines}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()
    operation = 'open_expected_delivery_return'
    command, created = InventoryCommandResult.objects.get_or_create(
        source=source, event_id=event_id, defaults={'operation': operation, 'payload_hash': digest},
    )
    if not created:
        if command.operation != operation or command.payload_hash != digest:
            raise ValidationError('Mã sự kiện đã dùng với nội dung khác.')
        return command.result

    handover = InventoryCommandResult.objects.filter(
        source=source, event_id=handover_event_id, operation='handover_reservation',
    ).first()
    if not handover or handover.result.get('status') != 'HANDED_OVER' or handover.result.get('order_ref') != order_ref:
        raise ValidationError('Chưa có kết quả xuất giao thành công cho đơn này.')

    # Serialize return requests for the same shipment, even with distinct event IDs.
    reservation = StockReservation.objects.select_for_update(of=('self',)).select_related('location').get(
        pk=handover.result['reservation_ref'], order_ref=order_ref,
    )
    if reservation.status != StockReservation.Status.HANDED_OVER or reservation.location.code.casefold() != location_code:
        raise ValidationError('Hàng trả phải về đúng điểm tồn đã xuất giao.')
    require_active_locations([reservation.location_id])
    shipped = {line.order_line_ref: line for line in reservation.lines.select_related('product')}
    prior = dict(DeliveryReturnLine.objects.filter(shipped_line__reservation=reservation)
                 .values_list('shipped_line_id').annotate(total=Sum('expected')))
    pending = []
    for line in lines:
        shipped_line = shipped.get(line.order_line_ref)
        if shipped_line is None or shipped_line.product.sku.casefold() != line.sku.casefold():
            raise ValidationError('Dòng hàng hoặc SKU không khớp lần xuất giao.')
        validate_sku_quantity(shipped_line.product, line.quantity_base)
        if prior.get(shipped_line.pk, Decimal('0')) + line.quantity_base > shipped_line.quantity:
            raise ValidationError('Tổng lượng chờ nhận vượt lượng đã xuất của dòng hàng.')
        pending.append((shipped_line, line.quantity_base))

    item, opened = DeliveryReturn.objects.get_or_create(reference=return_ref, defaults={
        'command': command, 'handover': handover, 'reservation': reservation,
    })
    if not opened:
        raise ValidationError('Mã hồ sơ trả đã tồn tại.')
    DeliveryReturnLine.objects.bulk_create([
        DeliveryReturnLine(delivery_return=item, shipped_line=line, expected=quantity)
        for line, quantity in pending
    ])
    command.result = {'status': 'PENDING_RECEIPT', 'return_ref': return_ref, 'order_ref': order_ref,
                      'stock_location_code': reservation.location.code}
    command.save(update_fields=['result'])
    AuditEntry.objects.create(
        system_actor='sales', action='inventory.delivery_return.opened', target_kind='DeliveryReturn',
        target_id=str(item.pk), location=reservation.location, before_state={},
        after_state={**command.result, 'lines': normalized_lines}, reason='Theo dõi hàng giao thất bại chờ nhận.',
    )
    return command.result
