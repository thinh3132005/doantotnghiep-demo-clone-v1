"""Read-only, point-specific replenishment calculation for the warehouse pilot."""

from dataclasses import asdict
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from access_audit.models import AuditEntry
from sales.quantities import validate_sku_quantity

from .business_time import business_date
from .demand_forecasts import HORIZON
from .ledger import read_stock_snapshot
from .location_activity import require_active_locations
from .models import DemandForecastSeries, StockPosition, Store, StoreReplenishmentPolicy
from .qc import effective_policy
from .arrival_window import open_transfer_commitments
from .replenishment_math import calculate_store_shortfall
from .transfers import effective_source_plan, valid_lot


ZERO = Decimal(0)


def read_central_capacity(*, source, product, as_of, usable_through=None):
    plan = effective_source_plan(product, source, as_of=as_of)
    if plan is None:
        return {'status': 'MISSING_PLAN', 'location': source.code}

    positions = list(StockPosition.objects.filter(location=source, lot__product=product).select_related('lot__product'))
    eligible = sum((position.available for position in positions
                    if position.available > ZERO and valid_lot(position.lot, as_of=as_of)
                    and (usable_through is None or position.lot.expires_on is None
                         or position.lot.expires_on >= usable_through)), ZERO)
    protected = plan.planned_demand + plan.safety_stock
    surplus = max(ZERO, eligible - protected)
    return {
        'status': 'READY', 'location': source.code, 'plan_id': plan.pk,
        'effective_from': plan.effective_from.isoformat(),
        **({'stock': {
            **{key: format(sum((getattr(row, key) for row in positions), ZERO), 'f')
               for key in ('physical', 'reserved', 'quarantined')},
            'ineligible_available': format(sum((row.available for row in positions), ZERO) - eligible, 'f'),
        }} if usable_through is not None else {}),
        'calculation': {key: format(amount, 'f') for key, amount in {
            'eligible_available': eligible, 'planned_demand': plan.planned_demand,
            'safety_stock': plan.safety_stock, 'protected': protected, 'surplus': surplus,
        }.items()},
    }


def preview_central_source(*, source, product, as_of, shortfall, usable_through=None):
    result = read_central_capacity(source=source, product=product, as_of=as_of, usable_through=usable_through)
    if result['status'] == 'READY':
        calculation = result['calculation']
        possible = min(shortfall, Decimal(calculation['surplus']))
        if usable_through is not None:
            if product.quantity_step is None:
                return {'status': 'MISSING_QUANTITY_STEP', 'location': source.code}
            possible -= possible % product.quantity_step
        calculation['possible'] = format(possible, 'f')
        calculation['remaining_shortfall'] = format(shortfall - possible, 'f')
    return result


def preview_central_allocation(*, source, product, stores, as_of=None, include_basis=False, simulation=False):
    today = as_of or business_date()
    result = {'sku': product.sku, 'product_name': product.name, 'unit': product.base_unit.code,
              'as_of': today.isoformat(), 'allocations': [], 'skipped': []}
    step = product.quantity_step
    if step is None:
        return {**result, 'status': 'MISSING_QUANTITY_STEP'}
    capacity = read_central_capacity(source=source, product=product, as_of=today)
    if capacity['status'] != 'READY':
        return {**result, 'status': capacity['status']}

    candidates = []
    through = today
    for store in stores:
        preview = preview_store_replenishment(store=store, product=product, as_of=today, simulation=simulation)
        if include_basis:
            result.setdefault('basis', []).append({
                'store_id': store.pk, 'location_id': store.stock_location_id,
                **{key: preview[key] for key in ('store', 'location', 'status', 'policy', 'forecast', 'calculation')},
            })
        row = {'store': store.code, 'location': preview['location']}
        if preview['status'] != 'READY':
            result['skipped'].append({**row, 'status': preview['status']})
            continue
        shortfall = Decimal(preview['calculation']['shortfall'])
        if shortfall > ZERO:
            through = max(through, date.fromisoformat(preview['forecast']['window_end']))
            candidates.append(({**row, 'projected_stockout': preview['projected_stockout']}, shortfall))

    if through > today:
        capacity = read_central_capacity(source=source, product=product, as_of=today, usable_through=through)
        if capacity['status'] != 'READY':
            return {**result, 'status': capacity['status']}
    surplus = Decimal(capacity['calculation']['surplus'])
    allocations, remaining = allocate_surplus(candidates, surplus, step)
    return {**result, 'status': 'READY', 'source': capacity, 'quantity_step': format(step, 'f'),
            'allocations': allocations,
            'total_allocated': format(surplus - remaining, 'f'), 'remaining_surplus': format(remaining, 'f')}


