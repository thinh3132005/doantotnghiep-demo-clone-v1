from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier, Event
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import include, path

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from config.urls import urlpatterns as host_patterns
from sales.models import Product, UnitOfMeasure

from .business_time import business_date
from .counter_returns import OPEN_ACTION
from .counter_sales import ISSUE_ACTION, issue_counter_sale, lock_stock_lots
from .delivery_return_permissions import RECEIVE_ACTION, RECONCILE_ACTION
from .delivery_return_receiving import REQUIRED_CHECKS
from .ledger import apply_stock_change
from .models import InventoryCommandResult, StockLedgerEntry, StockLocation, StockLot, StockPosition, Store
from .permissions import VIEW_STOCK_ACTION
from .reservations import CartLine


urlpatterns = [
    path('api/inventory/counter/', include('inventory.counter_integration_urls')),
    *host_patterns,
]


def fixture():
    unit = UnitOfMeasure.objects.create(code='EA', name='Cái')
    product = Product.objects.create(sku='COUNTER', name='Hàng tại quầy', base_unit=unit, quantity_step=Decimal(1))
    point = StockLocation.objects.create(code='C-P1', name='Điểm bán')
    Store.objects.create(code='SHOP', stock_location=point)
    actor = get_user_model().objects.create_user(username='counter-agent')
    scope = StaffProfileGrant.objects.create(user=actor, profile=StaffProfile.POINT_OPERATIONS)
    StaffLocationGrant.objects.create(user=actor, location=point)
    for code in (ISSUE_ACTION, OPEN_ACTION, RECEIVE_ACTION, VIEW_STOCK_ACTION):
        StaffActionGrant.objects.create(profile_grant=scope, action_code=code)
    lots = []
    for days in (60, 3, -1):
        lot = StockLot.objects.create(product=product, receipt_line_ref=f'line-{days}',
                                      expires_on=business_date() + timedelta(days=days))
        apply_stock_change(location=point, lot=lot, physical_delta=Decimal(2), system_actor='test',
                           reason='Fixture', reference='fixture-stock')
        lots.append(lot)
    return actor, point, lots


