from decimal import Decimal
from secrets import token_urlsafe
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from access_audit.models import WarehouseAccess, AuditEntry
from . import test_transfers as tr, test_qc_recount as recount
from .test_purchase_replenishment import PurchaseScenario
from .models import DispatchRoute, Store, StockLocation, StockLedgerEntry, StockTransfer, PurchaseOrder, StockPosition
from .warehouse_access import DEFAULT_ACTIONS, STAFF, MANAGER, ADMIN, SUGGEST_PURCHASE, SUGGEST_TRANSFER

ROOT = '/api/inventory/'
PROPOSE = ROOT + 'replenishment/proposals/'


def assign(user, role, *points):
    access = WarehouseAccess.objects.create(user=user, role=role, actions=sorted(DEFAULT_ACTIONS[role]))
    access.points.set(points)
    return access


def route(user, source, store):
    DispatchRoute.objects.create(user=user, source=source, destination=store.stock_location, store=store)


class Web:
    def login(self, user):
        self.web = Client(enforce_csrf_checks=True)
        secret = token_urlsafe(30)
        user.set_password(secret)
        user.save(update_fields=['password'])
        self.csrf = self.web.get('/api/admin/session/').json()['csrf_token']
        res = self.post('/api/admin/login/', dict(username=user.username, password=secret))
        self.assertEqual(res.status_code, 200)
        self.csrf = res.json()['csrf_token']
        return res.json()

    def post(self, url, body):
        return self.web.post(url, body, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)

    def prepare(self, kind, sku):
        return self.web.get(PROPOSE, dict(prepare=1, kind=kind, sku=sku))

    def suggest(self, kind, sku):
        response = self.prepare(kind, sku)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(set(response.json()), {'sku', 'kind', 'routes', 'quantity', 'unit'})
        data = {k:response.json()[k] for k in ('sku', 'routes', 'quantity')}
        url = PROPOSE+'?kind='+kind
        payload = dict(action='create', event_id='fixture', data=data)
        saved = self.post(url, payload)
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertEqual(saved.json(), self.post(url, payload).json())
        self.assertEqual(set(saved.json()), {'id'})
        return saved.json()['id']


