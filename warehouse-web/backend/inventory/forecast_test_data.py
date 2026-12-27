"""Declared complete test extracts only. Never imported by an application entry point."""
from datetime import timedelta
from decimal import Decimal

from .counter_demand import import_counter_demand
from .models import Store


def confirmed(payload):
    from datetime import date
    last = date.fromisoformat(payload['forecast_as_of']) - timedelta(days=1)
    first = last - timedelta(days=27)
    pairs, coverage, rows = [], [], []
    for row in payload['forecasts']:
        sku, code = row['sku_ref'], row['store_ref']
        pairs.append((sku, code))
        location = Store.objects.get(code=code).stock_location.code
        coverage.append({'sku': sku, 'store_code': code, 'location': location, 'source': 'sales-counter',
                         'complete': True, 'from': first.isoformat(), 'through': last.isoformat()})
        quantity = Decimal(row['days'][0]['quantity']) * 28
        if quantity:
            rows.append(dict(kind='sale', status='COMPLETED', sku=sku, store_code=code, sale_ref=code,
                             line_ref=sku, quantity=str(quantity), completed_at=f'{last}T12:00:00+07:00'))
    return import_counter_demand(cutoff=last, covered_from=first, covered_through=last,
                                 snapshot_version=payload['source_version'], pairs=pairs, rows=rows, coverage=coverage)