def allocate_surplus(candidates, surplus, step):
    candidates = sorted(candidates, key=lambda item: (
        item[0]['projected_stockout'] is None, item[0]['projected_stockout'], item[0]['store'].casefold(),
    ))
    remaining = surplus
    allocations = []
    for priority, (row, shortfall) in enumerate(candidates, 1):
        limit = min(shortfall, remaining)
        allocation = limit - limit % step
        remaining -= allocation
        allocations.append({
            **row, 'priority': priority, 'shortfall': format(shortfall, 'f'),
            'allocated': format(allocation, 'f'), 'remaining_shortfall': format(shortfall - allocation, 'f'),
        })
    return allocations, remaining


@transaction.atomic
def configure_store_replenishment(*, store, product, effective_from, lead_time_days, safety_stock, reason):
    store = Store.objects.select_for_update(of=("self",)).select_related("stock_location").get(pk=store.pk)
    require_active_locations([store.stock_location_id])
    if store.stock_location.is_central:
        raise ValidationError('Cần chọn một cửa hàng bán lẻ.')
    if type(lead_time_days) is not int or not 1 <= lead_time_days <= HORIZON:
        raise ValidationError('Thời gian giao phải từ 1 đến 30 ngày.')
    if type(effective_from) is not date:
        raise ValidationError('Ngày hiệu lực không hợp lệ.')
    if not isinstance(safety_stock, Decimal) or not safety_stock.is_finite() or safety_stock < 0:
        raise ValidationError('Tồn an toàn phải là số không âm.')
    if safety_stock:
        validate_sku_quantity(product, safety_stock)
    else:
        safety_stock = ZERO
    if not isinstance(reason, str) or not reason.strip():
        raise ValidationError('Cần có căn cứ cấu hình.')
    policy, created = StoreReplenishmentPolicy.objects.get_or_create(
        store=store, product=product, effective_from=effective_from,
        defaults={'lead_time_days': lead_time_days, 'safety_stock': safety_stock, 'reason': reason.strip()},
    )
    if not created:
        if (policy.lead_time_days, policy.safety_stock, policy.reason) != (lead_time_days, safety_stock, reason.strip()):
            raise ValidationError('Đã có phiên bản tại ngày này. Tạo phiên bản có ngày hiệu lực khác.')
        return policy
    AuditEntry.objects.create(
        system_actor='inventory.replenishment.configure', action='inventory.replenishment.policy_created',
        target_kind='StoreReplenishmentPolicy', target_id=str(policy.pk), location=store.stock_location,
        before_state={}, after_state={'store': store.code, 'sku': product.sku, 'effective_from': effective_from.isoformat(),
                                     'lead_time_days': lead_time_days, 'safety_stock': format(safety_stock, 'f')},
        reason=reason.strip(),
    )
    return policy


