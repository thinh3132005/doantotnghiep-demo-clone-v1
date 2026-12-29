from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from access_audit.models import StaffProfile
from sales.models import Product, UnitOfMeasure

from .ledger import apply_stock_change
from .models import StockLocation, StockLot, Store, Supplier, SupplierPriceVersion
from .permissions import CREATE_PO_ACTION, CREATE_SUPPLIER_PRICE_ACTION, VIEW_STOCK_ACTION
from .test_location_catalog import user_at


BASE = '/api/inventory/product-catalog/'


class ProductCatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.central = StockLocation.objects.create(code='CAT-C', name='Kho trung tâm', is_central=True)
        cls.point = StockLocation.objects.create(code='CAT-P', name='Điểm từng có giao dịch')
        cls.unit = UnitOfMeasure.objects.create(code='HOP', name='Hộp')
        cls.other_unit = UnitOfMeasure.objects.create(code='CHAI', name='Chai')
        cls.product = Product.objects.create(sku='CAT-SKU', name='Bánh quy', base_unit=cls.unit, quantity_step=Decimal('0.25'))
        cls.other = Product.objects.create(sku='CAT-SKU1', name='Bánh quy giòn', base_unit=cls.other_unit)
        cls.reader = user_at('catalog-reader', [cls.point], [VIEW_STOCK_ACTION])
        cls.buyer = user_at('catalog-buyer', [], [CREATE_PO_ACTION, CREATE_SUPPLIER_PRICE_ACTION], StaffProfile.PURCHASING)
        cls.outsider = get_user_model().objects.create_user(username='catalog-outsider')

    def test_replenishment_lookup_includes_canonical_skus_without_a_stock_position(self):
        visible = Store.objects.create(code='CAT-STORE', stock_location=self.point)
        self.client.force_login(self.reader)
        url = BASE + 'products/'
        params = {'context': 'replenishment', 'store': visible.code, 'q': 'GIÒN'}
        self.assertEqual([row['sku'] for row in self.client.get(url, params).json()['results']], [self.other.sku])
        self.assertEqual(self.client.get(url, {**params, 'store': 'UNASSIGNED'}).status_code, 403)
        self.assertEqual(self.client.get(url, {**params, 'store': ''}).status_code, 403)

    def test_lookup_exact_partial_name_unit_filter_pages_and_detail(self):
        Product.objects.bulk_create([
            Product(sku=f'PAGE-{index:02}', name='Sản phẩm phân trang', base_unit=self.unit) for index in range(23)
        ])
        self.client.force_login(self.reader)
        first = self.client.get(BASE + 'products/', {'q': '  cat-sku  '}).json()
        self.assertEqual(first['count'], 2)
        self.assertEqual(first['exact']['id'], self.product.pk)
        self.assertEqual(Decimal(first['exact']['quantity_step']), Decimal('0.25'))
        self.assertEqual(first['exact']['base_unit'], {'id': self.unit.pk, 'code': 'HOP', 'name': 'Hộp'})
        self.assertNotIn('is_active', first['exact'])
        for query in ('Bánh quy', 'CAT-', 'CAT-NOT-FOUND'):
            self.assertIsNone(self.client.get(BASE + 'products/', {'q': query}).json()['exact'])
        by_name = self.client.get(BASE + 'products/', {'q': 'Bánh quy', 'unit': ' chai '}).json()
        self.assertEqual([item['id'] for item in by_name['results']], [self.other.pk])
        self.assertIsNone(by_name['results'][0]['quantity_step'])
        paged = self.client.get(BASE + 'products/', {'q': 'PAGE-', 'page': 2, 'unit': 'HOP'}).json()
        self.assertEqual((paged['page'], paged['pages'], paged['count'], len(paged['results'])), (2, 2, 23, 3))
        self.assertEqual(self.client.get(BASE + f'products/{self.product.pk}/').json(), first['exact'])
        units = self.client.get(BASE + 'units/', {'q': 'hop'}).json()
        self.assertEqual(units['exact'], first['exact']['base_unit'])
        self.assertEqual(self.client.get(BASE + 'units/', {'q': 'Hộp'}).json()['count'], 1)
        self.assertEqual(self.client.get(BASE + f'units/{self.unit.pk}/').json(), units['exact'])
        self.assertEqual(self.client.get(BASE + 'products/9223372036854775807/').status_code, 404)
        self.assertEqual(self.client.get(BASE + 'units/9223372036854775807/').status_code, 404)

    def test_list_query_count_does_not_grow_with_page_size(self):
        self.client.force_login(self.reader)
        path = BASE + 'products/'
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(len(self.client.get(path).json()['results']), 2)
        Product.objects.bulk_create([
            Product(sku=f'CAP-{index:02}', name='Sản phẩm thử', base_unit=self.unit) for index in range(25)
        ])
        with self.assertNumQueries(len(small)):
            listing = self.client.get(path, {'page_size': 1000}).json()
        self.assertEqual((listing['count'], len(listing['results'])), (27, 20))

    def test_permissions_and_mutations(self):
        self.assertEqual(self.client.get(BASE + 'products/').status_code, 403)
        self.client.force_login(self.outsider)
        for url in ('products/', 'units/', f'products/{self.product.pk}/'):
            self.assertEqual(self.client.get(BASE + url).status_code, 403)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(BASE + 'products/', {'context': 'supplier-price'}).status_code, 403)
        self.assertEqual(self.client.get(BASE + 'products/', {'context': 'transfer'}).status_code, 403)
        for kind, pk in [('products', self.product.pk), ('units', self.unit.pk)]:
            self.assertEqual(self.client.post(BASE + f'{kind}/', {'name': 'Không được tạo'}).status_code, 405)
            self.assertEqual(self.client.put(BASE + f'{kind}/{pk}/', {'name': 'Không được đổi'}).status_code, 405)
            self.assertEqual(self.client.delete(BASE + f'{kind}/{pk}/').status_code, 405)

    def test_po_lookup_returns_only_eligible_supplier_prices(self):
        now = timezone.now()
        supplier = Supplier.objects.create(code='CAT-SUP', name='Nhà cung cấp A')
        other = Supplier.objects.create(code='CAT-OTHER', name='Nhà cung cấp B')
        def approved(vendor, product, version, start, end=None):
            return SupplierPriceVersion.objects.create(
                supplier=vendor, product=product, version=version, unit_price=Decimal('2500'),
                valid_from=start, valid_to=end, status=SupplierPriceVersion.Status.APPROVED,
                created_by=self.buyer, submitted_by=self.buyer, submitted_at=now,
                approved_by=self.buyer, approved_at=now,
            )

        valid_price = approved(supplier, self.product, 'VALID', now.date())
        approved(supplier, self.product, 'EXPIRED', now.date() - timedelta(days=2), now.date() - timedelta(days=1))
        competitor = Product.objects.create(sku='CAT-FOREIGN', name='SKU nhà cung cấp khác',
                                            base_unit=self.unit, quantity_step=Decimal('1'))
        competitor_price = approved(other, competitor, 'FOREIGN', now.date())
        self.client.force_login(self.buyer)
        purchase = {'context': 'purchase', 'supplier_code': 'cat-sup'}
        result = self.client.get(BASE + 'products/', purchase).json()
        self.assertEqual([row['id'] for row in result['results']], [self.product.pk])
        self.assertEqual([row['id'] for row in result['results'][0]['prices']], [valid_price.pk])
        self.assertEqual(self.client.get(BASE + f'products/{competitor.pk}/', purchase).status_code, 404)
        self.assertEqual(self.client.get(BASE + 'products/', {'context': 'supplier-price'}).json()['count'], 3)
        forged = {'code': 'CAT-INVALID', 'supplier_code': supplier.code, 'reason': 'Kiểm tra nguồn giá',
                  'lines': [{'sku': competitor.sku, 'price_version_id': competitor_price.pk, 'quantity': '1'}]}
        self.assertEqual(self.client.post('/api/inventory/purchase-orders/', forged, content_type='application/json').status_code, 400)
        post = {'code': 'CAT-PO', 'supplier_code': supplier.code, 'reason': 'Kiểm tra giá',
                'lines': [{'sku': self.product.sku, 'price_version_id': valid_price.pk, 'quantity': '0.3'}]}
        response = self.client.post('/api/inventory/purchase-orders/', post, content_type='application/json')
        self.assertEqual(response.status_code, 400, response.content)
        post['lines'][0]['quantity'] = '0.5'
        self.assertEqual(self.client.post('/api/inventory/purchase-orders/', post, content_type='application/json').status_code, 201)
        Supplier.objects.filter(pk=supplier.pk).update(is_active=False)
        self.assertEqual(self.client.get(BASE + 'products/', purchase).status_code, 404)

    def test_history_scope_preserves_inactive_points_and_unconfigured_skus(self):
        self.other.quantity_step = Decimal('1')
        self.other.save(update_fields=['quantity_step'])
        lot = StockLot.objects.create(product=self.other, receipt_line_ref='CAT-OLD')
        for amount in (Decimal('1'), Decimal('-1')):
            apply_stock_change(location=self.point, lot=lot, physical_delta=amount,
                               system_actor='test', reason='Fixture lịch sử', reference='CAT-OLD')
        Product.objects.filter(pk=self.other.pk).update(quantity_step=None)
        StockLocation.objects.filter(pk=self.point.pk).update(is_active=False)
        self.client.force_login(self.reader)
        history = self.client.get(BASE + 'products/', {'context': 'history', 'location': self.point.code}).json()
        self.assertEqual([item['id'] for item in history['results']], [self.other.pk])
        stock = self.client.get(BASE + 'products/', {'context': 'stock', 'location': self.point.code}).json()
        self.assertEqual([item['id'] for item in stock['results']], [self.other.pk])
        query = {'context': 'stock', 'location': self.point.code, 'q': self.product.sku}
        known = self.client.get(BASE + 'products/', query).json()
        self.assertEqual([item['id'] for item in known['results']], [self.other.pk])
        self.assertEqual(known['exact']['id'], self.product.pk)
        self.assertEqual(self.client.get(BASE + 'products/', query | {'location': self.central.code}).status_code, 403)
        self.assertEqual(self.client.get(BASE + 'products/', {'context': 'history', 'location': self.central.code}).status_code, 403)
