"""Inventory commands for in-store sales. No customer or payment state."""

import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from access_audit.models import StaffProfile
from access_audit.policy import has_action_at_location
from sales.models import Product
from sales.quantities import validate_positive_base_quantity, validate_sku_quantity

from .business_time import business_date
from .ledger import apply_stock_change
from .location_activity import require_active_locations
from .models import InventoryCommandResult, StockLot, StockPosition, Store
from .reservations import AvailabilityLine, _code, _lines, check_availability


ISSUE_ACTION = 'inventory.counter_sale.issue'
SALE_SOURCE = 'inventory:counter-sale'


class CommandConflict(ValidationError):
    pass


def _command(source, event_id, operation, payload):
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()
    command, created = InventoryCommandResult.objects.get_or_create(
        source=source, event_id=event_id, defaults={'operation': operation, 'payload_hash': digest},
    )
    if command.operation != operation or command.payload_hash != digest:
        raise CommandConflict('Mã giao dịch hoặc mã yêu cầu đã dùng với nội dung khác.')
    return command, created


def _store(actor, store_code, stock_location_code, *, lock=False):
    code = _code(store_code, 'mã cửa hàng')
    location = _code(stock_location_code, 'mã điểm tồn')
    stores = Store.objects.select_related('stock_location')
    if lock:
        stores = stores.select_for_update(of=('self',))
    store = stores.filter(code__iexact=code, stock_location__is_central=False).first()
    if store is None or not has_action_at_location(actor, StaffProfile.POINT_OPERATIONS, ISSUE_ACTION, store.stock_location):
        raise PermissionError('Không có quyền xuất bán tại điểm tồn.')
    if store.stock_location.code.casefold() != location.casefold():
        raise ValidationError('Cửa hàng và điểm tồn không trùng ánh xạ.')
    return store


@transaction.atomic
def check_counter_cart(*, actor, store_code, stock_location_code, lines):
    store = _store(actor, store_code, stock_location_code, lock=True)
    return check_availability(store_code=store.code, lines=[
        AvailabilityLine(line.sku, line.quantity_base) for line in _lines(lines)
    ])


def _line_payload(lines):
    return [{'line_ref': line.order_line_ref, 'sku': line.sku.casefold(), 'quantity': f'{line.quantity_base:.6f}'}
            for line in lines]


def lock_stock_lots(lot_ids):
    # QC updates lot metadata before changing a position. Match its lock order
    # and allow independent foreign-key checks on the lots during ledger writes.
    return {lot.pk: lot for lot in StockLot.objects.select_for_update(no_key=True)
            .filter(pk__in=lot_ids).order_by('pk')}


@transaction.atomic
def issue_counter_sale(*, actor, event_id, sale_ref, store_code, stock_location_code, lines):
    event_id = _code(event_id, 'mã yêu cầu')
    sale_ref = _code(sale_ref, 'mã giao dịch bán')
    store = _store(actor, store_code, stock_location_code, lock=True)
    lines = _lines(lines)
    payload = {'sale_ref': sale_ref, 'store_id': store.pk, 'location_id': store.stock_location_id,
               'lines': _line_payload(lines)}
    event, new_event = _command('inventory:counter-sale-event', event_id, 'issue', payload)
    if not new_event:
        return event.result
    sale, new_sale = _command(SALE_SOURCE, sale_ref, 'issue', payload)
    if not new_sale:
        event.result = sale.result
        event.save(update_fields=['result'])
        return sale.result

    require_active_locations([store.stock_location_id])
    products = {}
    for line in lines:
        key = line.sku.casefold()
        if key not in products:
            product = Product.objects.filter(sku__iexact=line.sku).first()
            if product is None:
                raise ValidationError('SKU không tồn tại.')
            products[key] = product
        validate_sku_quantity(products[key], line.quantity_base)

    candidates = StockPosition.objects.filter(location=store.stock_location,
                                               lot__product_id__in=[p.pk for p in products.values()])
    lots = lock_stock_lots(candidates.values_list('lot_id', flat=True))
    today = business_date()
    eligible = [lot.pk for lot in lots.values() if lot.expires_on is None or lot.expires_on >= today]
    positions = list(candidates.filter(lot_id__in=eligible).select_for_update(of=('self',))
                     .select_related('lot__product').order_by('pk'))
    by_product = defaultdict(list)
    remaining_stock = {position.pk: position.available for position in positions}
    for position in sorted(positions, key=lambda p: (p.lot.expires_on is None, p.lot.expires_on or date.max, p.lot_id)):
        by_product[position.lot.product_id].append(position)

    result_lines = []
    deltas = defaultdict(Decimal)
    for line in lines:
        product = products[line.sku.casefold()]
        remaining = line.quantity_base
        allocations = []
        for position in by_product[product.pk]:
            take = min(remaining, remaining_stock[position.pk])
            if take > 0:
                remaining -= take
                remaining_stock[position.pk] -= take
                deltas[position.pk] += take
                allocations.append({'lot_id': position.lot_id, 'quantity': format(take, 'f')})
            if not remaining:
                break
        if remaining:
            raise ValidationError(f'{product.sku}: không đủ tồn khả dụng cho toàn bộ giỏ.', code='insufficient_stock')
        result_lines.append({'line_ref': line.order_line_ref, 'sku': product.sku, 'product_id': product.pk,
                             'quantity': format(line.quantity_base, 'f'), 'allocations': allocations})

    for position in positions:
        if deltas[position.pk]:
            validate_positive_base_quantity(deltas[position.pk])
            apply_stock_change(location=store.stock_location, lot=position.lot, physical_delta=-deltas[position.pk],
                               actor=actor, reason='Xuất bán tại quầy', reference=sale_ref)
    result = {'status': 'ISSUED', 'sale_ref': sale_ref, 'store_code': store.code, 'store_id': store.pk,
              'stock_location_code': store.stock_location.code, 'location_id': store.stock_location_id,
              'issued_at': timezone.now().isoformat(), 'lines': result_lines}
    for row in (sale, event):
        row.result = result
        row.save(update_fields=['result'])
    return result


def read_counter_sale(*, actor, sale_ref, store_code, stock_location_code):
    store = _store(actor, store_code, stock_location_code)
    command = InventoryCommandResult.objects.filter(
        source=SALE_SOURCE, event_id=_code(sale_ref, 'mã giao dịch bán'), operation='issue',
        result__location_id=store.stock_location_id, result__store_id=store.pk,
    ).first()
    return command.result if command else None
