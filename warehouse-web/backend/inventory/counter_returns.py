"""Accept and inspect returns against the lots issued by a counter sale."""

from collections import defaultdict
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from access_audit.models import AuditEntry, StaffProfile
from access_audit.policy import has_action_at_location as shared_action_at_location
from sales.models import Product
from sales.quantities import validate_sku_quantity

from .business_time import business_date
from .counter_sales import SALE_SOURCE, _command, _line_payload, lock_stock_lots
from .delivery_return_permissions import RECEIVE_ACTION, RECONCILE_ACTION, granted_actions
from .delivery_return_receiving import REQUIRED_CHECKS, _expiry_check, _prepare_portion, _quantity
from .ledger import apply_stock_change
from .location_activity import require_active_locations
from .models import DeliveryReturnDiscrepancy, InventoryCommandResult, StockLocation, StockLot, StockPosition
from .reservations import _code, _lines
from .warehouse_access import has_action_at_location


OPEN_ACTION = 'inventory.counter_return.open'
RETURN_SOURCE = 'inventory:counter-return'
RECEIPT_SOURCE = 'inventory:counter-receipt'
RECONCILE_SOURCE = 'inventory:counter-reconciliation'


def _sale(sale_ref, point):
    item = InventoryCommandResult.objects.select_for_update().filter(
        source=SALE_SOURCE, event_id=sale_ref, operation='issue', result__location_id=point.pk,
    ).first()
    if item is None or item.result.get('status') != 'ISSUED':
        raise ValidationError('Không tìm thấy kết quả xuất bán tại quầy.')
    return item.result


def _require(actor, action, stock_location_code):
    point = StockLocation.objects.filter(code__iexact=_code(stock_location_code, 'mã điểm tồn')).first()
    profile = StaffProfile.MANAGEMENT if action == RECONCILE_ACTION else StaffProfile.POINT_OPERATIONS
    check = shared_action_at_location if action == OPEN_ACTION else has_action_at_location
    if point is None or not check(actor, profile, action, point):
        raise PermissionError('Hồ sơ không thuộc phạm vi thao tác tại điểm tồn.')
    return point


def _return_item(return_ref, point):
    item = InventoryCommandResult.objects.filter(
        source=RETURN_SOURCE, event_id=_code(return_ref, 'mã hồ sơ trả'), operation='open',
        result__location_id=point.pk,
    ).first()
    if item is None:
        raise ValidationError('Không tìm thấy hồ sơ hàng trả.')
    return item


def _records(return_ref):
    return InventoryCommandResult.objects.filter(
        source=RECONCILE_SOURCE, result__return_ref=return_ref,
    ).order_by('pk')


def _receipts(sale_ref):
    return InventoryCommandResult.objects.filter(
        source=RECEIPT_SOURCE, operation='receive', result__sale_ref=sale_ref,
    ).order_by('pk')


