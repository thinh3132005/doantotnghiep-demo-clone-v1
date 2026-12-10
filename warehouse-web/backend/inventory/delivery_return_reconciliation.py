"""Reconcile failed-delivery returns without making stock movements."""

import hashlib
import json

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from access_audit.models import AuditEntry, StaffProfile
from access_audit.policy import has_action_at_location
from sales.quantities import validate_sku_quantity

from .delivery_return_permissions import RECEIVE_ACTION, RECONCILE_ACTION
from .delivery_return_receiving import _quantity
from .location_activity import require_active_locations
from .models import DeliveryReturn, DeliveryReturnDiscrepancy, InventoryCommandResult, StockReservation
from .reservations import _code


def _start(actor, event_id, return_ref, operation, data, *, manager=False):
    return_ref = _code(return_ref, 'mã hồ sơ trả')
    event_id = _code(event_id, 'mã sự kiện')
    item = DeliveryReturn.objects.select_related('reservation__location').filter(reference=return_ref).first()
    profile, action = ((StaffProfile.MANAGEMENT, RECONCILE_ACTION) if manager
                       else (StaffProfile.POINT_OPERATIONS, RECEIVE_ACTION))
    if item is None or not has_action_at_location(actor, profile, action, item.reservation.location):
        raise PermissionError('Không có quyền đối soát hoặc ghi nhận tại điểm tồn này.')
    payload = {'return_ref': return_ref, **data}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()
    command, created = InventoryCommandResult.objects.get_or_create(
        source=f'delivery-return:{actor.pk}', event_id=event_id,
        defaults={'operation': operation, 'payload_hash': digest},
    )
    if not created:
        if command.operation != operation or command.payload_hash != digest:
            raise ValidationError('Mã sự kiện đã dùng với nội dung khác.')
    else:
        # Same lock as receiving, so closing a shortage cannot race a new receipt.
        StockReservation.objects.select_for_update().get(pk=item.reservation_id)
    return item, command, created


def _finish(actor, item, command, action, reason, result, before):
    command.result = {'return_ref': item.reference, **result}
    command.save(update_fields=['result'])
    AuditEntry.objects.create(actor=actor, action=action, target_kind='DeliveryReturn', target_id=str(item.pk),
                              location=item.reservation.location, before_state=before,
                              after_state=command.result, reason=reason)
    return command.result


@transaction.atomic
def record_discrepancy(*, actor, event_id, return_ref, kind, observed_sku, observed_lot='',
                       quantity, unit, holding_location, reason):
    if kind not in DeliveryReturnDiscrepancy.Kind.values:
        raise ValidationError('Loại sai lệch không hợp lệ.')
    if not isinstance(observed_lot, str) or len(observed_lot.strip()) > 128:
        raise ValidationError('Mã lô quan sát không hợp lệ.')
    reason = _code(reason, 'căn cứ', 4000)
    amount = _quantity(quantity)
    observation = {'kind': kind, 'observed_sku': _code(observed_sku, 'SKU hoặc nhãn quan sát'),
            'observed_lot': observed_lot.strip(),
            'unit': _code(unit, 'đơn vị', 64), 'holding_location': _code(holding_location, 'vị trí giữ hàng', 255)}
    data = {**observation, 'quantity': f'{amount:.6f}'}
    item, command, created = _start(actor, event_id, return_ref, 'record_return_discrepancy', {**data, 'reason': reason})
    if not created:
        return command.result
    require_active_locations([item.reservation.location_id])
    record = DeliveryReturnDiscrepancy.objects.create(delivery_return=item, command=command, quantity=amount, **observation)
    return _finish(actor, item, command, 'inventory.delivery_return.discrepancy_recorded', reason,
                   {'discrepancy_id': record.pk, 'status': 'PENDING_REVIEW', **data}, {})


@transaction.atomic
def reconcile_discrepancy(*, actor, event_id, return_ref, discrepancy_id, reason):
    if type(discrepancy_id) is not int or discrepancy_id <= 0:
        raise ValidationError('Mã sai lệch không hợp lệ.')
    reason = _code(reason, 'căn cứ đối soát', 4000)
    data = {'discrepancy_id': discrepancy_id, 'reason': reason}
    item, command, created = _start(actor, event_id, return_ref, 'reconcile_return_discrepancy', data, manager=True)
    if not created:
        return command.result
    record = item.discrepancies.filter(pk=discrepancy_id).first()
    if record is None or record.decision_id is not None:
        raise ValidationError('Sai lệch không tồn tại hoặc đã được đối soát.')
    if record.command.source == command.source:
        raise PermissionError('Người ghi nhận không được tự xác nhận sai lệch.')
    record.decision = command
    record.save(update_fields=['decision'])
    return _finish(actor, item, command, 'inventory.delivery_return.discrepancy_reconciled', reason,
                   {'discrepancy_id': record.pk, 'status': 'RECONCILED_OUTSIDE_STOCK'}, {'status': 'PENDING_REVIEW'})


@transaction.atomic
def close_return_shortage(*, actor, event_id, return_ref, order_line_ref, quantity, reason):
    order_line_ref = _code(order_line_ref, 'mã dòng đơn')
    amount = _quantity(quantity)
    reason = _code(reason, 'lý do duyệt đóng thiếu', 4000)
    data = {'order_line_ref': order_line_ref, 'quantity': f'{amount:.6f}', 'reason': reason}
    item, command, created = _start(actor, event_id, return_ref, 'close_return_shortage', data, manager=True)
    if not created:
        return command.result
    line = item.lines.filter(shipped_line__order_line_ref=order_line_ref).select_related('shipped_line__product').first()
    if line is None:
        raise ValidationError('Dòng đơn không thuộc hồ sơ.')
    validate_sku_quantity(line.shipped_line.product, amount)
    received = line.deliveryreturnreceiptline_set.aggregate(total=Sum('quantity', default=0))['total']
    pending = line.expected - received - line.closed_shortage
    if amount != pending:
        raise ValidationError('Lượng còn chờ đã thay đổi. Tải lại trước khi duyệt đóng thiếu.')
    line.closed_shortage += amount
    line.save(update_fields=['closed_shortage'])
    return _finish(actor, item, command, 'inventory.delivery_return.shortage_closed', reason,
                   {'order_line_ref': order_line_ref, 'closed_shortage': str(amount), 'pending': '0'},
                   {'pending': str(pending)})
