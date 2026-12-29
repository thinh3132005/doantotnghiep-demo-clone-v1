from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import include, path

from access_audit.models import StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from config.urls import urlpatterns as host_patterns

from .counter_demand import import_counter_demand
from .models import StockLocation, StockTransfer, TransferLine
from .test_counter_integration import fixture
from .transfer_permissions import ACTIONS


urlpatterns = [
    path('api/inventory/analytics-read/', include('inventory.analytics_read_urls')),
    *host_patterns,
]


@override_settings(ROOT_URLCONF=__name__)
class AnalyticsReadContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor, cls.point, cls.lots = fixture()

    def setUp(self):
        self.client.force_login(self.actor)

    def test_read_projections_require_stock_scope_and_exclude_operational_details(self):
        with patch('inventory.counter_demand.business_date', return_value=date(2026, 12, 2)):
            run, _ = import_counter_demand(cutoff=date(2026, 12, 1), covered_from=date(2026, 11, 4),
                                           covered_through=date(2026, 12, 1), snapshot_version='for-export',
                                           coverage=[{'sku':'COUNTER', 'store_code':'SHOP', 'location':'C-P1', 'source':'sales-counter',
                            'complete':True, 'from':'2026-11-04', 'through':'2026-12-01'}], pairs=[('COUNTER', 'SHOP')], rows=[])
        endpoint = '/api/inventory/analytics-read/'
        forecast = self.client.get(endpoint + 'forecasts/', {'id': run.series.get().pk}).json()
        self.assertEqual(forecast['totals']['30'], '0.000000')
        self.assertEqual(forecast['source_kind'], 'operational')
        self.assertEqual(self.client.get(endpoint + 'stock/', {'location': self.point.code, 'sku': 'COUNTER'}).status_code, 200)
        ledger = self.client.get(endpoint + 'ledger/', {'location': self.point.code}).json()['results']
        self.assertTrue(ledger)
        self.assertNotIn('actor', ledger[0])
        self.assertNotIn('reason', ledger[0])
        self.assertEqual(ledger[0]['unit'], 'EA')
        expiry = self.client.get(endpoint + 'expiry-alerts/', {'location': self.point.code})
        self.assertEqual(expiry.status_code, 200, expiry.content)
        self.assertNotIn('can_configure', expiry.json())
        self.assertEqual(expiry.json()['results'][0]['unit'], 'EA')
        self.assertEqual(self.client.post(endpoint + 'transfers/').status_code, 405)
        self.client.force_login(get_user_model().objects.create_user(username='outside-analytics'))
        self.assertEqual(self.client.get(endpoint + 'forecasts/').status_code, 403)

    def test_analytics_transfer_requires_both_points_and_excludes_operational_notes(self):
        central = StockLocation.objects.create(code='CENTRAL', name='Kho trung tâm', is_central=True)
        grant = StaffProfileGrant.objects.get(user=self.actor, profile=StaffProfile.POINT_OPERATIONS)
        StaffActionGrant.objects.create(profile_grant=grant, action_code=ACTIONS['view'][0])
        transfer = StockTransfer.objects.create(code='TR', source=central, destination=self.point,
                                                reason='internal-only', created_by=self.actor)
        TransferLine.objects.create(transfer=transfer, product=self.lots[0].product, quantity=Decimal(2))
        url = '/api/inventory/analytics-read/transfers/'
        self.assertEqual(self.client.get(url).json()['results'], [])
        StaffLocationGrant.objects.create(user=self.actor, location=central)
        rows = self.client.get(url, {'sku': 'COUNTER'}).json()['results']
        self.assertEqual(rows[0]['lines'], [{'sku': 'COUNTER', 'quantity': '2.000000', 'unit': 'EA'}])
        self.assertNotIn('reason', rows[0])
        self.assertNotIn('created_by', rows[0])
