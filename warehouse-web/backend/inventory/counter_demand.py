"""Operational demand adapter for a complete, versioned Sales extract."""

from collections import defaultdict
from datetime import date, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.dateparse import parse_datetime

from sales.models import Product
from sales.quantities import validate_sku_quantity
from .business_time import BUSINESS_TIMEZONE, business_date
from .counter_sales import _command
from .delivery_return_receiving import _quantity
from .demand_forecasts import HISTORY_DAYS, HORIZON, _save_forecast
from .models import DemandForecastRun, DemandForecastSeries
from .reservations import _code


@transaction.atomic
def import_counter_demand(*, cutoff, covered_from, covered_through, snapshot_version, pairs, rows, coverage=None):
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
    from .models import Store
    if len(scope) != len(pairs) or not isinstance(coverage, list) or len(coverage) != len(scope):
        raise ValidationError('Cần xác nhận độ phủ cho từng SKU, cửa hàng và điểm tồn.')
    verified = {}
    for entry in coverage:
        if not isinstance(entry, dict):
            raise ValidationError('Thiếu xác nhận nguồn POS.')
        pair = (entry.get('sku'), entry.get('store_code'))
        if (not all(isinstance(x, str) for x in pair) or pair not in scope or pair in verified
                or entry.get('complete') is not True or entry.get('source') != 'sales-counter'
                or entry.get('from') != covered_from.isoformat() or entry.get('through') != covered_through.isoformat()):
            raise ValidationError('Độ phủ POS không khớp kỳ nhập hoặc phạm vi.')
        verified[pair] = _code(entry.get('location'), 'điểm tồn')
    products = {p.sku: p for p in Product.objects.filter(
        sku__in={sku for sku, _ in scope}).select_related('base_unit').order_by('pk')}
    for sku, _ in scope:
        if sku not in products:
            raise ValidationError('SKU không khớp danh mục chuẩn.')
    for entry in coverage:
        product = products[entry['sku']]
        if ('unit' in entry and entry['unit'] != product.base_unit.code
                or 'quantity_step' in entry and _quantity(entry['quantity_step']) != product.quantity_step):
            raise ValidationError('Đơn vị hoặc bước số lượng không khớp danh mục chuẩn.')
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
        if pair not in scope:
            raise ValidationError('Dòng bán nằm ngoài phạm vi dữ liệu xác nhận.')
        quantity = validate_sku_quantity(products[pair[0]], _quantity(row.get('quantity')))
        value = (pair, stamp, quantity)
        if key in seen:
            if seen[key] != value:
                raise ValidationError('Dòng bán lặp có nội dung khác.')
            continue
        seen[key] = value
        if pair not in scope or not covered_from <= day <= covered_through:
            raise ValidationError('Dòng bán nằm ngoài phạm vi dữ liệu xác nhận.')
        if first <= day <= cutoff:
            totals[pair, day] += quantity
    forecast_dates = [(cutoff + timedelta(days=offset)).isoformat() for offset in range(1, HORIZON + 1)]
    history_dates = [first + timedelta(days=offset) for offset in range(HISTORY_DAYS)]
    forecasts = []
    for sku, store in sorted(scope):
        observed = [totals[(sku, store), day] for day in history_dates]
        daily = format(sum(observed, Decimal(0)) / Decimal(HISTORY_DAYS), 'f')
        forecasts.append({'sku_ref': sku, 'store_ref': store, 'quality': DemandForecastSeries.Quality.READY,
                          'history': [{'date': day.isoformat(), 'quantity': format(amount, 'f')}
                                      for day, amount in zip(history_dates, observed, strict=True)],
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
        if command.result.get('coverage') != sorted([*pair, loc] for pair, loc in verified.items()):
            raise ValidationError('Phiên bản cũ chưa xác minh hoặc điểm tồn khác. Cần phiên bản nguồn mới.')
        return DemandForecastRun.objects.get(pk=command.result['forecast_run_id']), False
    mappings = dict(Store.objects.select_for_update(of=('self',)).filter(
        code__in={store for _, store in scope}, stock_location__is_central=False,
        stock_location__is_active=True).order_by('pk').values_list('code', 'stock_location__code'))
    if any(mappings.get(pair[1]) != loc for pair, loc in verified.items()):
        raise ValidationError('Điểm tồn không khớp cửa hàng.')
    run, saved = _save_forecast({
        'source': 'sales-counter', 'source_version': snapshot_version,
        'forecast_as_of': cutoff.isoformat(), 'forecasts': forecasts,
    }, source_kind='operational')
    if not saved:
        raise ValidationError('Không thể xác nhận hồi tố lần dự báo cũ.')
    command.result = {
        'forecast_run_id': run.pk, 'coverage': sorted([*pair, loc] for pair, loc in verified.items()),
        'from': covered_from.isoformat(), 'through': covered_through.isoformat(),
        'proofs': {str(s.pk): proof(s) for s in run.series.select_related('run')},
    }
    command.save(update_fields=['result'])
    return run, saved


def proof(series):
    import json
    run = series.run
    data = [run.pk, run.source, run.source_version, run.model_version, run.cutoff.isoformat(),
            run.history_start.isoformat(), series.pk, series.product_id, series.store_id,
            series.location_id, series.quality, series.quantities, series.history_quantities,
            series.product.base_unit_id, series.product.base_unit.code, str(series.product.quantity_step)]
    return sha256(json.dumps(data).encode()).hexdigest()


def verified_pos(series):
    from .models import InventoryCommandResult
    from .demand_forecasts import MODEL_VERSION
    run = series.run
    if (series.quality != DemandForecastSeries.Quality.READY
            or not isinstance(series.quantities, list)
            or run.source_kind != 'operational' or run.source != 'sales-counter' or run.model_version != MODEL_VERSION
            or run.cutoff - run.history_start != timedelta(days=HISTORY_DAYS - 1)
            or series.store.stock_location_id != series.location_id or len(series.quantities) != HORIZON):
        return False
    try:
        from .demand_forecasts import _forecast_quantity
        history = [Decimal(v) for v in series.history_quantities]
        if len(history) != HISTORY_DAYS or any(not q.is_finite() or q < 0 for q in history):
            return False
        expected = Decimal(_forecast_quantity(format(sum(history) / Decimal(HISTORY_DAYS), 'f')))
        values = [Decimal(v) for v in series.quantities]
        if not all(v.is_finite() and v >= 0 and v == expected for v in values):
            return False
    except (ArithmeticError, ValueError, TypeError, ValidationError):
        return False
    key = sha256(f'{run.source_version}\n{run.cutoff.isoformat()}'.encode()).hexdigest()
    result = InventoryCommandResult.objects.filter(source='inventory:counter-demand', operation='import',
                                                   event_id=key).values_list('result', flat=True).first() or {}
    if not isinstance(result, dict) or not isinstance(result.get('proofs'), dict) or not isinstance(result.get('coverage'), list):
        return False
    try:
        start, end = date.fromisoformat(result['from']), date.fromisoformat(result['through'])
    except (KeyError, TypeError, ValueError):
        return False
    return (start <= run.history_start <= run.cutoff <= end
            and result.get('forecast_run_id') == run.pk
            and [series.product.sku, series.store.code, series.location.code] in result.get('coverage', [])
            and result.get('proofs', {}).get(str(series.pk)) == proof(series))


def require_pos_basis(proposal, *, new_draft_at=None):
    rows = proposal.snapshot.get('basis') or []
    for row in rows:
        if row.get('status') != 'READY':
            continue
        ref = row.get('forecast') or {}
        series = DemandForecastSeries.objects.select_related('run', 'store', 'location', 'product').filter(
            pk=ref.get('id'), run_id=ref.get('run_id'), product_id=proposal.product_id,
            store_id=row.get('store_id'), location_id=row.get('location_id')).first()
        if not series or not verified_pos(series) or ref.get('source_kind') != 'operational':
            raise ValidationError('Căn cứ dự báo chưa xác minh nguồn POS. Cần lập lại đề xuất.')
        if new_draft_at is not None:
            span = (date.fromisoformat(ref['window_end']) - date.fromisoformat(ref['window_start'])).days + 1
            age = (new_draft_at - series.run.cutoff).days
            if span < 1 or age < 1 or age + span > HORIZON:
                raise ValidationError('Dự báo không còn bao phủ thời gian giao hàng. Cần lập lại đề xuất.')
    if not any(row.get('status') == 'READY' for row in rows):
        raise ValidationError('Thiếu căn cứ POS đã xác minh.')
