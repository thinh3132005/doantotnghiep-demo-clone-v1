"""Operational demand adapter for a complete, versioned Sales extract."""

from collections import defaultdict
from datetime import date, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.dateparse import parse_datetime

from .business_time import BUSINESS_TIMEZONE, business_date
from .counter_sales import _command
from .delivery_return_receiving import _quantity
from .demand_forecasts import HISTORY_DAYS, HORIZON, _save_forecast
from .models import DemandForecastRun, DemandForecastSeries
from .reservations import _code


@transaction.atomic
def import_counter_demand(*, cutoff, covered_from, covered_through, snapshot_version, pairs, rows):
    """Import once from an authorized complete Sales snapshot. No outbound network calls."""
    if any(type(day) is not date for day in (cutoff, covered_from, covered_through)):
        raise ValidationError('Ngày chốt và khoảng dữ liệu phải là ngày nghiệp vụ.')
    try:
        first = cutoff - timedelta(days=HISTORY_DAYS - 1)
    except OverflowError as error:
        raise ValidationError('Ngày chốt không hợp lệ.') from error
    if not covered_from <= first <= cutoff <= covered_through or covered_through >= business_date():
        raise ValidationError('Cần đủ 28 ngày đã khóa dữ liệu, trước ngày nghiệp vụ hiện tại.')
    snapshot_version = _code(snapshot_version, 'phiên bản nguồn')
    if not isinstance(pairs, (list, tuple)) or any(
        not isinstance(pair, (list, tuple)) or len(pair) != 2 for pair in pairs
    ) or not isinstance(rows, (list, tuple)):
        raise ValidationError('Danh sách cặp SKU–cửa hàng hoặc dòng bán không hợp lệ.')
    scope = {(_code(sku, 'SKU'), _code(store, 'mã cửa hàng')) for sku, store in pairs}
    if not scope:
        raise ValidationError('Cần danh sách SKU và cửa hàng có độ phủ dữ liệu.')
    totals = defaultdict(Decimal)
    seen = {}
    business_tz = ZoneInfo(BUSINESS_TIMEZONE)
    for row in rows:
        if not isinstance(row, dict):
            raise ValidationError('Dòng nguồn bán không hợp lệ.')
        if row.get('kind') == 'return' or row.get('status') in ('DRAFT', 'CANCELLED'):
            continue
        if row.get('kind') != 'sale' or row.get('status') != 'COMPLETED':
            raise ValidationError('Loại hoặc trạng thái giao dịch trong nguồn bán không hợp lệ.')
        key = (_code(row.get('sale_ref'), 'mã bán'), _code(row.get('line_ref'), 'mã dòng'))
        pair = (_code(row.get('sku'), 'SKU'), _code(row.get('store_code'), 'mã cửa hàng'))
        try:
            stamp = parse_datetime(row.get('completed_at'))
        except (TypeError, ValueError, OverflowError) as error:
            raise ValidationError('Thời điểm hoàn tất phải có múi giờ.') from error
        if stamp is None or stamp.utcoffset() is None:
            raise ValidationError('Thời điểm hoàn tất phải có múi giờ.')
        day = stamp.astimezone(business_tz).date()
        quantity = _quantity(row.get('quantity'))
        value = (pair, stamp, quantity)
        if key in seen:
            if seen[key] != value:
                raise ValidationError('Dòng bán lặp có nội dung khác.')
            continue
        seen[key] = value
        if pair not in scope or not covered_from <= day <= covered_through:
            raise ValidationError('Dòng bán nằm ngoài phạm vi dữ liệu xác nhận.')
        if first <= day <= cutoff:
            totals[pair] += quantity
    forecast_dates = [(cutoff + timedelta(days=offset)).isoformat() for offset in range(1, HORIZON + 1)]
    forecasts = []
    for sku, store in sorted(scope):
        daily = format(totals[sku, store] / Decimal(HISTORY_DAYS), 'f')
        forecasts.append({'sku_ref': sku, 'store_ref': store, 'quality': DemandForecastSeries.Quality.READY,
                          'days': [{'date': day, 'quantity': daily} for day in forecast_dates]})
    source_key = sha256(f'{snapshot_version}\n{cutoff.isoformat()}'.encode()).hexdigest()
    normalized = [
        [key, pair, stamp.astimezone(timezone.utc).isoformat(), f'{quantity:.6f}']
        for key, (pair, stamp, quantity) in sorted(seen.items())
    ]
    command, created = _command('inventory:counter-demand', source_key, 'import', {
        'snapshot_version': snapshot_version, 'cutoff': cutoff.isoformat(),
        'covered_from': covered_from.isoformat(), 'covered_through': covered_through.isoformat(),
        'pairs': sorted(scope), 'sales': normalized,
    })
    if not created:
        return DemandForecastRun.objects.get(pk=command.result['forecast_run_id']), False
    run, saved = _save_forecast({
        'source': 'sales-counter', 'source_version': snapshot_version,
        'forecast_as_of': cutoff.isoformat(), 'forecasts': forecasts,
    }, source_kind='operational')
    command.result = {'forecast_run_id': run.pk}
    command.save(update_fields=['result'])
    return run, saved
