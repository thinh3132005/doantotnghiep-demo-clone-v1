from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from access_audit.models import WarehouseAccess
from . import test_supplier_prices as prices
from .warehouse_access import DEFAULT_ACTIONS, STAFF, MANAGER, CATALOG_READ
from .permissions import CREATE_PO_ACTION, CREATE_SUPPLIER_PRICE_ACTION
from .models import SupplierPriceVersion, PurchaseOrder
from .business_time import business_date


class StaffPurchaseTests(TestCase):
    fixture = prices.SupplierPriceWorkflowTests
    setUpTestData = classmethod(fixture.setUpTestData.__func__)
    _grant = staticmethod(fixture._grant)
    price_data = fixture.price_data
    post_json = fixture.post_json
    create_and_submit = fixture.create_and_submit
    base = '/api/inventory/'
    po = base + 'purchase-orders/'
    price = base + 'supplier-price-versions/'

    def setUp(self):
        self.staff = WarehouseAccess.objects.create(user=self.buyer, role=STAFF, legacy=False,
            actions=[CATALOG_READ, CREATE_PO_ACTION, CREATE_SUPPLIER_PRICE_ACTION], all_points=False)
        WarehouseAccess.objects.create(user=self.approver, role=MANAGER, legacy=False,
            actions=sorted(DEFAULT_ACTIONS[MANAGER]), all_points=True)

    def test_scope_and_separation(self):
        self.assertTrue(set(self.staff.actions) <= DEFAULT_ACTIONS[STAFF])
        self.assertFalse(self.staff.points.exists())
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.base+'access/').status_code, 403)
        self.assertEqual(self.client.post(self.base+'suppliers/', {}).status_code, 403)
        listing = self.client.get(self.base+'suppliers/', {'context':'po','q':'NCC001'}).json()
        self.assertFalse(listing['can_manage'])
        self.assertEqual(listing['results'][0]['code'], 'NCC001')
        options = self.client.get(self.po).json()
        self.assertTrue(options['can_create'] and options['can_create_price'])
        self.assertFalse(options['can_send'] or options['can_approve'] or options['can_approve_price'])
        self.staff.actions = [CATALOG_READ]
        self.staff.save()
        self.assertEqual(self.client.get(self.po).status_code, 403)
        self.assertEqual(self.post_json(self.buyer, self.price, self.price_data()).status_code, 403)

    def test_approval_and_source(self):
        def find(q, supplier='NCC001'):
            self.client.force_login(self.buyer)
            return self.client.get(self.base+'product-catalog/products/',
                dict(q=q, context='purchase', supplier_code=supplier)).json()['results']
        self.assertEqual(find('sku'), [])
        pid = self.create_and_submit()
        self.assertEqual(find('SKU001'), [])
        path = self.price+str(pid)+'/approve/'
        reason = {'reason':'Kiểm tra'}
        self.assertEqual(self.post_json(self.buyer, path, reason).status_code, 403)
        self.assertEqual(self.post_json(self.approver, path, reason).status_code, 200)
        self.assertEqual(find('sku', 'NCC002'), [])
        for q in ('ku0', 'phẩm một'):
            self.assertEqual(find(q)[0]['prices'][0]['id'], pid)
        data = dict(code='TEST-PO', supplier_code='NCC001', reason='Test',
                    lines=[dict(sku='SKU001',quantity='12',price_version_id=pid)])
        created = self.post_json(self.buyer, self.po, data)
        self.assertEqual(created.status_code, 201, created.content)
        url = self.po+'TEST-PO/approve/'
        self.assertEqual(self.post_json(self.buyer,url,reason).status_code,403)
        self.assertEqual(self.post_json(self.approver,url,reason).status_code,200)
        self.assertEqual(PurchaseOrder.objects.get().status,'APPROVED')
        with patch('django.utils.timezone.now',return_value=timezone.now()+timedelta(days=18)):
            self.assertEqual(find('sku'), [])

    def test_vietnam_midnight_and_foreign_draft(self):
        now = timezone.now().replace(hour=17,minute=1)
        day = now.date()+timedelta(days=1)
        with patch('django.utils.timezone.now', return_value=now):
            price = prices.SupplierPriceWorkflowTests.make_approved_price(self, start=day)
            from .purchase_price_options import effective_approved_prices
            self.assertEqual(effective_approved_prices().get(), price)
            SupplierPriceVersion.objects.filter(pk=price.pk).update(approved_at=now+timedelta(minutes=1))
            self.assertFalse(effective_approved_prices().exists())
        draft = self.post_json(self.approver, self.price, self.price_data(version='OTHER',
                               valid_from=(business_date()+timedelta(days=60)).isoformat(),valid_to=None))
        self.assertEqual(draft.status_code,201,draft.content)
        self.assertEqual(self.post_json(self.buyer,self.price+str(draft.json()['id'])+'/submit/',
                                        dict(reason='Test')).status_code,403)
