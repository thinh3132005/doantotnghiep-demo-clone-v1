from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase, Client, override_settings, TransactionTestCase
from django.urls import include, path
from django.db import connections
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from access_audit.models import StaffActionGrant, StaffLocationGrant
from sales.models import Product

from . import test_transfers as tr
from .ledger import apply_stock_change
from .models import StockLedgerEntry, StockLocation, StockLot, StockPosition, StockTransfer, Store
from .permissions import VIEW_STOCK_ACTION
from .transfer_permissions import ACTIONS


# Test the opt-in routes even when the normal host has them disabled.
from .counter_integration_urls import discovery_patterns
urlpatterns = [path('api/inventory/counter/', include(discovery_patterns)), path('', include('config.urls'))]


@override_settings(ROOT_URLCONF=__name__)
class StoreReads(TestCase):
    grant = staticmethod(tr.TransferTests.grant)
    setUpTestData = classmethod(tr.TransferTests.setUpTestData.__func__)
    tearDown = tr.TransferTests.tearDown
    policy, checks, evidence = tr.TransferTests.policy, tr.TransferTests.checks, tr.TransferTests.evidence
    plan, call, draft, ship = tr.TransferTests.plan, tr.TransferTests.call, tr.TransferTests.draft, tr.TransferTests.ship
    products = '/api/inventory/counter/products/'
    inbound = '/api/inventory/counter/inbound-transfers/'
    write = '/api/inventory/transfers/'

    def setUp(self):
        tr.TransferTests.setUp(self)
        self.pair = dict(store_code='TR-STORE', stock_location_code=self.other.code)
        self.client.force_login(self.destination_user)
        self.scope = self.destination_user.staff_profile_grants.get()
        StaffActionGrant.objects.create(profile_grant=self.scope, action_code=VIEW_STOCK_ACTION)

    def read(self, url, **params):
        response = self.client.get(url, {**self.pair, **params})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response['Cache-Control'], 'no-store')
        return response.json()['results']

    def test_search_without_stock_and_canonical_unit(self):
        Product.objects.bulk_create([Product(sku=f'T-{i:02}', name='Đồ khô', base_unit=self.product.base_unit)
                                     for i in range(23)])
        first = self.read(self.products, q='ĐỒ', page=1)
        second = self.read(self.products, q='đồ', page=2)
        self.assertEqual([len(first), len(second)], [20, 3])
        self.assertEqual(len({r['sku'] for r in first + second}), 23)
        self.assertEqual(self.read(self.products, q='.*'), [])
        self.assertEqual(self.read(self.products, sku='T-.*'), [])
        self.assertEqual(len(self.read(self.products, q='Cái')), 20)
        self.assertEqual(self.read(self.products, q='absent'), [])
        row, = self.read(self.products, q='àng', sku='qc-sku')
        self.assertEqual(row['sku'], self.product.sku)
        self.assertEqual(row['base_unit']['code'], self.product.base_unit.code)
        self.assertEqual(Decimal(row['quantity_step']), self.product.quantity_step)
        self.assertIsNone(self.read(self.products, sku='T-00')[0]['quantity_step'])
        self.assertFalse(StockPosition.objects.filter(location=self.other).exists())

    def test_scope_missing_actions_and_invalid_input(self):
        transfer = self.ship()
        other = StockLocation.objects.create(code='OTHER', name='Điểm khác')
        Store.objects.create(code='SHOP2', stock_location=other)
        for url in (self.products, self.inbound):
            self.assertEqual(Client().get(url, self.pair).status_code, 403)
            self.assertEqual(self.client.post(url, self.pair).status_code, 405)
            self.assertEqual(self.client.get(url).status_code, 400)
            for values in [dict(page='0'), dict(page='1e9'), dict(page=999), dict(page=['1','2']), dict(actor=1)]:
                self.assertEqual(self.client.get(url, {**self.pair, **values}).status_code, 400)
            for store in ['SHOP2', 'TR-STORE']:
                self.assertEqual(self.client.get(url, dict(store_code=store, stock_location_code='OTHER')).status_code, 403)
        for value in ('', '-2', '1e3', '9'*20):
            self.assertEqual(self.client.get(self.inbound, dict(self.pair, id=value)).status_code, 400)
        StaffLocationGrant.objects.create(user=self.destination_user, location=other)
        self.assertEqual(self.client.get(self.inbound, dict(store_code='SHOP2', stock_location_code='OTHER',
                                                            id=transfer.pk)).status_code, 404)
        StaffActionGrant.objects.filter(profile_grant=self.scope, action_code=VIEW_STOCK_ACTION).delete()
        self.assertEqual(self.client.get(self.products, self.pair).status_code, 403)
        self.assertEqual(len(self.read(self.inbound)), 1)
        StockLocation.objects.filter(pk=self.other.pk).update(is_active=False)
        self.assertEqual(self.client.get(self.inbound, self.pair).status_code, 403)
        StockLocation.objects.filter(pk=self.other.pk).update(is_active=True)
        StaffActionGrant.objects.filter(profile_grant=self.scope, action_code=ACTIONS['view'][0]).delete()
        self.assertEqual(self.client.get(self.inbound, self.pair).status_code, 403)

    def test_unsupported_source_never_silently_uses_central(self):
        with self.assertRaisesMessage(ValidationError, 'trung tâm'):
            self.call('create', dict(source='NOT-CENTRAL', destination=self.other.code, code='NO',
                                     reason='Test', lines=[dict(sku=self.product.sku, quantity='1')]))
        self.assertFalse(StockTransfer.objects.exists())

    def test_view_only_and_closed_shortage_stays_queryable(self):
        transfer = self.ship()
        doc, = self.read(self.inbound)
        key = doc['lines'][0]['allocations'][0]['allocation_id']
        body = dict(action='receive', event_id='rc2', data=dict(transfer_id=transfer.pk, code='RC2',
                    reason='Đếm', lines=[dict(allocation_id=key, good='1', damaged='0')]))
        StaffActionGrant.objects.filter(profile_grant=self.scope, action_code=ACTIONS['receive'][0]).delete()
        self.assertEqual(self.client.post(self.write, body, content_type='application/json').status_code, 403)
        self.assertEqual(self.read(self.inbound), [doc])
        StaffActionGrant.objects.create(profile_grant=self.scope, action_code=ACTIONS['receive'][0])
        self.assertEqual(self.client.post(self.write, body, content_type='application/json').status_code, 201)
        issue = self.call('issue', dict(transfer_id=transfer.pk, allocation_id=key, quantity='2',
                                        kind='SHORTAGE', holding_location='Test', reason='Thiếu'))
        self.assertEqual(Decimal(self.read(self.inbound)[0]['lines'][0]['remaining']), 2)
        self.call('resolve', dict(transfer_id=transfer.pk, issue_id=issue['id'], reason='Đã xác nhận thiếu'))
        self.assertEqual(self.read(self.inbound), [])
        final, = self.read(self.inbound, id=transfer.pk)
        self.assertEqual(final['status'], 'CLOSED')
        self.assertTrue(final['discrepancies'][0]['resolved'])
        line, = final['lines']
        self.assertEqual([Decimal(line[k]) for k in ('received', 'closed_shortage', 'remaining')], [1, 2, 0])

    def test_partial_retry_and_analytics(self):
        lot = StockLot.objects.get(pk=self.lot_a)
        apply_stock_change(location=self.central, lot=lot, physical_delta=Decimal(10),
                           actor=self.inspector, reason='Fixture', reference='TEST-OPEN')
        transfer = self.draft('12')
        self.call('approve', dict(transfer_id=transfer.pk, reason='Duyệt'))
        self.assertEqual(self.read(self.inbound), [])
        self.assertEqual(self.client.get(self.inbound, dict(self.pair, id=transfer.pk)).status_code, 404)
        self.call('dispatch', dict(transfer_id=transfer.pk, reason='Gửi'))
        doc, = self.read(self.inbound)
        self.assertEqual((doc['source'], doc['destination'], doc['status']),
                         (self.central.code, self.other.code, 'IN_TRANSIT'))
        self.assertFalse({'reason', 'created_by', 'protection_snapshot'} & doc.keys())
        line, = doc['lines']
        product, = self.read(self.products, sku=line['sku'])
        self.assertEqual((line['name'], line['unit']), (product['name'], product['base_unit']['code']))
        allocation, = line['allocations']
        self.assertEqual((allocation['lot_code'], allocation['expires_on']),
                         (lot.supplier_lot_code, lot.expires_on.isoformat()))
        self.assertFalse(StockPosition.objects.filter(location=self.other).exists())
        n = StockLedgerEntry.objects.count()
        row = dict(allocation_id=allocation['allocation_id'], good='8', damaged='1')
        body = dict(action='receive', event_id='one', data=dict(transfer_id=transfer.pk, code='RC1',
                                                              reason='Kiểm đếm', lines=[row]))
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.destination_user)
        self.assertEqual(csrf.post(self.write, body, content_type='application/json').status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(self.write, body, content_type='application/json').status_code, 403)
        self.client.force_login(self.destination_user)
        for bad in [dict(good='12'), dict(good='-1'), dict(allocation_id=0)]:
            invalid = dict(body, data=dict(body['data'], lines=[dict(row, **bad)]))
            self.assertEqual(self.client.post(self.write, invalid, content_type='application/json').status_code, 400)
        self.assertEqual(StockLedgerEntry.objects.count(), n)
        responses = [self.client.post(self.write, body, content_type='application/json') for _ in range(2)]
        self.assertEqual([r.status_code for r in responses], [201, 201])
        self.assertEqual(responses[0].json(), responses[1].json())
        row['good'] = '1'
        self.assertEqual(self.client.post(self.write, body, content_type='application/json').status_code, 400)
        doc, = self.read(self.inbound, id=transfer.pk)
        self.assertEqual(doc['status'], 'PARTIAL')
        self.assertEqual(doc['discrepancies'][0]['kind'], 'DAMAGE')
        line, = doc['lines']
        for key, qty in dict(expected=12, dispatched=12, received=9, good=8, quarantined=1, remaining=3).items():
            self.assertEqual(Decimal(line[key]), qty)
        self.assertEqual(StockLedgerEntry.objects.count(), n + 1)
        self.assertEqual(transfer.receipts.count(), 1)
        params = dict(location=self.other.code, sku=self.product.sku)
        stock = self.client.get('/api/inventory/analytics/stock/', params).json()
        self.assertEqual([Decimal(stock[k]) for k in ('physical', 'available', 'quarantined', 'transfer_incoming')],
                         [9, 8, 1, 3])
        movement = self.client.get('/api/inventory/analytics/ledger/', params).json()['results']
        self.assertEqual(len(movement), 1)
        self.assertFalse({'actor', 'reason'} & movement[0].keys())
        self.client.force_login(self.manager)
        summary = self.client.get('/api/inventory/analytics/transfers/').json()['results'][0]
        self.assertEqual(Decimal(summary['lines'][0]['quantity']), 12)

    def test_policy_lookup_requires_configuration_at_central(self):
        path = '/api/inventory/product-catalog/products/'
        query = {'context': 'qc-policy', 'q': self.product.sku}
        self.assertEqual(self.client.get(path, query).status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(path, query).json()['exact']['id'], self.product.pk)

    def test_verified_receipt_and_late_delivery(self):
        transfer = self.ship()
        doc, = self.read(self.inbound)
        line, = doc['lines']
        lot, = line['allocations']
        row = {k: lot[k] for k in ('allocation_id', 'lot_id', 'lot_code', 'expires_on')}
        row.update(sku=line['sku'], unit=line['unit'], good='2', damaged='0')
        data = dict(self.pair, transfer_id=transfer.pk, code='PART-A', reason='test', lines=[row])

        def send(payload, event='receipt-a'):
            return self.client.post(self.write, dict(action='receive', event_id=event, data=payload),
                                    content_type='application/json')

        for bad in [{'store_code': 'OTHER'}, {'stock_location_code': self.central.code}]:
            self.assertEqual(send(dict(data, **bad)).status_code, 403)
        for bad in [dict(sku='OTHER'), dict(unit='kg'), dict(lot_id=-1), dict(lot_code='?'),
                    dict(expires_on=None), dict(good='2.5'), dict(good='4'), dict(allocation_id=True)]:
            self.assertEqual(send(dict(data, lines=[dict(row, **bad)])).status_code, 400)
        self.assertFalse(transfer.receipts.exists())
        self.assertFalse(StockPosition.objects.filter(location=self.other).exists())
        response = send(data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), send(data).json())
        detail, = self.read(self.inbound, id=transfer.pk)
        self.assertEqual(detail['receipts'][0]['id'], response.json()['id'])
        self.assertEqual(detail['receipts'][0]['code'], 'PART-A')
        self.assertEqual(detail['lines'][0]['remaining'], '1.000000')
        self.assertEqual(detail['lines'][0]['received'], '2.000000')
        self.assertEqual(StockPosition.objects.get(location=self.other).available, 2)
        second = dict(data, code='PART-B', lines=[dict(row, good='1')])
        self.assertEqual(send(second).status_code, 400)
        self.assertEqual(send(second, 'receipt-b').status_code, 201)
        self.assertEqual(self.read(self.inbound), [])
        final, = self.read(self.inbound, id=transfer.pk)
        self.assertEqual(final['status'], 'COMPLETED')
        self.assertEqual(len(final['receipts']), 2)
        self.assertEqual(final['lines'][0]['remaining'], '0.000000')
        self.assertEqual(StockPosition.objects.get(location=self.other).physical, 3)

    def test_expired_in_transit_projects_quarantine(self):
        from unittest.mock import patch
        from datetime import date, timedelta
        transfer = self.ship()
        doc, = self.read(self.inbound)
        lot, = doc['lines'][0]['allocations']
        with patch('inventory.transfers.business_date', return_value=date.fromisoformat(lot['expires_on']) + timedelta(days=1)):
            tr.TransferTests.receive(self, transfer, good='3')
        final, = self.read(self.inbound, id=transfer.pk)
        self.assertEqual(final['lines'][0]['quarantined'], '3.000000')
        self.assertEqual(final['receipts'][0]['lines'][0]['good'], '0.000000')
        self.assertEqual(StockPosition.objects.get(location=self.other).available, 0)


