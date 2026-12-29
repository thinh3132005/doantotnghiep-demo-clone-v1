"""Import versioned synthetic forecasts without connecting Django to the research toolchain."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json

from django.core.exceptions import ValidationError
from django.db import transaction

from sales.models import Product

from .location_activity import require_active_locations
from .models import DemandForecastRun, DemandForecastSeries, Store


MODEL_VERSION = 'daily-mean-28d-v1'
HORIZON = 30
HISTORY_DAYS = 28


def _label(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 128:
        raise ValidationError('Mã hoặc nguồn dự báo không hợp lệ.')
    return value.strip()


def _forecast_quantity(value):
    try:
        if not isinstance(value, str) or len(value) > 64:
            raise ValueError
        quantity = Decimal(value)
        if not quantity.is_finite() or not 0 <= quantity < Decimal('1000000000000'):
            raise ValueError
        normalized = quantity.quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)
        if normalized >= Decimal('1000000000000'):
            raise ValueError
        return str(normalized.copy_abs())
    except (InvalidOperation, ValueError) as error:
        raise ValidationError('Lượng dự báo phải là chuỗi thập phân hữu hạn, không âm và trong miền số lượng.') from error


def _quantities(record, forecast_dates):
    quality = record.get('quality')
    days = record.get('days')
    if quality == DemandForecastSeries.Quality.INSUFFICIENT_HISTORY and days == []:
        return []
    if quality != DemandForecastSeries.Quality.READY or not isinstance(days, list) or len(days) != HORIZON:
        raise ValidationError('Chuỗi có dự báo phải đủ 30 ngày; chuỗi thiếu lịch sử không có lượng dự báo.')
    if any(not isinstance(day, dict) or day.get('date') != expected for day, expected in zip(days, forecast_dates, strict=True)):
        raise ValidationError('Ngày dự báo phải liên tục, bắt đầu sau ngày chốt.')
    return [_forecast_quantity(day.get('quantity')) for day in days]


def import_synthetic_forecast(payload):
    if not isinstance(payload, dict) or payload.get('kind') != 'synthetic' or payload.get('model') != MODEL_VERSION:
        raise ValidationError('Chỉ nhập kết quả synthetic của mô hình trung bình 28 ngày trong lát thử nghiệm.')
    return _save_forecast(payload, source_kind='synthetic')


def _history_quantities(row, history_dates):
    days = row.get('history', [])
    if days == []:
        return []
    if not isinstance(days, list) or len(days) != HISTORY_DAYS:
        raise ValidationError('Cần đủ 28 ngày khi cung cấp ảnh chụp lịch sử.')
    if any(not isinstance(day, dict) or 'quantity' not in day or day.get('date') != expected
           for day, expected in zip(days, history_dates, strict=True)):
        raise ValidationError('Ngày lịch sử phải liên tục đến ngày chốt.')
    return [None if day.get('quantity') is None else _forecast_quantity(day['quantity']) for day in days]


@transaction.atomic
def _save_forecast(payload, *, source_kind):
    try:
        cutoff = date.fromisoformat(payload.get('forecast_as_of'))
        history_start = cutoff - timedelta(days=HISTORY_DAYS - 1)
        history_dates = [(history_start + timedelta(days=step)).isoformat() for step in range(HISTORY_DAYS)]
        forecast_dates = [(cutoff + timedelta(days=step)).isoformat() for step in range(1, HORIZON + 1)]
    except (TypeError, ValueError, OverflowError) as error:
        raise ValidationError('Ngày chốt dự báo không hợp lệ.') from error
    rows = payload.get('forecasts')
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ValidationError('Tệp dự báo phải chứa ít nhất một chuỗi SKU–cửa hàng.')
    meta = {'source': _label(payload.get('source')), 'source_version': _label(payload.get('source_version')),
            'source_kind': source_kind, 'model_version': MODEL_VERSION, 'cutoff': cutoff, 'history_start': history_start}
    normalized = []
    seen = set()
    for row in rows:
        sku, store = _label(row.get('sku_ref')), _label(row.get('store_ref'))
        if (sku, store) in seen:
            raise ValidationError('Trùng SKU–cửa hàng trong lần dự báo.')
        seen.add((sku, store))
        amounts = _quantities(row, forecast_dates)
        history = _history_quantities(row, history_dates)
        if amounts and None in history:
            raise ValidationError('Chuỗi có dự báo không thể có ngày thiếu trong lịch sử được cung cấp.')
        normalized.append((sku, store, row.get('quality'), amounts, history))
    products = {product.sku: product.pk for product in Product.objects.filter(sku__in={row[0] for row in normalized})}
    stores = {store.code: store for store in Store.objects.select_for_update(of=('self',)).filter(
                  code__in={row[1] for row in normalized}, stock_location__is_central=False,
              ).order_by('pk')}
    if any(sku not in products or store not in stores for sku, store in seen):
        raise ValidationError('SKU hoặc cửa hàng bán lẻ không tồn tại trong danh mục chuẩn.')
    snapshots = sorted((products[sku], stores[store].pk, stores[store].stock_location_id, quality, amounts, history)
                       for sku, store, quality, amounts, history in normalized)
    fingerprint_rows = [row if row[-1] else row[:-1] for row in snapshots]
    raw = json.dumps([meta, fingerprint_rows], sort_keys=True, default=str).encode('utf-8')
    run, created = DemandForecastRun.objects.get_or_create(fingerprint=hashlib.sha256(raw).hexdigest(), defaults=meta)
    if created:
        require_active_locations([store.stock_location_id for store in stores.values()])
        DemandForecastSeries.objects.bulk_create([
            DemandForecastSeries(run=run, product_id=product, store_id=store, location_id=location,
                                 quality=quality, quantities=amounts, history_quantities=history)
            for product, store, location, quality, amounts, history in snapshots
        ])
    return run, created


def totals(series):
    if not series.quantities:
        return None
    quantities = [Decimal(quantity) for quantity in series.quantities]
    return {str(days): format(sum(quantities[:days]), 'f') for days in (7, 14, 30)}