@override_settings(ROOT_URLCONF=__name__)
class CounterContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor, cls.point, cls.lots = fixture()

    def setUp(self):
        self.client.force_login(self.actor)
        self.root = '/api/inventory/counter/'
        self.cart = {'store_code': 'SHOP', 'stock_location_code': self.point.code,
                     'lines': [{'line_ref': 'L1', 'sku': 'COUNTER', 'quantity': '3'}]}

    def post(self, endpoint, data):
        return self.client.post(self.root + endpoint, data, content_type='application/json')

    def test_checkout_fefo_idempotency_scope_and_insufficiency(self):
        availability = self.post('availability/', self.cart)
        self.assertTrue(availability.json()['can_fulfill'])
        self.assertEqual(Decimal(availability.json()['lines'][0]['available_quantity_base']), 4)
        request = self.cart | {'event_id': 'E1', 'sale_ref': 'S1'}
        wrong = self.post('issues/', request | {'stock_location_code': 'OTHER'})
        self.assertEqual(wrong.status_code, 400)
        issue = self.post('issues/', request)
        self.assertEqual(issue.status_code, 200, issue.content)
        self.assertEqual(issue.json()['lines'][0]['allocations'], [
            {'lot_id': self.lots[1].pk, 'quantity': '2.000000'}, {'lot_id': self.lots[0].pk, 'quantity': '1.000000'},
        ])
        self.assertEqual(self.post('issues/', request).json(), issue.json())
        self.assertEqual(self.client.get(self.root + 'issues/', {
            'sale_ref': 'S1', 'store_code': 'SHOP', 'stock_location_code': self.point.code,
        }).json(), issue.json())
        self.assertEqual(self.post('issues/', request | {'event_id': 'E2'}).json(), issue.json())
        self.assertEqual(self.post('issues/', request | {'sale_ref': 'S2'}).status_code, 409)
        self.assertEqual(self.post('issues/', request | {'sale_ref': 'S2', 'event_id': 'E3'}).json()['code'],
                         'insufficient_stock')
        entries = StockLedgerEntry.objects.filter(reference='S1')
        self.assertEqual(entries.count(), 2)
        self.assertEqual(set(entries.values_list('location_id', flat=True)), {self.point.pk})
        self.assertFalse(InventoryCommandResult.objects.filter(event_id='E3').exists())
        self.client.force_login(get_user_model().objects.create_user(username='outside'))
        self.assertEqual(self.post('issues/', request).status_code, 403)
        self.assertEqual(self.post('issues/', request | {'store_code': 'UNKNOWN'}).json(),
                         self.post('issues/', request | {'stock_location_code': 'UNKNOWN'}).json())

    def test_cart_counts_repeated_sku_and_rejects_partial_checkout(self):
        lines = [{'line_ref': ref, 'sku': 'COUNTER', 'quantity': '3'} for ref in ('L1', 'L2')]
        cart = self.cart | {'lines': lines}
        self.assertFalse(self.post('availability/', cart).json()['can_fulfill'])
        failed = self.post('issues/', cart | {'event_id': 'MANY', 'sale_ref': 'MANY'})
        self.assertEqual(failed.status_code, 409, failed.content)
        self.assertFalse(StockLedgerEntry.objects.filter(physical_delta__lt=0).exists())
        self.assertFalse(InventoryCommandResult.objects.exists())

    def test_checkout_http_requires_session_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        endpoint = self.root + 'issues/'
        request = self.cart | {'event_id': 'E1', 'sale_ref': 'S1'}
        self.assertEqual(client.post(endpoint, request, content_type='application/json').status_code, 403)
        client.force_login(self.actor)
        self.assertEqual(client.post(endpoint, request, content_type='application/json').status_code, 403)
        token = client.get('/api/admin/session/').json()['csrf_token']
        self.assertEqual(client.post(endpoint, request, content_type='application/json',
                                     HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_rollback_of_ledger_failure_and_outer_sale_transaction(self):
        args = {'actor': self.actor, 'store_code': 'SHOP', 'stock_location_code': self.point.code,
                'lines': [CartLine('L1', 'COUNTER', Decimal(3))], 'event_id': 'E1', 'sale_ref': 'S1'}
        real = apply_stock_change
        calls = []

        def fail_second(**kwargs):
            calls.append(kwargs)
            if len(calls) == 2:
                raise RuntimeError('warehouse failure')
            return real(**kwargs)

        with patch('inventory.counter_sales.apply_stock_change', side_effect=fail_second):
            with self.assertRaises(RuntimeError):
                issue_counter_sale(**args)
        with self.assertRaises(RuntimeError), transaction.atomic():
            issue_counter_sale(**args)
            raise RuntimeError('sales commit failed')
        self.assertFalse(InventoryCommandResult.objects.exists())
        self.assertEqual(list(StockPosition.objects.order_by('pk').values_list('physical', flat=True)), [2, 2, 2])
        self.assertFalse(StockLedgerEntry.objects.filter(physical_delta__lt=0).exists())

    def test_return_checks_scope_lot_cumulative_quantity_and_quality(self):
        self.post('issues/', self.cart | {'event_id': 'E1', 'sale_ref': 'S1'})
        request = {'event_id': 'E2', 'return_ref': 'R1', 'sale_ref': 'S1',
                   'stock_location_code': self.point.code, 'lines': self.cart['lines']}
        opened = self.post('returns/', request)
        self.assertEqual(opened.status_code, 200, opened.content)
        other = StockLocation.objects.create(code='C-OTHER', name='Điểm khác')
        StaffLocationGrant.objects.create(user=self.actor, location=other)
        crossing = request | {'event_id': 'CROSS', 'return_ref': 'CROSS', 'stock_location_code': other.code}
        self.assertEqual(self.post('returns/', crossing).json(),
                         self.post('returns/', crossing | {'sale_ref': 'UNKNOWN'}).json())
        self.assertEqual(self.post('returns/', request | {'event_id': 'E3', 'return_ref': 'R2'}).status_code, 400)
        checks = dict.fromkeys(REQUIRED_CHECKS, 'PASS')
        early, later = self.lots[1].pk, self.lots[0].pk
        portions = [{'line_ref': 'L1', 'quantity': '1', 'lot_id': early, 'checks': checks},
                    {'line_ref': 'L1', 'quantity': '1', 'lot_id': later, 'checks': checks | {'packaging': 'FAIL'}}]
        data = {'return_ref': 'R1', 'stock_location_code': self.point.code, 'reason': 'Đã kiểm tra', 'portions': portions}
        wrong_lot = [portions[0] | {'lot_id': self.lots[2].pk}]
        self.assertEqual(self.post('return-receipts/', data | {'event_id': 'WRONG', 'portions': wrong_lot}).status_code, 400)
        url = '/api/inventory/delivery-returns/'
        self.assertEqual(self.client.get(url, {'q': 'S1'}).json()['count'], 1)
        body = {'action': 'receive_counter', 'event_id': 'REC', 'data': data}
        received = self.client.post(url, body, content_type='application/json')
        self.assertEqual(received.status_code, 201, received.content)
        self.assertEqual(self.client.post(url, body, content_type='application/json').json(), received.json())
        self.assertEqual(self.post('return-receipts/', data | {'event_id': 'REC-2'}).status_code, 400)
        detail = self.client.get(url, {'ref': 'R1'}).json()
        self.assertEqual(Decimal(detail['lines'][0]['pending']), 1)
        self.assertEqual(len(detail['receipts']), 1)
        self.assertEqual(detail['receipts'][0]['event_id'], 'REC')
        self.assertEqual(StockPosition.objects.get(lot_id=early).available, 1)
        self.assertEqual(StockPosition.objects.get(lot_id=later).quarantined, 1)
        self.assertEqual(StockLedgerEntry.objects.filter(reference__startswith='COUNTER-RETURN:').count(), 2)

    def prepare_return(self, expected='3'):
        self.assertEqual(self.post('issues/', self.cart | {'event_id': 'SALE', 'sale_ref': 'S1'}).status_code, 200)
        lines = [self.cart['lines'][0] | {'quantity': expected}]
        self.assertEqual(self.post('returns/', {'event_id': 'OPEN', 'return_ref': 'R1', 'sale_ref': 'S1',
                                               'stock_location_code': self.point.code, 'lines': lines}).status_code, 200)
        self.manager = get_user_model().objects.create_user(username='return-manager')
        grant = StaffProfileGrant.objects.create(user=self.manager, profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=grant, action_code=RECONCILE_ACTION)
        StaffLocationGrant.objects.create(user=self.manager, location=self.point)
        self.manager_client = Client()
        self.manager_client.force_login(self.manager)
        self.return_url = '/api/inventory/delivery-returns/'

    def warehouse_action(self, action, event_id, data, client=None):
        payload = {'return_ref': 'R1', 'stock_location_code': self.point.code, **data}
        return (client or self.client).post(self.return_url, {'action': action, 'event_id': event_id, 'data': payload},
                                            content_type='application/json')

    def stock_state(self):
        return (list(StockPosition.objects.order_by('pk').values_list('physical', 'reserved', 'quarantined')),
                StockLedgerEntry.objects.count())

    def test_return_discrepancies_stay_outside_stock(self):
        self.prepare_return()
        stock = self.stock_state()
        for kind, sku, lot in (('EXCESS', 'COUNTER', 'L-QC'), ('WRONG_SKU', 'OTHER-SKU', 'OTHER-LOT'),
                               ('UNKNOWN_LOT', 'COUNTER', '')):
            data = {'kind': kind, 'observed_sku': sku, 'observed_lot': lot, 'unit': 'EA', 'quantity': '4',
                    'holding_location': 'Kệ đối soát', 'reason': 'Hàng giữ chờ xác minh'}
            recorded = self.warehouse_action('record_discrepancy', kind, data)
            self.assertEqual(recorded.status_code, 201, recorded.content)
            self.assertEqual(self.warehouse_action('record_discrepancy', kind, data).json(), recorded.json())
            self.assertEqual(self.warehouse_action('record_discrepancy', kind, data | {'quantity': '5'}).status_code, 409)
            self.assertEqual(recorded.json()['actor_id'], self.actor.pk)
            self.assertEqual(recorded.json()['sale_ref'], 'S1')
            self.assertEqual(recorded.json()['status'], 'PENDING_REVIEW')
        self.assertEqual(self.stock_state(), stock)
        review = {'discrepancy_ref': 'WRONG_SKU', 'decision': 'KEEP_OUTSIDE', 'reason': 'Đối chiếu hàng ngoài hồ sơ'}
        self.assertEqual(self.warehouse_action('verify_discrepancy', 'DENIED', review).status_code, 403)
        profile = StaffProfileGrant.objects.create(user=self.actor, profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=profile, action_code=RECONCILE_ACTION)
        self.assertEqual(self.warehouse_action('verify_discrepancy', 'SELF', review).status_code, 403)
        decided = self.warehouse_action('verify_discrepancy', 'KEEP', review, self.manager_client)
        self.assertEqual(decided.status_code, 201, decided.content)
        self.assertEqual(decided.json()['status'], 'RESOLVED_OUTSIDE')
        self.assertEqual(self.warehouse_action('verify_discrepancy', 'KEEP-2', review, self.manager_client).status_code, 400)
        self.assertEqual(self.stock_state(), stock)
        detail = self.client.get(self.return_url, {'ref': 'R1'}).json()
        self.assertEqual(len(detail['discrepancies']), 3)
        audit = AuditEntry.objects.get(action='inventory.counter_return.verify')
        self.assertEqual((audit.actor_id, audit.location_id, audit.reason),
                         (self.manager.pk, self.point.pk, review['reason']))
        self.assertEqual(audit.before_state, {'status': 'PENDING_REVIEW'})

    def test_verified_discrepancy_consumes_allowance_once_after_qc(self):
        self.prepare_return(expected='2')
        stock = self.stock_state()
        lot = self.lots[1].pk
        observation = {'kind': 'EXCESS', 'observed_sku': 'COUNTER', 'unit': 'EA', 'quantity': '3',
                       'holding_location': 'Kệ chờ', 'reason': 'Kiểm đếm tại quầy'}
        self.assertEqual(self.warehouse_action('record_discrepancy', 'OBS', observation).status_code, 201)
        review = {'discrepancy_ref': 'OBS', 'decision': 'VERIFY', 'line_ref': 'L1', 'lot_id': lot,
                  'quantity': '2', 'reason': 'Đối chiếu đúng hai đơn vị, phần dư giữ ngoài sổ'}
        rejected = self.warehouse_action('verify_discrepancy', 'REVIEW', review | {'quantity': '3'}, self.manager_client)
        self.assertEqual(rejected.status_code, 400)
        verified = self.warehouse_action('verify_discrepancy', 'REVIEW', review, self.manager_client)
        self.assertEqual(verified.status_code, 201, verified.content)
        self.assertEqual(verified.json()['outside_quantity'], '1.000000')
        self.assertEqual(verified.json()['status'], 'READY_FOR_QC')
        self.assertEqual(self.warehouse_action('verify_discrepancy', 'REVIEW', review, self.manager_client).json(),
                         verified.json())
        self.assertEqual(self.stock_state(), stock)
        checks = dict.fromkeys(REQUIRED_CHECKS, 'PASS')
        portion = {'line_ref': 'L1', 'lot_id': lot, 'quantity': '2', 'checks': checks}
        data = {'portions': [portion], 'reason': 'Đã kiểm tra'}
        self.assertEqual(self.warehouse_action('receive_counter', 'ORDINARY', data).status_code, 400)
        other_case = self.post('returns/', {
            'event_id': 'OTHER-OPEN', 'return_ref': 'R2', 'sale_ref': 'S1', 'stock_location_code': self.point.code,
            'lines': [self.cart['lines'][0] | {'quantity': '1'}],
        })
        self.assertEqual(other_case.status_code, 200, other_case.content)
        other_receipt = {'return_ref': 'R2', 'portions': [portion | {'quantity': '1'}], 'reason': 'Đối chiếu lô'}
        self.assertEqual(self.warehouse_action('receive_counter', 'OTHER-RECEIPT', other_receipt).status_code, 400)
        closure = {'line_ref': 'L1', 'quantity': '2', 'reason': 'Khách không trả thêm'}
        self.assertEqual(self.warehouse_action('close_shortage', 'CLOSE', closure, self.manager_client).status_code, 400)
        bad_qc = portion | {'discrepancy_ref': 'OBS', 'checks': checks | {'lot': 'FAIL'}}
        self.assertEqual(self.warehouse_action('receive_counter', 'QC', data | {'portions': [bad_qc]}).status_code, 400)
        tested = portion | {'discrepancy_ref': 'OBS', 'checks': checks | {'packaging': 'FAIL'}}
        data['portions'] = [tested]
        received = self.warehouse_action('receive_counter', 'QC', data)
        self.assertEqual(received.status_code, 201, received.content)
        self.assertTrue(received.json()['portions'][0]['quarantined'])
        self.assertEqual(self.warehouse_action('receive_counter', 'QC', data).json(), received.json())
        self.assertEqual(self.warehouse_action('receive_counter', 'QC-2', data).status_code, 400)
        detail = self.client.get(self.return_url, {'ref': 'R1'}).json()
        self.assertEqual(detail['discrepancies'][0]['status'], 'RECEIVED')
        self.assertEqual(detail['receipts'][0]['lines'][0]['discrepancy_ref'], 'OBS')
        self.assertEqual(StockPosition.objects.get(lot_id=lot).quarantined, 2)
        self.assertEqual(StockLedgerEntry.objects.count(), stock[1] + 1)

    def test_close_shortage_is_scoped_audited_and_preserves_return_ceiling(self):
        self.prepare_return()
        checks = dict.fromkeys(REQUIRED_CHECKS, 'PASS')
        portion = {'line_ref': 'L1', 'lot_id': self.lots[1].pk, 'quantity': '1', 'checks': checks}
        receipt = {'portions': [portion], 'reason': 'Đã kiểm tra'}
        self.assertEqual(self.warehouse_action('receive_counter', 'PART', receipt).status_code, 201)
        stock = self.stock_state()
        closure = {'line_ref': 'L1', 'quantity': '2', 'reason': 'Khách xác nhận không trả thêm'}
        self.assertEqual(self.warehouse_action('close_shortage', 'NO', closure).status_code, 403)
        other = StockLocation.objects.create(code='OTHER-POINT', name='Điểm khác')
        self.assertEqual(self.warehouse_action('close_shortage', 'OTHER', closure | {'stock_location_code': other.code},
                                               self.manager_client).status_code, 403)
        self.assertEqual(self.warehouse_action('close_shortage', 'NO-REASON', closure | {'reason': ' '},
                                               self.manager_client).status_code, 400)
        self.assertEqual(self.warehouse_action('close_shortage', 'STALE', closure | {'quantity': '3'},
                                               self.manager_client).status_code, 400)
        closed = self.warehouse_action('close_shortage', 'CLOSE', closure, self.manager_client)
        self.assertEqual(closed.status_code, 201, closed.content)
        self.assertEqual(self.warehouse_action('close_shortage', 'CLOSE', closure, self.manager_client).json(),
                         closed.json())
        self.assertEqual(self.warehouse_action('close_shortage', 'CLOSE-2', closure, self.manager_client).status_code, 400)
        self.assertEqual(self.warehouse_action('receive_counter', 'AFTER', receipt).status_code, 400)
        request = {'event_id': 'REOPEN', 'return_ref': 'R2', 'sale_ref': 'S1', 'stock_location_code': self.point.code,
                   'lines': [self.cart['lines'][0] | {'quantity': '1'}]}
        self.assertEqual(self.post('returns/', request).status_code, 400)
        snapshot = self.client.get(self.root + 'returns/', {'return_ref': 'R1', 'stock_location_code': self.point.code})
        self.assertEqual(snapshot.status_code, 200, snapshot.content)
        line = snapshot.json()['lines'][0]
        self.assertEqual((Decimal(line['received']), Decimal(line['closed_shortage']), Decimal(line['pending'])), (1, 2, 0))
        self.assertEqual(line['closure_event_id'], 'CLOSE')
        self.assertEqual(self.manager_client.get(self.root + 'returns/', {'return_ref': 'R1',
                                                                         'stock_location_code': self.point.code}).status_code, 403)
        self.assertEqual(self.stock_state(), stock)
        audit = AuditEntry.objects.get(action='inventory.counter_return.close_shortage')
        self.assertEqual((audit.actor_id, audit.after_state['recorded_at'], audit.reason),
                         (self.manager.pk, closed.json()['recorded_at'], closure['reason']))


class CounterConcurrencyTests(TransactionTestCase):
    def test_sale_uses_expiry_updated_by_concurrent_qc(self):
        actor, point, lots = fixture()
        reached_lot_lock = Event()

        def observe_lock(lot_ids):
            reached_lot_lock.set()
            return lock_stock_lots(lot_ids)

        def run():
            close_old_connections()
            try:
                return issue_counter_sale(actor=actor, event_id='FRESH', sale_ref='FRESH',
                                          store_code='SHOP', stock_location_code=point.code,
                                          lines=[CartLine('L1', 'COUNTER', Decimal(1))])
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as executor:
            with patch('inventory.counter_sales.lock_stock_lots', side_effect=observe_lock):
                with transaction.atomic():
                    StockLot.objects.filter(pk=lots[1].pk).update(expires_on=business_date() - timedelta(days=1))
                    future = executor.submit(run)
                    self.assertTrue(reached_lot_lock.wait(5))
                result = future.result(timeout=10)
        self.assertEqual(result['lines'][0]['allocations'][0]['lot_id'], lots[0].pk)

    def test_competing_sales_cannot_overdraw(self):
        actor, point, _ = fixture()
        barrier = Barrier(2, timeout=8)

        def run(index):
            close_old_connections()
            try:
                barrier.wait()
                issue_counter_sale(actor=actor, event_id=f'E{index}', sale_ref=f'S{index}',
                                   store_code='SHOP', stock_location_code=point.code,
                                   lines=[CartLine('L1', 'COUNTER', Decimal(3))])
            except ValidationError as error:
                return error.code
            finally:
                connections.close_all()
            return 'ISSUED'

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertCountEqual(executor.map(run, [1, 2]), ['ISSUED', 'insufficient_stock'])
        self.assertEqual(StockLedgerEntry.objects.filter(physical_delta__lt=0).count(), 2)
        self.assertEqual(sum(StockPosition.objects.values_list('physical', flat=True)), 3)
