from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from access_audit.models import AuditEntry, StaffProfile, StaffProfileGrant, StaffLocationGrant, StaffActionGrant
from sales.models import Product, UnitOfMeasure
from .expiry_alerts import alert_level, configure_alerts, thresholds
from .ledger import apply_stock_change
from .models import StockLocation, StockLot, StockPosition, StockLedgerEntry, QCPolicyVersion
from .permissions import VIEW_STOCK_ACTION
from .qc import CONFIGURE


class ExpiryAlertTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username='expiry-reader')
        cls.manager = get_user_model().objects.create_user(username='expiry-manager')
        cls.other = get_user_model().objects.create_user(username='expiry-other')
        cls.location = StockLocation.objects.create(code='EXP-A', name='Kho A', is_central=True)
        cls.hidden = StockLocation.objects.create(code='EXP-B', name='Kho B')
        unit = UnitOfMeasure.objects.create(code='EXP-EA', name='Cái')
        cls.product = Product.objects.create(sku='EXP-SKU', name='Hàng có hạn dùng', base_unit=unit, quantity_step=Decimal('1'))
        cls.no_expiry = Product.objects.create(sku='EXP-NO', name='Hàng không hạn dùng', base_unit=unit, quantity_step=Decimal('1'))
        for user, profile, actions in ((cls.user, StaffProfile.POINT_OPERATIONS, [VIEW_STOCK_ACTION]),
                                       (cls.manager, StaffProfile.MANAGEMENT, [CONFIGURE])):
            grant = StaffProfileGrant.objects.create(user=user, profile=profile)
            StaffLocationGrant.objects.create(user=user, location=cls.location)
            for action in actions:
                StaffActionGrant.objects.create(profile_grant=grant, action_code=action)

    def lot(self, days, location=None, product=None, suffix=''):
        lot = StockLot.objects.create(product=product or self.product,
                                      receipt_line_ref=f'EXP-{days}-{suffix}', supplier_lot_code=f'LOT-{days}',
                                      expires_on=date(2026, 11, 23) + timedelta(days=days) if days is not None else None)
        apply_stock_change(location=location or self.location, lot=lot, physical_delta=Decimal('5'),
                           quarantined_delta=Decimal('2'), system_actor='inventory.test', reason='Test cảnh báo', reference=f'EXP-{lot.pk}')
        return lot

    def get(self, query=''):
        with patch('inventory.expiry_alerts.timezone.now', return_value=datetime(2026, 11, 22, 17, 1, tzinfo=dt_timezone.utc)):
            return self.client.get('/api/inventory/expiry-alerts/' + query)

    def test_boundaries_timezone_scoped_filters_and_read_only_stock(self):
        for days in (31, 30, 8, 7, 1, 0, -1):
            self.lot(days)
        self.lot(-2, location=self.hidden)
        self.lot(None)
        before = list(StockPosition.objects.values('pk', 'physical', 'reserved', 'quarantined'))
        entries, audits = StockLedgerEntry.objects.count(), AuditEntry.objects.count()
        self.client.force_login(self.user)
        response = self.get()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['business_date'], '2026-11-23')
        self.assertEqual(body['count'], 7)
        self.assertEqual({item['remaining_days']: item['level'] for item in body['results']},
                         {31: 'NORMAL', 30: 'WARNING', 8: 'WARNING', 7: 'URGENT', 1: 'URGENT', 0: 'TODAY', -1: 'EXPIRED'})
        expired = body['results'][0]
        self.assertEqual(Decimal(expired['available']), Decimal('3'))
        self.assertEqual(Decimal(expired['quarantined']), Decimal('2'))
        self.assertEqual(Decimal(expired['sellable_available']), Decimal('0'))
        self.assertEqual(self.get('?level=URGENT&sku=EXP-SKU&location=EXP-A').json()['count'], 2)
        self.assertEqual(self.get('?location=EXP-B').status_code, 403)
        self.assertEqual(self.get('?level=INVALID').status_code, 400)
        self.assertEqual(self.get('?page=999').status_code, 400)
        self.assertEqual(before, list(StockPosition.objects.values('pk', 'physical', 'reserved', 'quarantined')))
        self.assertEqual(entries, StockLedgerEntry.objects.count())
        self.assertEqual(audits, AuditEntry.objects.count())

    def test_no_expiry_explicitly_excluded_and_midnight_refresh(self):
        self.lot(-1, product=self.no_expiry)
        QCPolicyVersion.objects.create(product=self.no_expiry, version=1, effective_from=date(2026, 1, 1),
                                       expiry_mode='NOT_APPLICABLE', min_remaining_days=None,
                                       na_allowed=['EXPIRY'], required_document_types=['DELIVERY_NOTE'], created_by=self.manager)
        self.lot(0)
        self.client.force_login(self.user)
        with patch('inventory.expiry_alerts.timezone.now', return_value=datetime(2026, 11, 22, 16, 59, tzinfo=dt_timezone.utc)):
            result = self.client.get('/api/inventory/expiry-alerts/').json()
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['results'][0]['level'], 'URGENT')
        self.assertEqual(self.get().json()['results'][0]['level'], 'TODAY')

    def test_configuration_priority_audit_and_permissions(self):
        self.client.force_login(self.other)
        self.assertEqual(self.get().status_code, 403)
        payload = {'sku': 'EXP-SKU', 'warning_days': 20, 'urgent_days': 3}
        self.client.force_login(self.user)
        self.assertEqual(self.client.post('/api/inventory/expiry-alerts/', payload, content_type='application/json').status_code, 403)
        self.client.force_login(self.manager)
        response = self.client.post('/api/inventory/expiry-alerts/', payload, content_type='application/json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(thresholds(self.product)[:2], (20, 3))
        self.assertTrue(AuditEntry.objects.filter(action='inventory.expiry_alert.configured').exists())
        self.assertEqual(self.client.post('/api/inventory/expiry-alerts/', {**payload, 'urgent_days': 20}, content_type='application/json').status_code, 400)
        self.assertEqual(self.client.post('/api/inventory/expiry-alerts/', {**payload, 'sku': '', 'group_code': 'UNKNOWN'}, content_type='application/json').status_code, 400)
        # Simulate the future canonical Sales group contract, without altering Product.
        from .models import ExpiryAlertPolicy
        ExpiryAlertPolicy.objects.create(group_code='DRINKS', warning_days=40, urgent_days=10, created_by=self.manager)
        with patch('inventory.expiry_alerts._group_code', return_value='DRINKS'):
            self.assertEqual(thresholds(self.product)[:2], (20, 3))
            self.assertEqual(thresholds(self.no_expiry)[:2], (40, 10))
        self.assertEqual(alert_level(20, 20, 3), 'WARNING')
        self.assertEqual(alert_level(3, 20, 3), 'URGENT')

    def test_anonymous_and_empty_stock(self):
        self.assertIn(self.client.get('/api/inventory/expiry-alerts/').status_code, (401, 403))
        self.client.force_login(self.user)
        self.assertEqual(self.get().json()['count'], 0)

    def test_refresh_reads_new_lot_and_new_expiry_from_database(self):
        self.client.force_login(self.user)
        self.assertEqual(self.get('?q=p').json()['count'], 0)
        new_lot = self.lot(30)
        first = self.get('?q=p').json()['results']
        self.assertEqual([(row['lot_id'], row['level']) for row in first], [(new_lot.pk, 'WARNING')])
        StockLot.objects.filter(pk=new_lot.pk).update(expires_on=date(2026, 11, 30))
        updated = self.get('?q=HÀNG+CÓ').json()['results']
        self.assertEqual([(row['lot_id'], row['remaining_days'], row['level']) for row in updated],
                         [(new_lot.pk, 7, 'URGENT')])
        self.assertEqual(self.get('?q=ot-30&level=URGENT').json()['count'], 1)
        self.assertEqual(self.get('?q=not-found').json()['count'], 0)