class ConcurrentAcknowledgement(TransactionTestCase):
    grant = staticmethod(tr.TransferTests.grant)
    policy, checks, evidence, tearDown = tr.TransferTests.policy, tr.TransferTests.checks, tr.TransferTests.evidence, tr.TransferTests.tearDown
    plan, call, draft, ship = tr.TransferTests.plan, tr.TransferTests.call, tr.TransferTests.draft, tr.TransferTests.ship
    setUp = tr.TransferConcurrencyTests.setUp

    def test_concurrent_http_retry_once(self):
        if connections['default'].vendor != 'postgresql':
            self.skipTest('PostgreSQL row locks required')
        transfer = self.ship()
        allocation = transfer.lines.get().allocations.get()
        row = dict(allocation_id=allocation.pk, good='2', damaged='0', sku=self.product.sku,
                   unit=self.product.base_unit.code, lot_id=allocation.lot_id,
                   lot_code=allocation.lot.supplier_lot_code, expires_on=allocation.lot.expires_on.isoformat())
        data = dict(transfer_id=transfer.pk, store_code='TR-STORE', stock_location_code=self.other.code,
                    code='RC-RACE', reason='test', lines=[row])
        body = dict(action='receive', event_id='race-one', data=data)
        barrier = Barrier(2)
        before = StockLedgerEntry.objects.count()

        def attempt(_):
            try:
                client = Client()
                client.force_login(self.destination_user)
                barrier.wait(timeout=10)
                response = client.post(StoreReads.write, body, content_type='application/json')
                return response.status_code, response.json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(attempt, range(2))
        self.assertEqual(first[0], 201)
        self.assertEqual(first, second)
        self.assertEqual(transfer.receipts.count(), 1)
        self.assertEqual(StockLedgerEntry.objects.count(), before + 1)
        self.assertEqual(StockPosition.objects.get(location=self.other).physical, 2)