class ReturnBalance:
    def __init__(self, item, sale):
        self.expected = {row['line_ref']: Decimal(row['quantity']) for row in item.result['lines']}
        self.sold = {(row['line_ref'], lot['lot_id']): Decimal(lot['quantity'])
                     for row in sale['lines'] for lot in row['allocations']}
        self.received = defaultdict(Decimal)
        self.returned_by_lot = defaultdict(Decimal)
        self.closed = {}
        self.observations = {}
        self.decisions = {}
        self.inspected = {}
        self.reserved_by_line = defaultdict(Decimal)
        self.reserved_by_lot = defaultdict(Decimal)
        self.receipts = list(_receipts(sale['sale_ref']))
        self.history = list(_records(item.event_id))
        inspected = set()
        for receipt in self.receipts:
            for row in receipt.result['portions']:
                quantity = Decimal(row['quantity'])
                self.returned_by_lot[row['line_ref'], row['lot_id']] += quantity
                if row.get('discrepancy_ref'):
                    inspected.add(row['discrepancy_ref'])
                if receipt.result['return_ref'] == item.event_id:
                    self.received[row['line_ref']] += quantity
                    if row.get('discrepancy_ref'):
                        self.inspected[row['discrepancy_ref']] = receipt.event_id
        for command in self.history:
            row = command.result
            if command.operation == 'record':
                self.observations[command.event_id] = row
            elif command.operation == 'verify':
                self.decisions[row['discrepancy_ref']] = row
            elif command.operation == 'close_shortage':
                self.closed[row['line_ref']] = row
        # A verified portion still sits outside stock but holds its line/lot allowance.
        # Lots are shared across return cases of a sale, so include other cases' decisions.
        decisions = InventoryCommandResult.objects.filter(
            source=RECONCILE_SOURCE, operation='verify', result__sale_ref=sale['sale_ref'],
            result__status='READY_FOR_QC',
        ).values_list('result', flat=True)
        for row in decisions:
            if row['discrepancy_ref'] not in inspected:
                amount = Decimal(row['verified_quantity'])
                if row['return_ref'] == item.event_id:
                    self.reserved_by_line[row['line_ref']] += amount
                self.reserved_by_lot[row['line_ref'], row['lot_id']] += amount

    def pending(self, line_ref):
        return self.expected[line_ref] - self.received[line_ref] - Decimal(
            self.closed.get(line_ref, {}).get('closed_shortage', '0'),
        )

    def allow(self, line_ref, lot_id, quantity):
        pair = (line_ref, lot_id)
        if line_ref not in self.expected or pair not in self.sold:
            raise ValidationError('Lô hoặc dòng bán không thuộc hồ sơ hàng trả.')
        if (quantity > self.pending(line_ref) - self.reserved_by_line[line_ref]
                or quantity > self.sold[pair] - self.returned_by_lot[pair] - self.reserved_by_lot[pair]):
            raise ValidationError('Lượng thực nhận vượt lượng hợp lệ của hồ sơ hoặc lô đã bán.')


def _finish_reconciliation(actor, item, point, command, data, reason, before):
    command.result = {**data, 'return_ref': item.event_id, 'sale_ref': item.result['sale_ref'],
                      'actor_id': actor.pk, 'recorded_at': timezone.now().isoformat(), 'event_id': command.event_id,
                      'reason': reason}
    command.save(update_fields=['result'])
    AuditEntry.objects.create(actor=actor, action=f'inventory.counter_return.{command.operation}',
                              target_kind='InventoryCommandResult', target_id=str(item.pk), location=point,
                              before_state=before, after_state=command.result, reason=reason)
    return command.result


@transaction.atomic
def record_counter_discrepancy(*, actor, event_id, return_ref, stock_location_code, kind, observed_sku,
                               quantity, unit, holding_location, reason, observed_lot=''):
    point = _require(actor, RECEIVE_ACTION, stock_location_code)
    item = _return_item(return_ref, point)
    _sale(item.result['sale_ref'], point)
    if kind not in DeliveryReturnDiscrepancy.Kind.values:
        raise ValidationError('Loại sai lệch không hợp lệ.')
    if not isinstance(observed_lot, str) or len(observed_lot.strip()) > 128:
        raise ValidationError('Mã lô quan sát không hợp lệ.')
    reason = _code(reason, 'lý do sai lệch', 4000)
    data = {'kind': kind, 'observed_sku': _code(observed_sku, 'SKU hoặc nhãn quan sát'),
            'observed_lot': observed_lot.strip(), 'quantity': f'{_quantity(quantity):.6f}',
            'unit': _code(unit, 'đơn vị', 64), 'holding_location': _code(holding_location, 'vị trí giữ hàng', 255)}
    command, created = _command(RECONCILE_SOURCE, _code(event_id, 'mã sự kiện'), 'record', {
        **data, 'return_ref': item.event_id, 'reason': reason,
    })
    if not created:
        return command.result
    require_active_locations([point.pk])
    return _finish_reconciliation(actor, item, point, command, {**data, 'status': 'PENDING_REVIEW'}, reason, {})


