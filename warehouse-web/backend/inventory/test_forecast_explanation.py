from decimal import Decimal
from django.test import TestCase
from .models import StockLedgerEntry, StockTransfer, DemandForecastRun
from .test_purchase_replenishment import PurchaseScenario


class ExplanationTests(TestCase):
    def setUp(self):
        self.case = PurchaseScenario()
        self.product = self.case.product()
        self.client.force_login(self.case.clerk)

    def preview(self):
        response = self.client.get('/api/inventory/replenishment/preview/', {
            'sku': self.product.sku, 'store': self.case.stores[0].code})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_partial_once_and_ineligible_arrivals(self):
        self.case.transfer(self.product, 'ON-TIME', 3, received=2, status='PARTIAL')
        self.case.transfer(self.product, 'LATE', 4, offset=-3)
        self.case.transfer(self.product, 'SHORT', 8, expires=1)
        self.case.transfer(self.product, 'FUTURE', 16, offset=1)
        self.case.transfer(self.product, 'UNKNOWN', 32)
        StockTransfer.objects.filter(code='UNKNOWN').update(dispatched_at=None)
        self.case.transfer(self.product, 'HOLD', 64, status='APPROVED')
        self.case.lot(self.product, 'SHORT-SOURCE', physical=99, expires=1)
        self.case.lot(self.product, 'SHORT-DEST', physical=5, expires=1, location=self.case.stores[0].stock_location)
        count = StockLedgerEntry.objects.count()
        row = self.preview()
        self.assertEqual(row, self.preview())
        self.assertEqual(row['status'], 'READY')
        self.assertEqual(Decimal(row['stock']['physical']), 7)
        self.assertEqual(Decimal(row['calculation']['available']), 2)
        self.assertEqual(Decimal(row['incoming']['outstanding']), 61)
        self.assertEqual(Decimal(row['incoming']['excluded']), 60)
        self.assertEqual(Decimal(row['calculation']['confirmed_incoming']), 1)
        self.assertEqual(Decimal(row['calculation']['shortfall']), 2)
        self.assertEqual(Decimal(row['central_source']['calculation']['eligible_available']), 8)
        self.assertEqual([Decimal(x) for x in row['forecast']['totals'].values()], [14,28,60])
        self.assertNotIn('ON-TIME', str(row))
        self.assertEqual(StockLedgerEntry.objects.count(), count)

    def test_model_identity_and_incomplete_path_fail_closed(self):
        run = DemandForecastRun.objects.get()
        series = run.series.get(store=self.case.stores[0])
        self.assertEqual(self.preview()['status'], 'READY')
        history = series.history_quantities
        for invalid in [[], ['0'] * 28, list(reversed(history))]:
            run.series.filter(pk=series.pk).update(history_quantities=invalid)
            self.assertEqual(self.preview()['status'], 'MISSING_FORECAST')
        run.series.filter(pk=series.pk).update(history_quantities=history)
        original = run.model_version
        DemandForecastRun.objects.filter(pk=run.pk).update(model_version='poisson-research')
        self.assertEqual(self.preview()['status'], 'MISSING_FORECAST')
        DemandForecastRun.objects.filter(pk=run.pk).update(model_version=original)
        for invalid in [['1']*29, ['NaN']*30, ['-1']*30, ['1']*30]:
            run.series.filter(pk=series.pk).update(quantities=invalid)
            self.assertEqual(self.preview()['status'], 'MISSING_FORECAST')