class RouteFlow(Web, TestCase):
    grant = staticmethod(tr.TransferTests.grant)
    setUpTestData = classmethod(tr.TransferTests.setUpTestData.__func__)
    policy, checks, evidence = tr.TransferTests.policy, tr.TransferTests.checks, tr.TransferTests.evidence
    plan, call, tearDown = tr.TransferTests.plan, tr.TransferTests.call, tr.TransferTests.tearDown

    def setUp(self):
        tr.TransferTests.setUp(self)
        self.staff = get_user_model().objects.create_user(username='route-test')
        self.scope = assign(self.staff, STAFF, self.central)
        self.review = assign(self.manager, MANAGER, self.central)
        self.other2 = StockLocation.objects.create(code='Kho_002', name='Second')
        Store.objects.create(code='CH_002', stock_location=self.other2)
        self.login(self.staff)

    def capacity(self):
        response = self.web.get(ROOT+'product-catalog/products/', dict(context='transfer-capacity', q=self.product.sku))
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data['results'], [data['exact']])
        return data['exact']['capacity']

    def test_capacity_scope_and_floor(self):
        from .models import TransferSourcePlan
        from .permissions import VIEW_STOCK_ACTION
        url = ROOT+'product-catalog/products/'
        query = dict(context='transfer-capacity')
        TransferSourcePlan.objects.all().delete()
        self.assertIsNone(self.capacity()['maximum'])
        self.assertIsNone(self.capacity()['protected'])
        self.assertEqual(self.web.get(url, dict(context='transfer')).json()['count'], 0)
        self.review.points.add(self.other)
        self.plan('1')
        self.product.quantity_step = Decimal('2')
        self.product.save(update_fields=['quantity_step'])
        self.assertEqual(Decimal(self.capacity()['maximum']), 4)
        self.assertNotIn('capacity', self.web.get(url, dict(context='transfer')).json()['results'][0])
        self.product.quantity_step = None
        self.product.save(update_fields=['quantity_step'])
        self.assertIsNone(self.capacity()['maximum'])
        self.scope.points.set([self.other])
        self.assertEqual(self.web.get(url, query).status_code, 403)
        self.scope.points.set([self.central])
        self.scope.actions = [a for a in self.scope.actions if a != VIEW_STOCK_ACTION]
        self.scope.save(update_fields=['actions'])
        self.assertEqual(self.web.get(url, query).status_code, 403)
        self.assertIn(Client().get(url, query).status_code, [401,403])

    def test_capacity_lot_exclusions(self):
        from datetime import timedelta
        from .models import StockLot
        StockLot.objects.filter(pk=self.lot_a).update(expires_on=tr.business_date()-timedelta(days=1))
        tr.apply_stock_change(location=self.central, lot=StockLot.objects.get(pk=self.lot_b),
                              quarantined_delta=Decimal(1), reserved_delta=Decimal(1),
                              system_actor='test', reason='Fixture', reference='QC-HOLD')
        c = self.capacity()
        self.assertEqual([Decimal(c[k]) for k in ('available','eligible','maximum')], [4,0,0])
        for reason in ['Đã giữ chỗ','Đang cách ly','Lô đã hết hạn']:
            self.assertIn(reason, c['reasons'])

    def test_capacity_hold_and_dispatch(self):
        from django.core.exceptions import ValidationError
        route(self.staff, self.central, self.other.store)
        self.review.points.add(self.other)
        tr.apply_stock_change(location=self.central, lot=tr.StockLot.objects.get(pk=self.lot_a),
                              physical_delta=Decimal(93), system_actor='test', reason='Fixture', reference='CAPACITY-99')
        self.plan('30')
        def maximum():
            return Decimal(self.capacity()['maximum'])
        self.assertEqual(maximum(), 69)
        def draft(code):
            return self.call('create',dict(code=code,destination=self.other.code,reason='Test',
                lines=[dict(sku=self.product.sku,quantity='40')]),actor=self.staff)['id']
        a,b = draft('A40'),draft('B40')
        self.assertEqual(maximum(), 69)
        def act(action,pk):
            self.call(action,dict(transfer_id=pk,reason='test'),actor=self.manager if action=='approve' else self.staff)
        act('approve',a)
        self.assertEqual(maximum(), 29)
        with self.assertRaisesMessage(ValidationError,'không đủ lượng'):
            act('approve',b)
        self.plan('60')
        self.assertEqual(maximum(), 0)
        with self.assertRaisesMessage(ValidationError,'không đủ lượng'):
            act('dispatch',a)
        self.plan('30')
        act('dispatch',a)
        self.assertEqual(maximum(), 29)
        self.assertEqual(Decimal(self.capacity()['available']),59)

    def test_dispatch_without_read_or_receive(self):
        url = ROOT+'transfers/'
        locations = ROOT+'location-catalog/locations/'
        def targets():
            return [p['code'] for p in self.web.get(locations, dict(context='transfer')).json()['results']]
        self.assertEqual(targets(), [])
        route(self.staff, self.central, self.other.store)
        self.assertEqual(targets(), [self.other.code])
        for key in ('stock/', 'ledger/'):
            response = self.web.get(ROOT+key, dict(location=self.other.code, sku=self.product.sku))
            self.assertIn(response.status_code, [403,404])
        body = dict(action='create',event_id='new',data=dict(code='TR-TEST',destination=self.other2.code,
                    reason='test',lines=[dict(sku=self.product.sku,quantity='2')]))
        self.assertEqual(self.post(url,body).status_code,403)
        body['data']['destination']=self.other.code
        self.assertEqual(self.web.post(url,body,content_type='application/json').status_code,403)
        saved=self.post(url,body)
        self.assertEqual(saved.status_code,201,saved.content)
        def act(key):
            return self.post(url,dict(action=key,event_id=key,data=dict(transfer_id=saved.json()['id'],reason='test')))
        self.assertEqual(act('approve').status_code,403)
        self.login(self.manager)
        self.assertEqual(act('approve').status_code,403)
        self.review.points.add(self.other)
        self.assertEqual(act('approve').status_code,201)
        self.login(self.staff)
        self.assertEqual(act('dispatch').status_code,201)
        self.assertEqual(act('receive').status_code,403)
        self.assertFalse(self.scope.points.filter(pk=self.other.pk).exists())

    def test_suggest_transfer(self):
        route(self.staff,self.central,self.other.store)
        self.assertEqual(self.prepare('TRANSFER', self.product.sku).status_code,409)
        tr.TransferTests.proposal_fixture(self)
        n=StockLedgerEntry.objects.count()
        pk=self.suggest('TRANSFER',self.product.sku)
        def own():
            return self.web.get(PROPOSE, dict(id=pk))
        self.assertEqual(own().json()['status'], 'PENDING')
        payload = dict(action='draft', event_id='linked', data=dict(id=pk, destination=self.other.code))
        self.assertEqual(self.post(PROPOSE, payload).status_code, 400)
        balances = lambda: list(StockPosition.objects.order_by('pk').values_list('physical', 'reserved'))
        before = balances()
        review=dict(action='accept',event_id='ok',data=dict(id=pk,reason='test',quantities={'TR-STORE':'3'}))
        self.assertEqual(self.post(PROPOSE,review).status_code,403)
        self.login(self.manager)
        self.assertEqual(self.post(PROPOSE,review).status_code,403)
        self.review.points.add(self.other)
        result=self.post(PROPOSE,review)
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(StockLedgerEntry.objects.count(),n)
        self.assertFalse(StockTransfer.objects.exists())
        second = get_user_model().objects.create_user(username='not-owner')
        a = assign(second, STAFF, self.central)
        a.points.add(self.other)
        self.assertFalse(a.all_points)
        route(second, self.central, self.other.store)
        self.login(second)
        self.assertEqual(own().status_code, 404)
        self.assertEqual(self.web.get(PROPOSE).json()['results'], [])
        self.assertEqual(self.post(PROPOSE, payload).status_code, 403)
        self.login(self.staff)
        self.assertEqual(self.web.get(PROPOSE, dict(id=pk,kind='PURCHASE')).status_code, 404)
        self.assertEqual(self.post(PROPOSE+'?kind=PURCHASE',payload).status_code, 400)
        summary = own().json()
        self.assertEqual(set(summary), {'id','sku','status','unit','kind','routes'})
        row, = summary['routes']
        self.assertEqual(set(row), {'destination','quantity','draft','can_draft'})
        self.assertTrue(row['can_draft'])
        self.assertEqual(Decimal(row['quantity']),3)
        bad = payload | {'data':dict(id=pk, destination=self.other2.code)}
        self.assertEqual(self.post(PROPOSE,bad).status_code,403)
        self.scope.actions.remove('inventory.transfer.create')
        self.scope.save()
        self.assertFalse(own().json()['routes'][0]['can_draft'])
        self.assertEqual(self.post(PROPOSE,payload).status_code,403)
        self.scope.actions.append('inventory.transfer.create')
        self.scope.save()
        self.assertEqual(self.web.post(PROPOSE,payload,content_type='application/json').status_code,403)
        draft = self.post(PROPOSE,payload)
        self.assertEqual(draft.status_code,200,draft.content)
        for key in ['linked','linked-again']:
            self.assertEqual(self.post(PROPOSE,payload|{'event_id':key}).json(),draft.json())
        transfer = StockTransfer.objects.get()
        self.assertEqual(transfer.created_by,self.staff)
        self.assertEqual(transfer.pk,draft.json()['transfer_id'])
        self.assertEqual(own().json()['routes'][0]['draft'],transfer.code)
        self.assertEqual(balances(),before)
        self.assertEqual(StockLedgerEntry.objects.count(),n)
        DispatchRoute.objects.filter(user=self.staff).delete()
        self.assertEqual(own().status_code,404)
        self.assertEqual(self.post(PROPOSE,payload).status_code,403)
        route(self.staff, self.central, self.other.store)
        def act(key):
            return self.post(ROOT+'transfers/',dict(action=key,event_id=key,data=dict(transfer_id=transfer.pk,reason='test')))
        self.assertEqual(act('approve').status_code,403)
        self.login(self.manager)
        self.assertEqual(act('approve').status_code,201)
        self.login(self.staff)
        self.assertEqual(act('dispatch').status_code,201)
        self.assertEqual(act('receive').status_code,403)
        self.assertEqual(sum(x[0] for x in before)-sum(x[0] for x in balances()),3)

    def test_admin_routes(self):
        url=ROOT+'access/'
        self.assertEqual(self.web.get(url).status_code,403)
        admin=get_user_model().objects.create_user(username='admin-route')
        assign(admin,ADMIN)
        self.login(admin)
        data=dict(username=self.staff.username,role=STAFF,enabled=True,all_points=False,
                  points=[self.central.code],routes=[self.other.code],actions=self.scope.actions,reason='test')
        def update(**kw):
            return self.web.put(url,data|kw,content_type='application/json',HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(update(all_points=True).status_code,400)
        self.assertEqual(update(routes=[self.central.code]).status_code,400)
        self.assertEqual(update(actions=['inventory.qc.release']).status_code,400)
        saved=update()
        self.assertEqual(saved.status_code,200,saved.content)
        self.assertEqual(saved.json()['routes'],[self.other.code])
        self.assertEqual(saved.json()['points'],[self.central.code])
        self.assertTrue(AuditEntry.objects.filter(action='inventory.access.updated',subject_user=self.staff).exists())
        self.assertEqual(update(routes=[]).status_code,200)
        self.assertFalse(DispatchRoute.objects.filter(user=self.staff).exists())


class PurchaseFlow(Web, TestCase):
    def test_purchase(self):
        c=PurchaseScenario()
        p=c.product()
        scope=assign(c.clerk,STAFF,c.central)
        scope.actions=[SUGGEST_PURCHASE,'inventory.view_stock']
        scope.save()
        for s in c.stores:
            route(c.clerk,c.central,s)
        self.login(c.clerk)
        self.assertEqual(self.prepare('TRANSFER',p.sku).status_code,403)
        n=PurchaseOrder.objects.count()
        pk=self.suggest('PURCHASE',p.sku)
        self.assertTrue(pk)
        self.assertEqual(PurchaseOrder.objects.count(),n)
        assign(c.manager, MANAGER, c.central, *(s.stock_location for s in c.stores))
        self.login(c.manager)
        decision = self.post(PROPOSE+'?kind=PURCHASE',dict(action='accept',event_id='purchase',
                             data=dict(id=pk,quantity='8',reason='test')))
        self.assertEqual(decision.status_code,200,decision.content)
        price = c.price(p,c.clerk)
        self.login(c.clerk)
        def po():
            return self.post(ROOT+'purchase-orders/',dict(code='LINK-STAFF',supplier_code=c.supplier.code,reason='test',
                lines=[dict(sku=p.sku,price_version_id=price.pk,purchase_proposal_id=pk,quantity='3')]))
        self.assertEqual(po().status_code,403)
        scope.actions.append('inventory.purchase.create')
        scope.save()
        summary=self.web.get(PROPOSE, dict(id=pk,kind='PURCHASE')).json()
        self.assertTrue(summary['can_link'])
        self.assertNotIn('snapshot',summary)
        order=po()
        self.assertEqual(order.status_code,201,order.content)
        self.assertEqual(order.json()['lines'][0]['purchase_proposal_id'],pk)
        self.assertEqual(order.json()['status'],'DRAFT')
        scope.actions=[SUGGEST_TRANSFER,'inventory.view_stock']
        scope.save()
        self.assertEqual(self.prepare('PURCHASE',p.sku).status_code,403)


class ChecklistFlow(Web, TestCase):
    proof = recount.RecountTests.proof
    receive = recount.RecountTests.receive

    def test_check(self):
        recount.RecountTests.setUp(self)
        url=ROOT+'qc/'
        info=self.login(self.a)
        self.assertIn('inventory.qc.checklist',info['qc_actions'])
        data=dict(action='save_check',part_id=self.part.pk,criterion='SKU',result='PASS',note='test')
        self.assertEqual(self.web.post(url,data,content_type='application/json').status_code,403)
        self.assertEqual(self.post(url,data|{'note':''}).status_code,400)
        self.assertIn(self.post(url,data).status_code,[200,201])
        for action in ['create_part','decide_part','configure_evidence','request_exception']:
            self.assertEqual(self.post(url,dict(action=action,part_id=self.part.pk)).status_code,403,action)
        self.login(self.b)
        self.assertIn(self.post(url,data).status_code,[200,201])
        self.login(self.a)
        self.post(url,data)
        self.login(self.b)
        for outcome in ['RELEASE','REJECT']:
            self.assertEqual(self.post(url,dict(action='decide_part',part_id=self.part.pk,
                                               outcome=outcome,reason='test')).status_code,403)