@transaction.atomic
def verify_counter_discrepancy(*, actor, event_id, return_ref, stock_location_code, discrepancy_ref,
                               decision, reason, line_ref=None, lot_id=None, quantity=None):
    point = _require(actor, RECONCILE_ACTION, stock_location_code)
    item = _return_item(return_ref, point)
    sale = _sale(item.result['sale_ref'], point)
    reason = _code(reason, 'căn cứ xác minh', 4000)
    discrepancy_ref = _code(discrepancy_ref, 'mã sai lệch')
    data = {'discrepancy_ref': discrepancy_ref}
    if decision == 'VERIFY':
        if type(lot_id) is not int or not 0 < lot_id < 2**63:
            raise ValidationError('Mã lô không hợp lệ.')
        amount = _quantity(quantity)
        data.update(status='READY_FOR_QC', line_ref=_code(line_ref, 'mã dòng bán'), lot_id=lot_id,
                    verified_quantity=f'{amount:.6f}')
    elif decision == 'KEEP_OUTSIDE' and line_ref is None and lot_id is None and quantity is None:
        data['status'] = 'RESOLVED_OUTSIDE'
    else:
        raise ValidationError('Kết quả xác minh không hợp lệ.')
    command, created = _command(RECONCILE_SOURCE, _code(event_id, 'mã sự kiện'), 'verify', {
        **data, 'return_ref': item.event_id, 'reason': reason,
    })
    if not created:
        return command.result
    balance = ReturnBalance(item, sale)
    observation = balance.observations.get(discrepancy_ref)
    if observation is None or discrepancy_ref in balance.decisions:
        raise ValidationError('Sai lệch không tồn tại hoặc đã xử lý.')
    if observation['actor_id'] == actor.pk:
        raise PermissionError('Người ghi nhận không được tự xác minh sai lệch.')
    if decision == 'VERIFY':
        balance.allow(data['line_ref'], lot_id, amount)
        original = next(row for row in sale['lines'] if row['line_ref'] == data['line_ref'])
        product = Product.objects.select_related('base_unit').get(pk=original['product_id'])
        validate_sku_quantity(product, amount)
        if observation['unit'].casefold() != product.base_unit.code.casefold() or amount > Decimal(observation['quantity']):
            raise ValidationError('Lượng xác minh phải cùng đơn vị và không vượt lượng quan sát.')
        data['outside_quantity'] = f"{Decimal(observation['quantity']) - amount:.6f}"
        data['sku'] = product.sku
    return _finish_reconciliation(actor, item, point, command, data, reason, {'status': 'PENDING_REVIEW'})


@transaction.atomic
def close_counter_shortage(*, actor, event_id, return_ref, stock_location_code, line_ref, quantity, reason):
    point = _require(actor, RECONCILE_ACTION, stock_location_code)
    item = _return_item(return_ref, point)
    sale = _sale(item.result['sale_ref'], point)
    line_ref = _code(line_ref, 'mã dòng bán')
    amount = _quantity(quantity)
    reason = _code(reason, 'lý do đóng thiếu', 4000)
    data = {'line_ref': line_ref, 'closed_shortage': f'{amount:.6f}'}
    command, created = _command(RECONCILE_SOURCE, _code(event_id, 'mã sự kiện'), 'close_shortage', {
        **data, 'return_ref': item.event_id, 'reason': reason,
    })
    if not created:
        return command.result
    balance = ReturnBalance(item, sale)
    if line_ref not in balance.expected or amount != balance.pending(line_ref):
        raise ValidationError('Lượng còn chờ đã thay đổi. Tải lại trước khi đóng thiếu.')
    if balance.reserved_by_line[line_ref]:
        raise ValidationError('Cần kiểm tra QC phần đã xác minh trước khi đóng thiếu.')
    data.update(received=f'{balance.received[line_ref]:.6f}', pending='0', status='SHORTAGE_CLOSED')
    return _finish_reconciliation(actor, item, point, command, data, reason, {'pending': f'{amount:.6f}'})


