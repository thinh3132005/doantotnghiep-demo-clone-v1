from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase

from access_audit.models import AuditEntry
from sales.models import Product

from . import test_demand_forecasts as fixtures
from .demand_forecasts import import_synthetic_forecast
from .ledger import apply_stock_change
from .models import StockLedgerEntry, StockLot, StockTransfer, Store, StoreReplenishmentPolicy, TransferAllocation, TransferLine
from .replenishment_preview import configure_store_replenishment, preview_store_replenishment


class ReplenishmentPreviewTests(TestCase):
    cutoff = fixtures.DemandForecastTests.cutoff
    url = '/api/inventory/replenishment/preview/'

    @classmethod
    def setUpTestData(cls):
        fixtures.DemandForecastTests.setUpTestData.__func__(cls)
        cls.store = Store.objects.select_related('stock_location').get(code='STORE-A')
        cls.product = Product.objects.get(sku='FORECAST-SKU')

    def policy(self, **overrides):
        args = {'store': self.store, 'product': self.product, 'effective_from': self.cutoff,
                'lead_time_days': 2, 'safety_stock': Decimal(3), 'reason': 'Kịch bản kiểm thử'}
        return configure_store_replenishment(**(args | overrides))

    def preview(self, date=None, store=None):
        return preview_store_replenishment(store=store or self.store, product=self.product, as_of=date or self.cutoff, simulation=True)

    def test_policy_is_effective_dated_explicit_and_audited(self):
        self.assertEqual(self.preview()['status'], 'MISSING_POLICY')
        call_command('configure_store_replenishment', '--sku', self.product.sku, '--store', self.store.code,
                     '--effective-from', str(self.cutoff), '--lead-time-days', '2', '--safety-stock', '0',
                     '--reason', 'Đặt rõ mức 0 cho kiểm thử', stdout=StringIO())
        self.assertEqual(self.preview()['policy']['safety_stock'], '0.000000')
        future = self.policy(effective_from=self.cutoff + timedelta(days=1), lead_time_days=30)
        self.assertEqual(self.preview(self.cutoff + timedelta(days=1))['policy']['id'], future.pk)
        self.assertEqual(self.policy(effective_from=future.effective_from, lead_time_days=30).pk, future.pk)
        for kwargs in ({}, {'lead_time_days': 0}, {'lead_time_days': 31}, {'safety_stock': Decimal('0.5')}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                self.policy(**kwargs)
        self.assertEqual(StoreReplenishmentPolicy.objects.count(), 2)
        self.assertEqual(AuditEntry.objects.filter(action='inventory.replenishment.policy_created').count(), 2)

    def test_preview_blocks_missing_history_or_dates(self):
        self.policy(lead_time_days=30)
        self.assertEqual(self.preview()['status'], 'MISSING_FORECAST')
        import_synthetic_forecast(fixtures.DemandForecastTests().payload())
        other = Store.objects.get(code='STORE-B')
        self.policy(store=other)
        self.assertEqual(self.preview(store=other)['status'], 'INSUFFICIENT_HISTORY')
        out = self.preview(self.cutoff + timedelta(days=1))
        self.assertEqual(out['status'], 'INSUFFICIENT_FORECAST_COVERAGE')
        self.assertIsNone(out['calculation'])

    def test_api_aligns_dates_and_excludes_expired_and_unshipped_stock(self):
        self.policy()
        payload = fixtures.DemandForecastTests().payload()
        for number, row in enumerate(payload['forecasts'][0]['days'], 1):
            row['quantity'] = str(number + 3)
        import_synthetic_forecast(payload)
        today = self.cutoff + timedelta(days=1)
        valid = StockLot.objects.create(product=self.product, receipt_line_ref='VALID', expires_on=today + timedelta(days=2))
        expired = StockLot.objects.create(product=self.product, receipt_line_ref='EXPIRED', expires_on=self.cutoff)
        for lot, physical, held, isolated in [(valid, '7', '1', '2'), (expired, '5', '0', '0')]:
            apply_stock_change(location=self.first, lot=lot, physical_delta=Decimal(physical),
                               reserved_delta=Decimal(held), quarantined_delta=Decimal(isolated),
                               system_actor='test', reason='Fixture xem thiếu hụt', reference='STOCK-FIXTURE')
        for status, shipped in [('PARTIAL', '4'), ('APPROVED', '20')]:
            transfer = StockTransfer.objects.create(code=status, source=self.second, destination=self.first,
                                                    status=status, reason='Fixture đang về', created_by=self.viewer)
            line = TransferLine.objects.create(transfer=transfer, product=self.product, quantity=Decimal(shipped))
            TransferAllocation.objects.create(line=line, lot=valid, quantity=Decimal(shipped),
                                              received=Decimal(1), closed_shortage=Decimal(1))
        before = StockLedgerEntry.objects.count()
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.url, {'store': 'STORE-B', 'sku': self.product.sku}).status_code, 404)
        with patch('inventory.replenishment_preview.business_date', return_value=today):
            response = self.client.get(self.url, {'store': 'STORE-A', 'sku': self.product.sku, 'simulation': '1'})
        self.assertEqual(response.status_code, 200)
        out = response.json()
        self.assertEqual(out['forecast']['window_start'], (today + timedelta(days=1)).isoformat())
        self.assertEqual(out['stock'], {'physical': '12.000000', 'reserved': '1.000000', 'quarantined': '2.000000',
                                        'expired_available': '5.000000'})
        self.assertEqual({key: Decimal(value) for key, value in out['calculation'].items()},
                         {'lead_time_demand': 11, 'safety_stock': 3, 'available': 4, 'confirmed_incoming': 0,
                          'inventory_position': 4, 'reorder_point': 14, 'shortfall': 10})
        self.assertEqual(Decimal(out['incoming']['excluded']), 2)
        self.assertEqual(StockLedgerEntry.objects.count(), before)
        self.assertEqual(self.client.post(self.url, {}).status_code, 405)

    def test_no_fallback_or_ai_generation(self):
        self.policy()
        run, _ = import_synthetic_forecast(fixtures.DemandForecastTests().payload())
        self.client.force_login(self.viewer)
        params = {'store': 'STORE-A', 'sku': self.product.sku}
        with patch('inventory.replenishment_preview.business_date', return_value=self.cutoff + timedelta(days=1)):
            self.assertEqual(self.client.get(self.url, params).json()['status'], 'MISSING_FORECAST')
            self.assertEqual(self.client.get(self.url, params | {'simulation': '1'}).json()['status'], 'READY')
            type(run).objects.filter(pk=run.pk).update(source_kind='operational', source='sales-counter')
            self.assertEqual(self.client.get(self.url, params).json()['status'], 'MISSING_FORECAST')
        result = self.client.post('/api/inventory/ai/demand-forecasts/run/')
        self.assertEqual(result.json()['status'], 'MISSING_FORECAST')
        self.assertEqual(type(run).objects.count(), 1)
