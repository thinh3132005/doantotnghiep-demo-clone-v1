"""Partner contract through Django HTTPS request simulation. No external host or production credentials."""
import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory

from django.core.management import call_command, CommandError
from django.db.models import Sum
from django.test import Client, TestCase, override_settings

from access_audit.models import StaffActionGrant
from sales.models import Product

from . import test_transfers as tr
from .business_time import business_date
from .delivery_return_receiving import REQUIRED_CHECKS
from .models import DemandForecastRun, StockLedgerEntry, StockPosition, Store, TransferReceipt
from .permissions import VIEW_STOCK_ACTION
from .replenishment_preview import configure_store_replenishment
from .test_counter_integration import fixture

COUNTER = '/api/inventory/counter/'
TRANSFER = '/api/inventory/transfers/'
ROOT = 'inventory.test_counter_discovery'  # explicitly mounts test-only discovery patterns


class PartnerSession:
    def login_as(self, user):
        password = token_urlsafe(32)
        user.set_password(password)
        user.save(update_fields=['password'])
        self.web = Client(enforce_csrf_checks=True)
        token = self.get('/api/admin/session/').json()['csrf_token']
        self.token = token
        response = self.post('/api/admin/login/', {'username': user.username, 'password': password})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['authenticated'])
        self.token = response.json()['csrf_token']

    def get(self, path, query=None):
        return self.web.get(path, query, secure=True)

    def post(self, path, data, csrf=True):
        headers = {'HTTP_X_CSRFTOKEN': self.token} if csrf else {}
        return self.web.post(path, data, secure=True, content_type='application/json',
                             HTTP_ORIGIN='https://testserver', **headers)


@override_settings(ROOT_URLCONF=ROOT)
class ReceivingSession(PartnerSession, TestCase):
    grant = staticmethod(tr.TransferTests.grant)
    setUpTestData = classmethod(tr.TransferTests.setUpTestData.__func__)
    policy, checks, evidence = tr.TransferTests.policy, tr.TransferTests.checks, tr.TransferTests.evidence
    plan, call, draft, ship = tr.TransferTests.plan, tr.TransferTests.call, tr.TransferTests.draft, tr.TransferTests.ship
    tearDown = tr.TransferTests.tearDown

    def test_receiver_identity_and_lot_acknowledgement(self):
        tr.TransferTests.setUp(self)
        user = self.destination_user
        grant = user.staff_profile_grants.get()
        StaffActionGrant.objects.create(profile_grant=grant, action_code=VIEW_STOCK_ACTION)
        pair = dict(store_code='TR-STORE', stock_location_code=self.other.code)

        def physical(point):
            return StockPosition.objects.filter(location=point, lot__product=self.product).aggregate(n=Sum('physical'))['n'] or 0

        before = physical(self.central)
        transfer = self.ship()
        self.assertEqual(physical(self.central), before - 3)
        self.assertEqual(physical(self.other), 0)
        self.web = Client(enforce_csrf_checks=True)
        inbound = COUNTER + 'inbound-transfers/'
        self.assertEqual(self.get(inbound, pair).status_code, 403)
        self.login_as(user)
        self.assertEqual(self.get(inbound, pair | {'stock_location_code': self.central.code}).status_code, 403)

        def detail():
            return self.get(inbound, pair | {'id': transfer.pk}).json()['results'][0]['lines'][0]

        line = detail()
        product, = self.get(COUNTER + 'products/', pair | {'sku': line['sku']}).json()['results']
        self.assertEqual(product['base_unit']['code'], line['unit'])
        lot, = line['allocations']
        row = {k: lot[k] for k in ('allocation_id', 'lot_id', 'lot_code', 'expires_on')}
        row.update(sku=line['sku'], unit=line['unit'], good='2', damaged='0')
        data = dict(pair, transfer_id=transfer.pk, lines=[row], code='TEST-A', reason='Kiểm thử')
        first = dict(action='receive', event_id='test-a', data=data)
        self.assertEqual(self.post(TRANSFER, first, csrf=False).status_code, 403)
        self.assertEqual(self.post(TRANSFER, first | {'actor_id': self.manager.pk}).status_code, 400)
        self.assertEqual(self.post(TRANSFER, first | {'data': data | {'received_by': self.manager.pk}}).status_code, 400)
        self.assertEqual(self.post(TRANSFER, first | {'data': data | {'store_code': 'WRONG'}}).status_code, 403)
        self.assertEqual(physical(self.other), 0)
        saved = self.post(TRANSFER, first)
        self.assertEqual(saved.status_code, 201, saved.content)
        self.assertEqual(self.post(TRANSFER, first).json(), saved.json())
        self.assertEqual(TransferReceipt.objects.get(pk=saved.json()['id']).received_by_id, user.pk)
        self.assertEqual(physical(self.other), 2)
        self.assertEqual(Decimal(detail()['remaining']), 1)
        second = dict(first, event_id='test-b', data=dict(data, code='TEST-B'))
        self.assertEqual(self.post(TRANSFER, second).status_code, 400)
        second['data']['lines'] = [dict(row, good='1')]
        self.assertEqual(self.post(TRANSFER, second).status_code, 201)
        self.assertEqual(self.post(TRANSFER, second).status_code, 201)
        self.assertEqual(physical(self.other), 3)
        self.assertEqual(physical(self.central), before - 3)
        self.assertEqual(transfer.receipts.count(), 2)
        self.assertEqual(Decimal(detail()['remaining']), 0)
        self.assertEqual(self.get(inbound, pair).json()['results'], [])
        grant_actions = StaffActionGrant.objects.filter(profile_grant=grant, action_code='inventory.transfer.receive')
        self.assertEqual(grant_actions.count(), 1)
        grant_actions.delete()
        self.assertEqual(self.post(TRANSFER, second).status_code, 403)