@transaction.atomic
def open_counter_return(*, actor, event_id, return_ref, sale_ref, stock_location_code, lines):
    event_id = _code(event_id, 'mã yêu cầu')
    return_ref = _code(return_ref, 'mã hồ sơ trả')
    point = _require(actor, OPEN_ACTION, stock_location_code)
    sale = _sale(_code(sale_ref, 'mã giao dịch bán'), point)
    lines = _line_payload(_lines(lines))
    payload = {'return_ref': return_ref, 'sale_ref': sale['sale_ref'], 'location_id': point.pk, 'lines': lines}
    event, new_event = _command('inventory:counter-return-event', event_id, 'open', payload)
    if not new_event:
        return event.result
    item, new_item = _command(RETURN_SOURCE, return_ref, 'open', payload)
    if new_item:
        require_active_locations([point.pk])
        expected = defaultdict(Decimal)
        for prior in InventoryCommandResult.objects.filter(source=RETURN_SOURCE, operation='open',
                                                           result__sale_ref=sale['sale_ref']):
            for row in prior.result['lines']:
                expected[row['line_ref']] += Decimal(row['quantity'])
        sold = {row['line_ref']: row for row in sale['lines']}
        for row in lines:
            original = sold.get(row['line_ref'])
            if (original is None or original['sku'].casefold() != row['sku']
                    or expected[row['line_ref']] + Decimal(row['quantity']) > Decimal(original['quantity'])):
                raise ValidationError('SKU hoặc lượng trả vượt dòng bán đã xuất.')
            validate_sku_quantity(Product.objects.get(pk=original['product_id']), Decimal(row['quantity']))
        item.result = {**payload, 'status': 'PENDING_RECEIPT', 'stock_location_code': point.code}
        item.save(update_fields=['result'])
        AuditEntry.objects.create(actor=actor, action='inventory.counter_return.opened',
                                  target_kind='InventoryCommandResult', target_id=str(item.pk), location=point,
                                  before_state={}, after_state=item.result, reason='Mở hồ sơ hàng trả tại quầy.')
    event.result = item.result
    event.save(update_fields=['result'])
    return item.result