def preview_store_replenishment(*, store, product, as_of=None, purchase_lead=None, timed_incoming=None, simulation=False):
    today = as_of or business_date()
    location = store.stock_location
    result = {'as_of': today.isoformat(), 'store': store.code, 'location': location.code,
              'sku': product.sku, 'product_name': product.name, 'unit': product.base_unit.code,
              'policy': None, 'forecast': None, 'stock': None, 'calculation': None, 'projected_stockout': None}
    policy = StoreReplenishmentPolicy.objects.filter(store=store, product=product, effective_from__lte=today).order_by('-effective_from').first()
    if policy is None:
        return {**result, 'status': 'MISSING_POLICY'}
    result['policy'] = {'id': policy.pk, 'effective_from': policy.effective_from.isoformat(),
                        'lead_time_days': policy.lead_time_days, 'safety_stock': format(policy.safety_stock, 'f')}
    from .counter_demand import verified_pos
    series = DemandForecastSeries.objects.filter(
        store=store, location=location, product=product, run__cutoff__lte=today,
        run__source_kind='synthetic' if simulation else 'operational',
    ).select_related('run', 'product', 'location', 'store').order_by('-run__cutoff', '-run_id').first()
    if series is None or (not simulation and (series.run.cutoff >= today or not verified_pos(series))):
        return {**result, 'status': 'MISSING_FORECAST'}
    report = series.run
    result['forecast'] = {'id': series.pk, 'run_id': report.pk, 'source': report.source,
                          'source_version': report.source_version, 'source_kind': report.source_kind,
                          'model_version': report.model_version, 'cutoff': report.cutoff.isoformat(),
                          'quality': series.quality}
    if series.quality != DemandForecastSeries.Quality.READY:
        return {**result, 'status': 'INSUFFICIENT_HISTORY'}
    from .demand_forecasts import totals
    result['forecast']['totals'] = totals(series)
    result['forecast']['silent_history'] = not simulation and not any(Decimal(v) for v in series.quantities)
    offset = (today - report.cutoff).days
    forecast = [Decimal(amount) for amount in series.quantities[offset:]]
    lead_days = policy.lead_time_days + (purchase_lead or 0)
    if len(forecast) < lead_days:
        return {**result, 'status': 'INSUFFICIENT_FORECAST_COVERAGE'}

    window_end = today + timedelta(days=lead_days)
    position = read_stock_snapshot(location=location, sku=product.sku)
    expiry_policy = effective_policy(product, on_date=today)
    accepts_no_expiry = (
        expiry_policy is not None and expiry_policy.expiry_mode == 'NOT_APPLICABLE'
    )
    available = sum((row['available'] for row in position['lots']
                     if (row['expires_on'] is None and accepts_no_expiry)
                     or (row['expires_on'] is not None and row['expires_on'] >=
                         window_end)), ZERO)
    if purchase_lead is not None:
        incoming = timed_incoming(policy, window_end)
    else:
        commitments = open_transfer_commitments(location, product, policy, today, window_end)
        shipped = [r for r in commitments if r['status'] != 'APPROVED']
        outstanding = sum((Decimal(r['quantity']) for r in shipped), ZERO)
        incoming = sum((Decimal(r['quantity']) for r in shipped if r['counted']), ZERO)
        # No source references, document numbers or lot identities for destination-only readers.
        result['incoming'] = {
            'outstanding': format(outstanding, 'f'), 'excluded': format(outstanding - incoming, 'f'),
            'estimates': [{'eta': r['estimated_arrival'], 'quantity': r['quantity'], 'counted': r['counted']}
                          for r in shipped],
        }
    calculation = calculate_store_shortfall(daily_forecast=forecast,
                                            lead_time_days=lead_days, safety_stock=policy.safety_stock,
                                            available=available, confirmed_incoming=incoming)
    result['stock'] = {key: format(position[key], 'f') for key in ('physical', 'reserved', 'quarantined')}
    result['stock']['expired_available'] = format(position['available'] - available, 'f')
    result['forecast']['window_start'] = (today + timedelta(days=1)).isoformat()
    result['forecast']['window_end'] = window_end.isoformat()
    result['calculation'] = {key: format(value, 'f') for key, value in asdict(calculation).items()}
    # Priority remains conservative: no unconfirmed ETA can postpone the stockout date.
    remaining = available
    if not remaining:
        result['projected_stockout'] = today.isoformat()
    else:
        for day, demand in enumerate(forecast, 1):
            remaining -= demand
            if remaining <= ZERO:
                result['projected_stockout'] = (today + timedelta(days=day)).isoformat()
                break
    return {**result, 'status': 'READY'}