@override_settings(ROOT_URLCONF=ROOT)
class CheckoutSession(PartnerSession, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor, cls.point, cls.lots = fixture()
        cls.pair = {'store_code': 'SHOP', 'stock_location_code': cls.point.code}

    def setUp(self):
        self.login_as(self.actor)

    def cart(self, quantity):
        return dict(self.pair, lines=[dict(line_ref='L', sku='COUNTER', quantity=quantity)])

    def test_step_and_decimal_return(self):
        Product.objects.filter(sku='COUNTER').update(quantity_step=Decimal('2'))
        self.assertEqual(self.post(COUNTER+'availability/', self.cart('1')).status_code, 400)
        self.assertEqual(self.post(COUNTER+'availability/', self.cart('2')).status_code, 200)
        Product.objects.filter(sku='COUNTER').update(quantity_step=Decimal('0.1'))
        product, = self.get(COUNTER+'products/', dict(self.pair, sku='COUNTER')).json()['results']
        self.assertEqual(Decimal(product['quantity_step']), Decimal('0.1'))
        self.assertEqual(self.post(COUNTER+'availability/', self.cart('0.15')).status_code, 400)
        body = dict(self.cart('2.1'), sale_ref='SALE', event_id='sell')
        url = COUNTER+'issues/'
        self.assertEqual(self.post(url, body, csrf=False).status_code, 403)
        sale = self.post(url, body)
        self.assertEqual(sale.status_code, 200, sale.content)
        self.assertEqual(self.post(url, body).json(), sale.json())
        self.assertEqual(self.get(url, dict(self.pair, sale_ref='SALE')).json(), sale.json())
        self.assertEqual([a['lot_id'] for a in sale.json()['lines'][0]['allocations']], [lot.pk for lot in self.lots[1::-1]])
        def available():
            return Decimal(self.post(COUNTER+'availability/', self.cart('0.1')).json()['lines'][0]['available_quantity_base'])
        self.assertEqual(available(), Decimal('1.9'))
        opened = dict(event_id='open', sale_ref='SALE', return_ref='RET', stock_location_code=self.point.code,
                      lines=self.cart('0.1')['lines'])
        self.assertEqual(self.post(COUNTER+'returns/', opened).status_code, 200)
        self.assertEqual(available(), Decimal('1.9'))
        receipt = dict(return_ref='RET', event_id='check', stock_location_code=self.point.code, reason='TEST',
                       portions=[dict(line_ref='L', lot_id=self.lots[1].pk, quantity='0.1',
                                      checks=dict.fromkeys(REQUIRED_CHECKS, 'PASS'))])
        received = self.post(COUNTER+'return-receipts/', receipt)
        self.assertEqual(received.status_code, 200, received.content)
        self.assertEqual(self.post(COUNTER+'return-receipts/', receipt).json(), received.json())
        self.assertEqual(available(), Decimal(2))

    def test_import_to_forecast_and_read_only_preview(self):
        today = business_date()
        end = (today - timedelta(days=1)).isoformat()
        start = (today - timedelta(days=28)).isoformat()
        product = Product.objects.get(sku='COUNTER')
        configure_store_replenishment(store=Store.objects.get(code='SHOP'), product=product,
                                      effective_from=today, lead_time_days=2, safety_stock=Decimal(1), reason='TEST')
        pair = {'sku': 'COUNTER', 'store_code': 'SHOP'}
        query = {'sku': 'COUNTER', 'store': 'SHOP'}
        url = '/api/inventory/demand-forecasts/'
        preview = '/api/inventory/replenishment/preview/'
        self.assertEqual(self.get(preview, query).json()['status'], 'MISSING_FORECAST')
        count = StockLedgerEntry.objects.count()
        coverage = dict(pair, source='sales-counter', location='C-P1', complete=True,
                        unit='EA', quantity_step='1', through=end, **{'from': start})
        line = dict(pair, kind='sale', status='COMPLETED', sale_ref='S', line_ref='L1',
                    quantity='56', completed_at=start+'T00:00:00+07:00')
        payload = dict(contract_version='warehouse-counter-demand/1', business_timezone='Asia/Ho_Chi_Minh',
                       cutoff=end, covered_from=start, covered_through=end, snapshot_version='fixture',
                       pairs=[pair], coverage=[coverage], rows=[line])
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'snapshot.json'

            def ingest(**changes):
                path.write_text(json.dumps(payload | changes), encoding='utf-8')
                call_command('import_counter_demand', str(path), stdout=StringIO())

            for invalid in [
                dict(contract_version='v0.74'), dict(coverage=[]), dict(rows=[line, line]),
                dict(coverage=[dict(coverage, complete=False)]), dict(coverage=[dict(coverage, unit='BOX')]),
                dict(coverage=[dict(coverage, quantity_step='0.1')]), dict(coverage=[dict(coverage, location='OTHER')]),
                dict(rows=[dict(line, quantity='1.5')]), dict(rows=[dict(line, status='PENDING')]),
                dict(rows=[dict(line, completed_at=start+'T00:00:00')]), dict(business_timezone='UTC'),
                dict(pairs=[pair, pair]), dict(covered_from=end), dict(rows=[dict(line, extra='not allowed')]),
                dict(rows=[dict(line, sale_ref=None)]), dict(coverage=[dict(coverage, quantity_step=None)]),
            ]:
                with self.subTest(invalid=invalid), self.assertRaises(CommandError):
                    ingest(**invalid)
            self.assertEqual(DemandForecastRun.objects.count(), 0)
            ingest()
            ingest()
            with self.assertRaises(CommandError):
                ingest(rows=[dict(line, quantity='84')])
        self.assertEqual(DemandForecastRun.objects.count(), 1)
        item, = self.get(url, query).json()['results']
        self.assertEqual(item['source_kind'], 'operational')
        self.assertEqual([Decimal(q) for q in item['totals'].values()], [14, 28, 60])
        days = self.get(url, {'id': item['id']}).json()['days']
        self.assertEqual([day['date'] for day in days], [(today + timedelta(days=i)).isoformat() for i in range(30)])
        result = self.get(preview, query).json()
        self.assertEqual(result['status'], 'READY', result)
        self.assertEqual(result['forecast']['run_id'], item['run_id'])
        self.assertEqual(Decimal(result['calculation']['shortfall']), 1)
        self.assertEqual(StockLedgerEntry.objects.count(), count)
        Product.objects.filter(pk=product.pk).update(quantity_step=Decimal('2'))
        self.assertEqual(self.get(preview, query).json()['status'], 'MISSING_FORECAST')
        self.assertEqual(self.get(url, query).json()['results'][0]['source_kind'], 'unverified')