@transaction.atomic
def receive_counter_return(*, actor, event_id, return_ref, stock_location_code, portions, reason):
    event_id = _code(event_id, 'mã yêu cầu')
    return_ref = _code(return_ref, 'mã hồ sơ trả')
    reason = _code(reason, 'lý do kiểm tra', 4000)
    point = _require(actor, RECEIVE_ACTION, stock_location_code)
    item = _return_item(return_ref, point)
    sale = _sale(item.result['sale_ref'], point)
    if not isinstance(portions, list) or not portions or len(portions) > 500:
        raise ValidationError('Cần từ 1 đến 500 phần hàng đã kiểm tra.')
    prepared = []
    for row in portions:
        if not isinstance(row, dict):
            raise ValidationError('Phần hàng trả không hợp lệ.')
        # The existing checklist accepts an allocation ID. For counter sales the lot
        # and original line together identify the allocation.
        portion = _prepare_portion({**row, 'allocation_id': row.get('lot_id')})
        if not 0 < portion['allocation_id'] < 2**63:
            raise ValidationError('Mã lô không hợp lệ.')
        prepared.append({'line_ref': _code(row.get('line_ref'), 'mã dòng bán'), 'lot_id': portion['allocation_id'],
                         'quantity': portion['quantity'], 'checks': portion['checks']})
        if 'discrepancy_ref' in row:
            prepared[-1]['discrepancy_ref'] = _code(row['discrepancy_ref'], 'mã sai lệch')
    payload = {'return_ref': return_ref, 'sale_ref': sale['sale_ref'], 'location_id': point.pk,
               'reason': reason, 'portions': prepared}
    receipt, created = _command(RECEIPT_SOURCE, event_id, 'receive', payload)
    if not created:
        return receipt.result

    balance = ReturnBalance(item, sale)
    if any((row['line_ref'], row['lot_id']) not in balance.sold or row['line_ref'] not in balance.expected
           for row in prepared):
        raise ValidationError('Lô hoặc dòng bán không thuộc hồ sơ hàng trả.')
    lots = lock_stock_lots({row['lot_id'] for row in prepared})
    positions = list(StockPosition.objects.select_for_update(of=('self',)).select_related('lot__product')
                     .filter(location=point, lot_id__in=lots).order_by('pk'))
    positions_by_lot = {pos.lot_id: pos for pos in positions}
    deltas = defaultdict(lambda: [Decimal(0), Decimal(0)])
    today = business_date()
    for row in prepared:
        line, lot_id = row['line_ref'], row['lot_id']
        if lot_id not in positions_by_lot:
            raise ValidationError('Lô hoặc dòng bán không thuộc hồ sơ hàng trả.')
        position = positions_by_lot[lot_id]
        quantity = validate_sku_quantity(position.lot.product, Decimal(row['quantity']))
        discrepancy = row.get('discrepancy_ref')
        if discrepancy is not None:
            verified = balance.decisions.get(discrepancy)
            if (verified is None or verified['status'] != 'READY_FOR_QC' or discrepancy in balance.inspected
                    or (line, lot_id, quantity) != (verified['line_ref'], verified['lot_id'],
                                                  Decimal(verified['verified_quantity']))):
                raise ValidationError('Phần sai lệch chưa được xác minh, đã nhận hoặc khác lượng/lô đã xác minh.')
            balance.inspected[discrepancy] = event_id
            balance.reserved_by_line[line] -= quantity
            balance.reserved_by_lot[line, lot_id] -= quantity
        balance.allow(line, lot_id, quantity)
        balance.received[line] += quantity
        balance.returned_by_lot[line, lot_id] += quantity
        checks = row['checks']
        passed = _expiry_check(position.lot, position.lot.product, today, checks['expiry']) and (
            all(checks[name] != 'FAIL' for name in REQUIRED_CHECKS)
        )
        row['quarantined'] = not passed
        deltas[lot_id][0] += quantity
        if not passed:
            deltas[lot_id][1] += quantity
    for position in positions:
        physical, quarantine = deltas[position.lot_id]
        apply_stock_change(location=point, lot=position.lot, physical_delta=physical, quarantined_delta=quarantine,
                           actor=actor, reason=reason, reference=f'COUNTER-RETURN:{receipt.pk}')
    receipt.result = {**payload, 'receipt_id': receipt.pk, 'received_at': timezone.now().isoformat(),
                      'pending': {line: format(balance.pending(line), 'f') for line in balance.expected}}
    receipt.save(update_fields=['result'])
    AuditEntry.objects.create(actor=actor, action='inventory.counter_return.received',
                              target_kind='InventoryCommandResult', target_id=str(item.pk), location=point,
                              before_state={}, after_state=receipt.result, reason=reason)
    return receipt.result


