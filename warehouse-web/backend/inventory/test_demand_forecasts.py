from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase

from access_audit.models import StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from sales.models import Product, UnitOfMeasure

from .demand_forecasts import MODEL_VERSION, import_synthetic_forecast
from .models import DemandForecastRun, DemandForecastSeries, StockLedgerEntry, StockLocation, Store
from .permissions import VIEW_STOCK_ACTION


class DemandForecastTests(TestCase):
    cutoff = date(2026, 12, 2)
    url = '/api/inventory/demand-forecasts/'

    @classmethod
    def setUpTestData(cls):
        unit = UnitOfMeasure.objects.create(code='EA', name='Cái')
        Product.objects.create(sku='FORECAST-SKU', name='Hàng giả lập', base_unit=unit, quantity_step=Decimal('1'))
        cls.first = StockLocation.objects.create(code='FC-A', name='Điểm A')
        cls.second = StockLocation.objects.create(code='FC-B', name='Điểm B')
        Store.objects.create(code='STORE-A', stock_location=cls.first)
        Store.objects.create(code='STORE-B', stock_location=cls.second)
        cls.viewer = get_user_model().objects.create_user(username='forecast-viewer')
        profile = StaffProfileGrant.objects.create(user=cls.viewer, profile=StaffProfile.POINT_OPERATIONS)
        StaffActionGrant.objects.create(profile_grant=profile, action_code=VIEW_STOCK_ACTION)
        StaffLocationGrant.objects.create(user=cls.viewer, location=cls.first)

    def payload(self):
        return {'source': 'fixture', 'source_version': 'v1', 'kind': 'synthetic', 'model': MODEL_VERSION,
                'forecast_as_of': self.cutoff.isoformat(), 'forecasts': [
                    {'sku_ref': 'FORECAST-SKU', 'store_ref': 'STORE-A', 'quality': 'READY',
                     'days': [{'date': (self.cutoff + timedelta(days=day)).isoformat(), 'quantity': '2.1250001'}
                              for day in range(1, 31)]},
                    {'sku_ref': 'FORECAST-SKU', 'store_ref': 'STORE-B', 'quality': 'INSUFFICIENT_RECENT_HISTORY', 'days': []},
                ]}

    def test_command_saves_forecast_and_import_is_idempotent(self):
        output = StringIO()
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'synthetic.json'
            path.write_text(json.dumps(self.payload()), encoding='utf-8')
            call_command('import_synthetic_forecast', str(path), stdout=output)
        self.assertIn('saved', output.getvalue())
        run = DemandForecastRun.objects.get()
        same_payload = self.payload()
        same_payload['forecasts'].reverse()
        self.assertEqual(import_synthetic_forecast(same_payload), (run, False))
        self.assertEqual(run.series.count(), 2)
        self.assertEqual(run.history_start, self.cutoff - timedelta(days=27))
        self.assertFalse(StockLedgerEntry.objects.exists())

    def test_rejects_public_dataset_unknown_store_and_incomplete_days(self):
        for change in ('public', 'store', 'date', 'quantity', 'duplicate'):
            with self.subTest(change=change):
                payload = self.payload()
                first, second = payload['forecasts']
                if change == 'public':
                    payload['kind'] = 'public_research'
                elif change == 'store':
                    second['store_ref'] = 'CA_1'
                elif change == 'date':
                    first['days'].pop()
                elif change == 'quantity':
                    first['days'][0]['quantity'] = 'NaN'
                else:
                    payload['forecasts'].append(first)
                with self.assertRaises(ValidationError):
                    import_synthetic_forecast(payload)
        self.assertFalse(DemandForecastRun.objects.exists())

    def test_api_returns_scoped_forecast_and_missing_history(self):
        import_synthetic_forecast(self.payload())
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.viewer)
        rows = self.client.get(self.url, {'sku': 'forecast-sku'}).json()
        self.assertEqual(rows['count'], 1)
        self.assertEqual(self.client.get(self.url, {'sku_q': 'e', 'store_q': 'ore-a'}).json()['count'], 1)
        self.assertEqual(self.client.get(self.url, {'sku_q': 'sku', 'store_q': 'ore-b'}).json()['count'], 0)
        self.assertEqual(self.client.get(self.url, {'store': 'STORE-B'}).json()['count'], 0)
        detail = self.client.get(self.url, {'id': rows['results'][0]['id']}).json()
        self.assertEqual(detail['source_kind'], 'synthetic')
        self.assertEqual(detail['totals'], {'7': '14.875000', '14': '29.750000', '30': '63.750000'})
        self.assertEqual(len(detail['days']), 30)
        self.assertEqual(detail['history'], [])
        self.assertEqual(detail['days'][-1]['date'], '2027-01-01')
        missing = DemandForecastSeries.objects.get(store__code='STORE-B')
        self.assertEqual(self.client.get(self.url, {'id': missing.pk}).status_code, 404)
        StaffLocationGrant.objects.create(user=self.viewer, location=self.second)
        row = self.client.get(self.url, {'id': missing.pk}).json()
        self.assertEqual(row['quality'], 'INSUFFICIENT_RECENT_HISTORY')
        self.assertEqual(row['days'], [])
        self.assertIsNone(row['totals'])
        self.assertEqual(self.client.post(self.url, {}).status_code, 405)

    def test_history_preserves_missing_observations_and_zeros_in_scope(self):
        payload = self.payload()
        missing = payload['forecasts'][1]
        missing['history'] = [
            {'date': (self.cutoff - timedelta(days=offset)).isoformat(),
             'quantity': None if offset == 27 else '0'}
            for offset in range(27, -1, -1)
        ]
        run, _ = import_synthetic_forecast(payload)
        self.assertEqual(import_synthetic_forecast(payload), (run, False))
        item = run.series.get(store__code='STORE-B')
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.url, {'id': item.pk}).status_code, 404)
        StaffLocationGrant.objects.create(user=self.viewer, location=self.second)
        detail = self.client.get(self.url, {'id': item.pk}).json()
        self.assertIsNone(detail['history'][0]['quantity'])
        self.assertEqual(detail['history'][-1]['quantity'], '0.000000')
        self.assertEqual(detail['days'], [])
        missing['history'][0]['date'] = missing['history'][1]['date']
        with self.assertRaises(ValidationError):
            import_synthetic_forecast(payload)