@transaction.atomic
def counter_return_payload(item, actor):
    record = item.result
    point = StockLocation.objects.get(pk=record['location_id'])
    header = {'reference': item.event_id, 'order_ref': record['sale_ref'], 'location': point.code,
              'created_at': item.created_at.isoformat()}
    sale = _sale(record['sale_ref'], point)
    balance = ReturnBalance(item, sale)
    issued = {row['line_ref']: row for row in sale['lines']}
    lots = StockLot.objects.select_related('product__base_unit').in_bulk([
        allocation['lot_id'] for row in sale['lines'] for allocation in row['allocations']
    ])
    receipts = []
    for receipt in balance.receipts:
        if receipt.result['return_ref'] != item.event_id:
            continue
        rows = [{'order_line_ref': row['line_ref'], 'lot_id': row['lot_id'], 'received': row['quantity'],
                 'available': '0' if row['quarantined'] else row['quantity'],
                 'quarantined': row['quantity'] if row['quarantined'] else '0',
                 'discrepancy_ref': row.get('discrepancy_ref')} for row in receipt.result['portions']]
        receipts.append({'receipt_id': receipt.pk, 'event_id': receipt.event_id,
                         'received_at': receipt.result['received_at'], 'lines': rows})
    lines = []
    for row in record['lines']:
        sale_line = issued[row['line_ref']]
        allocations = []
        for allocation in sale_line['allocations']:
            lot = lots.get(allocation['lot_id'])
            if lot is None:
                raise ValidationError('Không tìm thấy lô tham chiếu trong giao dịch bán.')
            pair = (row['line_ref'], lot.pk)
            remaining = balance.sold[pair] - balance.returned_by_lot[pair] - balance.reserved_by_lot[pair]
            allocations.append({'lot_id': lot.pk, 'lot_code': lot.supplier_lot_code, 'expires_on': lot.expires_on,
                                'remaining': format(remaining, 'f')})
        product = Product.objects.select_related('base_unit').get(pk=sale_line['product_id'])
        line = row['line_ref']
        lines.append({'order_line_ref': row['line_ref'], 'sku': product.sku, 'name': product.name,
                      'unit': product.base_unit.code, 'expected': row['quantity'],
                      'received': format(balance.received[line], 'f'), 'pending': format(balance.pending(line), 'f'),
                      'reserved_for_qc': format(balance.reserved_by_line[line], 'f'),
                      'closed_shortage': balance.closed.get(line, {}).get('closed_shortage', '0'),
                      'allocations': allocations})
    actions = granted_actions(actor)
    can_reconcile = RECONCILE_ACTION in actions and has_action_at_location(
        actor, StaffProfile.MANAGEMENT, RECONCILE_ACTION, point,
    )
    discrepancies = []
    for ref, observation in balance.observations.items():
        decision = balance.decisions.get(ref)
        status = 'RECEIVED' if ref in balance.inspected else decision['status'] if decision else observation['status']
        discrepancies.append({**observation, 'status': status, 'decision': decision,
                              'can_verify': can_reconcile and decision is None and observation['actor_id'] != actor.pk})
    return {**header, 'can_reconcile': can_reconcile, 'can_receive': RECEIVE_ACTION in actions and has_action_at_location(
        actor, StaffProfile.POINT_OPERATIONS, RECEIVE_ACTION, point,
    ), 'lines': lines, 'receipts': receipts, 'discrepancies': discrepancies,
            'closures': list(balance.closed.values()), 'reconciliation_events': [row.event_id for row in balance.history]}


@transaction.atomic
def read_counter_return(*, actor, return_ref, stock_location_code):
    """Sales reconciliation projection, scoped to the return's point."""
    point = _require(actor, OPEN_ACTION, stock_location_code)
    item = _return_item(return_ref, point)
    sale = _sale(item.result['sale_ref'], point)
    balance = ReturnBalance(item, sale)
    usable = defaultdict(Decimal)
    quarantined = defaultdict(Decimal)
    receipts = []
    for receipt in balance.receipts:
        if receipt.result['return_ref'] != item.event_id:
            continue
        receipts.append({'event_id': receipt.event_id, 'received_at': receipt.result['received_at']})
        for row in receipt.result['portions']:
            totals = quarantined if row['quarantined'] else usable
            totals[row['line_ref']] += Decimal(row['quantity'])
    lines = []
    for line, expected in balance.expected.items():
        closed = balance.closed.get(line, {})
        lines.append({
            'line_ref': line, 'expected': format(expected, 'f'), 'received': format(balance.received[line], 'f'),
            'pending': format(balance.pending(line), 'f'), 'available_received': format(usable[line], 'f'),
            'quarantined_received': format(quarantined[line], 'f'), 'closed_shortage': closed.get('closed_shortage', '0'),
            'closed_at': closed.get('recorded_at'), 'closure_event_id': closed.get('event_id'),
        })
    return {'return_ref': item.event_id, 'sale_ref': sale['sale_ref'], 'stock_location_code': point.code,
            'lines': lines, 'receipts': receipts}
