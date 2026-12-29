from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from io import StringIO
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command, CommandError
from django.db import close_old_connections, connection
from django.test import Client, TestCase, TransactionTestCase

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from sales.models import Product, UnitOfMeasure

from .ledger import apply_stock_change
from .counter_returns import RETURN_SOURCE, SALE_SOURCE
from .location_catalog import ACTIONS, CREATE, EDIT, MAP, STATUS, VIEW
from .models import InventoryCommandResult, ReplenishmentProposal, StockLocation, StockLot, StockPosition, Stocktake, StockTransfer, Store
from .permissions import VIEW_STOCK_ACTION
from .transfer_permissions import ACTIONS as TRANSFER_ACTIONS
from .transfers import execute


BASE = '/api/inventory/location-catalog/'


def user_at(name, points, actions, profile=StaffProfile.MANAGEMENT):
    account = get_user_model().objects.create_user(username=name)
    grant = StaffProfileGrant.objects.create(user=account, profile=profile)
    StaffActionGrant.objects.bulk_create([StaffActionGrant(profile_grant=grant, action_code=action) for action in actions])
    StaffLocationGrant.objects.bulk_create([StaffLocationGrant(user=account, location=point) for point in points])
    return account


def payload(point, **overrides):
    return {'code': point.code, 'name': point.name, 'address': point.address,
            'is_active': point.is_active, 'reason': 'Thử danh mục'} | overrides


def put(client, path, values, revision=None):
    revision = revision or client.get(path).json()['revision']
    return client.put(path, values, content_type='application/json', HTTP_IF_MATCH=revision)


def stock_lot():
    unit = UnitOfMeasure.objects.create(code='FR02-EA', name='Đơn vị')
    product = Product.objects.create(sku='FR02-SKU', name='SKU thử', base_unit=unit, quantity_step=Decimal('1'))
    return StockLot.objects.create(product=product, receipt_line_ref='FR02-LOT')


class LocationCatalogTests(TestCase):
    def setUp(self):
        self.central = StockLocation.objects.create(code='FR02-C', name='Kho trung tâm', is_central=True)
        self.point = StockLocation.objects.create(code='FR02-A', name='Điểm nhận A')
        self.other = StockLocation.objects.create(code='FR02-B', name='Điểm nhận B')
        self.manager = user_at('fr02-manager', [self.central, self.point, self.other], ACTIONS)
        self.client.force_login(self.manager)
        self.detail = BASE + f'locations/{self.point.pk}/'

    def create_location(self, **values):
        return self.client.post(BASE + 'locations/', payload(self.point, **values), content_type='application/json')

    def create_store(self, code, point):
        return self.client.post(BASE + 'stores/', {'profile': {'name': 'Cửa hàng thử'}, 'code': code, 'location_id': point.pk, 'reason': 'Thử ánh xạ'},
                                content_type='application/json')

    def test_create_normalization_central_uniqueness_and_no_implicit_scope(self):
        response = self.create_location(code='  FR02-NEW ', name='Điểm mới')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['code'], 'FR02-NEW')
        self.assertFalse(self.manager.staff_location_grants.filter(location_id=response.json()['id']).exists())
        self.assertEqual(self.create_location(code=' fr02-new ').status_code, 409)
        self.assertEqual(self.create_location(code='FR02-C2', is_central=True).status_code, 409)
        self.assertEqual(put(self.client, self.detail, payload(self.point, is_central=True)).status_code, 400)

    def test_list_search_and_pagination_respect_point_scope_and_status(self):
        for index in range(23):
            point = StockLocation.objects.create(code=f'FIND-{index:02}', name='Điểm tra cứu')
            StaffLocationGrant.objects.create(user=self.manager, location=point)
        StockLocation.objects.create(code='FIND-HIDDEN', name='Điểm tra cứu')
        listing = self.client.get(BASE + 'locations/', {'q': 'tra cứu', 'page': 2}).json()
        self.assertEqual((listing['count'], listing['page'], listing['pages']), (23, 2, 2))
        self.assertEqual(len(listing['results']), 3)
        exact = self.client.get(BASE + 'locations/', {'q': ' fr02-c ', 'type': 'central'}).json()
        self.assertEqual(exact['exact']['id'], self.central.pk)
        self.assertEqual(exact['count'], 1)

    def test_stock_lookup_searches_full_assigned_scope_without_catalog_metadata(self):
        reader = user_at('stock-search', [self.central], [VIEW_STOCK_ACTION])
        for index in range(23):
            item = StockLocation.objects.create(code=f'BX-{index:02}-M', name='Điểm Kho Gốm', address='Nội bộ')
            StaffLocationGrant.objects.create(user=reader, location=item)
        StockLocation.objects.create(code='BX-HIDDEN-M', name='Điểm Kho Gốm')
        self.client.force_login(reader)
        resource = BASE + 'locations/'
        response = self.client.get(resource, {'context': 'stock', 'q': 'x', 'page': 2})
        self.assertEqual(response.status_code, 200)
        listing = response.json()
        self.assertEqual((listing['count'], listing['page'], listing['pages']), (23, 2, 2))
        self.assertEqual([row['code'] for row in listing['results']], ['BX-20-M', 'BX-21-M', 'BX-22-M'])
        self.assertNotIn('address', listing['results'][0])
        self.assertEqual(self.client.get(resource, {'context': 'stock', 'q': 'GỐM'}).json()['count'], 23)
        self.assertEqual(self.client.get(resource, {'context': 'stock', 'q': 'HIDDEN'}).json()['count'], 0)
        self.client.force_login(user_at('catalog-only-stock-search', [self.central], [VIEW]))
        self.assertEqual(self.client.get(resource, {'context': 'stock', 'q': 'x'}).status_code, 403)

    def test_replenishment_store_lookup_respects_active_mapped_stock_scope(self):
        Store.objects.create(code='BXR-POINT', stock_location=self.point)
        Store.objects.create(code='BXR-HIDDEN', stock_location=self.other)
        reader = user_at('replenishment-search', [self.point], [VIEW_STOCK_ACTION])
        self.client.force_login(reader)
        url = BASE + 'stores/'
        data = self.client.get(url, {'context': 'replenishment', 'q': 'x'}).json()
        self.assertEqual([row['code'] for row in data['results']], ['BXR-POINT'])
        self.assertEqual(self.client.get(url, {'context': 'replenishment', 'q': 'nhận'}).json()['count'], 1)
        self.point.is_active = False
        self.point.save(update_fields=['is_active'])
        self.assertEqual(self.client.get(url, {'context': 'replenishment', 'q': 'x'}).json()['count'], 0)

    def test_location_contact_and_area_are_saved_audited_and_scoped(self):
        initial_revision = self.client.get(self.detail).json()['revision']
        submitted = payload(self.point, contact_name='  Người trực kho  ', contact_phone='  0123 456 789 ',
                            area_sqm='125,50')
        saved = put(self.client, self.detail, submitted, initial_revision)
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertNotEqual(saved.json()['revision'], initial_revision)
        self.assertEqual(saved.json()['area_sqm'], '125.50')
        self.assertEqual(saved.json()['contact_name'], 'Người trực kho')
        self.assertEqual(saved.json()['contact_phone'], '0123 456 789')
        self.assertEqual(put(self.client, self.detail, submitted, initial_revision).status_code, 412)
        self.assertEqual(put(self.client, self.detail, payload(self.point, address='Địa chỉ mới')).status_code, 200)
        detail = self.client.get(self.detail).json()
        self.assertEqual(detail['area_sqm'], '125.50')
        self.assertEqual(detail['history'][1]['after']['contact_phone'], '0123 456 789')
        listing = self.client.get(BASE + 'locations/', {'q': self.point.code}).json()
        self.assertNotIn('contact_phone', listing['exact'])
        self.assertNotIn('contact_phone', listing['results'][0])
        viewer = user_at('fr02-contact-viewer', [self.point], [VIEW, STATUS])
        self.client.force_login(viewer)
        self.assertEqual(put(self.client, self.detail, payload(self.point, contact_phone='0999')).status_code, 403)

    def test_location_area_validation_and_optional_fields_on_create(self):
        for invalid_area in ('0', '-1', '0.001', 'NaN', '10000000000', True):
            with self.subTest(area=invalid_area):
                self.assertEqual(self.create_location(code='FR02-META', area_sqm=invalid_area).status_code, 400)
        created = self.create_location(code='FR02-META', contact_name='Phụ trách điểm',
                                       contact_phone='+84 900 000 000', area_sqm='99.75')
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()['area_sqm'], '99.75')
        self.assertEqual(created.json()['contact_name'], 'Phụ trách điểm')
        self.assertIsNone(self.client.get(self.detail).json()['area_sqm'])

    def test_catalog_note_is_optional_and_changes_are_audited(self):
        location = self.client.post(BASE + 'locations/', {'code': 'FR02-NOTE', 'name': 'Điểm thử'},
                                    content_type='application/json')
        self.assertEqual(location.status_code, 201, location.content)
        store = self.client.post(BASE + 'stores/', {'profile': {'name': 'Cửa hàng thử'},
            'code': 'FR02-STORE-NOTE', 'location_id': self.point.pk, 'reason': '   ',
        }, content_type='application/json')
        self.assertEqual(store.status_code, 201, store.content)
        updated = put(self.client, self.detail, payload(self.point, address='Địa chỉ cập nhật', reason=''))
        self.assertEqual(updated.status_code, 200, updated.content)
        audits = AuditEntry.objects.filter(actor=self.manager, action__startswith='inventory.location_catalog.')
        self.assertEqual(audits.filter(reason='Không có ghi chú từ người thao tác.').count(), 3)

    def test_catalog_summary_counts_only_scoped_points_and_stores_before_filters(self):
        Store.objects.create(code='FR02-STORE-A', stock_location=self.point)
        Store.objects.create(code='FR02-STORE-B', stock_location=self.other)
        self.other.is_active = False
        self.other.save(update_fields=['is_active'])
        outside = StockLocation.objects.create(code='FR02-HIDDEN', name='Điểm ngoài phạm vi')
        Store.objects.create(code='FR02-STORE-HIDDEN', stock_location=outside)

        for kind, total, active in (('locations', 3, 2), ('stores', 2, 1)):
            response = self.client.get(BASE + f'{kind}/', {'summary': '1', 'status': 'inactive'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['summary'], {'total': total, 'active': active})
            self.assertEqual(response.json()['count'], 1)

    def test_audit_inactive_history_permissions_and_stale_update(self):
        revision = self.client.get(self.detail).json()['revision']
        deactivated = put(self.client, self.detail, payload(self.point, is_active=False), revision)
        self.assertEqual(deactivated.status_code, 200, deactivated.content)
        self.assertEqual(put(self.client, self.detail, payload(self.point, name='Xung đột'), revision).status_code, 412)
        reader = user_at('fr02-reader', [self.point], [VIEW_STOCK_ACTION])
        self.client.force_login(reader)
        result = self.client.get(BASE + 'locations/', {'status': 'inactive'}).json()
        self.assertEqual([row['id'] for row in result['results']], [self.point.pk])
        history = self.client.get(self.detail).json()['history']
        self.assertTrue(history[0]['before']['is_active'])
        self.assertFalse(history[0]['after']['is_active'])
        self.assertEqual(put(self.client, self.detail, payload(self.point)).status_code, 403)
        self.assertEqual(self.create_location(code='FR02-NO').status_code, 403)
        editor = user_at('fr02-editor', [self.point], [EDIT, VIEW])
        self.client.force_login(editor)
        self.assertEqual(put(self.client, self.detail, payload(self.point)).status_code, 403)
        reactivator = user_at('fr02-reactivator', [self.point], [STATUS, VIEW])
        self.client.force_login(reactivator)
        self.assertEqual(put(self.client, self.detail, payload(self.point)).status_code, 200)
        self.assertEqual(AuditEntry.objects.filter(target_kind='stock_location', target_id=str(self.point.pk)).count(), 2)

    def test_store_mapping_and_immutability_after_transactions(self):
        self.assertEqual(self.create_store('SHOP-C', self.central).status_code, 400)
        response = self.create_store(' SHOP-A ', self.point)
        self.assertEqual(response.status_code, 201, response.content)
        path = BASE + f"stores/{response.json()['id']}/"
        self.assertEqual(self.create_store('SHOP-DUP-MAPPING', self.point).status_code, 409)
        self.assertEqual(self.create_store(' shop-a ', self.other).status_code, 409)
        response = put(self.client, path, {'code': 'SHOP-A', 'location_id': self.other.pk, 'reason': 'Chưa từng giao dịch'})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['location']['id'], self.other.pk)
        apply_stock_change(location=self.other, lot=stock_lot(), physical_delta=Decimal('1'), actor=self.manager,
                           reason='Thử có tồn', reference='FR02')
        self.assertEqual(put(self.client, path, {'code': 'SHOP-A', 'location_id': self.point.pk, 'reason': 'Thử lại'}).status_code, 409)
        other_path = BASE + f'locations/{self.other.pk}/'
        self.assertEqual(put(self.client, other_path, payload(self.other, code='FR02-RENAMED')).status_code, 409)
        self.assertEqual(put(self.client, other_path, payload(self.other, is_active=False)).status_code, 409)
        self.assertEqual(put(self.client, self.detail, payload(self.point, is_active=False)).status_code, 200)
        self.assertEqual(self.create_store('SHOP-INACTIVE', self.point).status_code, 400)

    def test_open_documents_and_transfer_lookup(self):
        Store.objects.create(code='SHOP-A', stock_location=self.point)
        transfer = StockTransfer.objects.create(code='FR02-T', source=self.central, destination=self.point,
                                                created_by=self.manager, reason='Đang xử lý')
        blocked = put(self.client, self.detail, payload(self.point, is_active=False))
        self.assertEqual(blocked.status_code, 409, blocked.content)
        self.assertTrue(any('điều chuyển' in reason for reason in blocked.json()['reasons']))
        transfer.status = StockTransfer.Status.CANCELLED
        transfer.save(update_fields=['status'])
        count = Stocktake.objects.create(code='FR02-KK', location=self.point, created_by=self.manager, reason='Kiểm kê')
        blocked = put(self.client, self.detail, payload(self.point, is_active=False))
        self.assertTrue(any('kiểm kê' in reason for reason in blocked.json()['reasons']))
        count.status = Stocktake.Status.CANCELLED
        count.save(update_fields=['status'])
        self.assertEqual(put(self.client, self.detail, payload(self.point, is_active=False)).status_code, 200)

        action, profiles = TRANSFER_ACTIONS['create']
        buyer = user_at('fr02-transfer', [self.central, self.point], [action], next(iter(profiles)))
        self.client.force_login(buyer)
        search = self.client.get(BASE + 'locations/', {'context': 'transfer', 'q': self.point.code})
        self.assertEqual(search.status_code, 200, search.content)
        self.assertIsNone(search.json()['exact'])
        with self.assertRaisesMessage(ValidationError, 'đã ngừng hoạt động'):
            execute(actor=buyer, action='create', event_id='FR02-TRANSFER', data={
                'code': 'FR02-DENIED', 'destination': self.point.code, 'reason': 'Thử',
                'lines': [{'sku': 'FR02-SKU', 'quantity': '1'}],
            })

    def test_open_returns_proposals_and_quarantined_or_reserved_stock_block_deactivation(self):
        lot = stock_lot()
        apply_stock_change(location=self.point, lot=lot, physical_delta=Decimal('2'), reserved_delta=Decimal('1'),
                           quarantined_delta=Decimal('1'), actor=self.manager, reason='Tồn có ràng buộc', reference='FR02')
        blocked = put(self.client, self.detail, payload(self.point, is_active=False))
        self.assertIn('tồn giữ hoặc tồn cách ly', blocked.json()['detail'])
        apply_stock_change(location=self.point, lot=lot, physical_delta=Decimal('-2'), reserved_delta=Decimal('-1'),
                           quarantined_delta=Decimal('-1'), actor=self.manager, reason='Tất toán tồn', reference='FR02-CLOSE')

        sale = InventoryCommandResult.objects.create(source=SALE_SOURCE, event_id='FR02-SALE',
            operation='issue', payload_hash='a', result={'sale_ref': 'FR02-SALE', 'lines': [
                {'line_ref': '1', 'allocations': [{'lot_id': lot.pk, 'quantity': '1'}]},
            ]})
        returned = InventoryCommandResult.objects.create(source=RETURN_SOURCE, event_id='FR02-RETURN',
            operation='open', payload_hash='b', result={'sale_ref': sale.event_id, 'location_id': self.point.pk,
                                                       'lines': [{'line_ref': '1', 'quantity': '1'}]})
        blocked = put(self.client, self.detail, payload(self.point, is_active=False))
        self.assertIn('hồ sơ hàng trả', blocked.json()['detail'])
        returned.delete()

        proposal = ReplenishmentProposal.objects.create(source=self.central, product=lot.product,
                                                        created_by=self.manager, snapshot={})
        proposal.destinations.add(self.point)
        blocked = put(self.client, self.detail, payload(self.point, is_active=False))
        self.assertIn('đề xuất bổ sung', blocked.json()['detail'])
        proposal.status = ReplenishmentProposal.Status.REJECTED
        proposal.save(update_fields=['status'])
        self.assertEqual(put(self.client, self.detail, payload(self.point, is_active=False)).status_code, 200)

    def test_remapping_audit_respects_reader_scope(self):
        response = self.create_store('SHOP-A', self.point)
        path = BASE + f"stores/{response.json()['id']}/"
        response = put(self.client, path, {'code': 'SHOP-A', 'location_id': self.other.pk, 'reason': 'Chuyển ánh xạ'})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(self.client.get(path).json()['history']), 2)
        reader = user_at('fr02-new-point-reader', [self.other], [VIEW])
        self.client.force_login(reader)
        self.assertEqual(self.client.get(path).json()['history'], [])

    def test_access_command_is_idempotent_and_prevents_self_grant(self):
        admin = user_at('fr02-admin', [], [], StaffProfile.ADMINISTRATION)
        subject = user_at('fr02-subject', [], [])
        command = 'configure_location_catalog_access'
        options = {'actor': admin.username, 'user': subject.username, 'profile': StaffProfile.MANAGEMENT,
                   'action': STATUS, 'reason': 'Bàn giao danh mục', 'stdout': StringIO()}
        for operation in ('grant', 'grant', 'revoke', 'revoke'):
            call_command(command, operation, **options)
        self.assertEqual(AuditEntry.objects.filter(subject_user=subject, target_kind='staff_action_grant').count(), 2)
        self.assertFalse(StaffLocationGrant.objects.filter(user=subject).exists())
        with self.assertRaises(CommandError):
            call_command(command, 'grant', **(options | {'user': admin.username, 'profile': StaffProfile.ADMINISTRATION}))
        with self.assertRaises(CommandError):
            call_command(command, 'revoke', **(options | {'actor': subject.username}))


class ConcurrentLocationCatalogTests(TransactionTestCase):
    def test_deactivation_and_transfer_creation_cannot_both_succeed(self):
        central = StockLocation.objects.create(code='FR02-RACE-C', name='Kho trung tâm', is_central=True)
        point = StockLocation.objects.create(code='FR02-RACE-D', name='Điểm nhận')
        Store.objects.create(code='FR02-RACE-STORE', stock_location=point)
        manager = user_at('fr02-race-status', [point], [STATUS, VIEW])
        action, profiles = TRANSFER_ACTIONS['create']
        creator = user_at('fr02-race-creator', [central, point], [action], next(iter(profiles)))
        sku = stock_lot().product.sku
        barrier = Barrier(2, timeout=15)

        def deactivate():
            try:
                client = Client()
                client.force_login(manager)
                path = BASE + f'locations/{point.pk}/'
                revision = client.get(path).json()['revision']
                barrier.wait()
                return put(client, path, payload(point, is_active=False), revision).status_code
            finally:
                connection.close()

        def create():
            try:
                barrier.wait()
                execute(actor=creator, action='create', event_id='FR02-RACE-TRANSFER', data={
                    'code': 'FR02-RACE-TRANSFER', 'destination': point.code, 'reason': 'Đồng thời',
                    'lines': [{'sku': sku, 'quantity': '1'}],
                })
                return True
            except ValidationError as error:
                if 'đã ngừng hoạt động' not in str(error):
                    raise
                return False
            finally:
                connection.close()

        with ThreadPoolExecutor(2) as pool:
            state = pool.submit(deactivate)
            transfer = pool.submit(create)
            self.assertIn((state.result(), transfer.result()), [(200, False), (409, True)])
        point.refresh_from_db()
        self.assertEqual(StockTransfer.objects.filter(destination=point).exists(), point.is_active)

    def test_concurrent_store_mapping_has_single_owner(self):
        point = StockLocation.objects.create(code='FR02-MAP', name='Điểm thử')
        manager = user_at('fr02-mapper', [point], [MAP])
        barrier = Barrier(2, timeout=15)

        def create(code):
            try:
                client = Client()
                client.force_login(manager)
                barrier.wait()
                return client.post(BASE + 'stores/', {'profile': {'name': 'Cửa hàng thử'}, 'code': code, 'location_id': point.pk, 'reason': 'Đồng thời'},
                                   content_type='application/json').status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(create, ['SHOP-ONE', 'SHOP-TWO'])), [201, 409])
        self.assertEqual(Store.objects.filter(stock_location=point).count(), 1)

    def test_duplicate_codes_concurrently_create_single_point(self):
        manager = user_at('fr02-creator', [], [CREATE])
        barrier = Barrier(2, timeout=15)

        def create(code):
            try:
                client = Client()
                client.force_login(manager)
                barrier.wait()
                return client.post(BASE + 'locations/', {'code': code, 'name': 'Điểm thử', 'reason': 'Đồng thời'},
                                   content_type='application/json').status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(create, [' Race-FR02 ', 'race-fr02']))
        self.assertCountEqual(results, [201, 409])
        self.assertEqual(StockLocation.objects.filter(code__iexact='race-fr02').count(), 1)

    def test_deactivation_and_ledger_mutation_cannot_both_succeed(self):
        point = StockLocation.objects.create(code='FR02-RACE', name='Điểm thử')
        manager = user_at('fr02-status', [point], [STATUS, VIEW])
        lot = stock_lot()
        barrier = Barrier(2, timeout=15)

        def deactivate():
            close_old_connections()
            try:
                client = Client()
                client.force_login(manager)
                path = BASE + f'locations/{point.pk}/'
                revision = client.get(path).json()['revision']
                barrier.wait()
                return put(client, path, payload(point, is_active=False), revision).status_code
            finally:
                connection.close()

        def receive():
            close_old_connections()
            try:
                barrier.wait()
                apply_stock_change(location=point, lot=lot, physical_delta=Decimal('1'), reason='Đồng thời',
                                   reference='FR02-RACE', actor=manager)
                return True
            except ValidationError:
                return False
            finally:
                connection.close()

        with ThreadPoolExecutor(2) as pool:
            state = pool.submit(deactivate)
            stock = pool.submit(receive)
            self.assertIn((state.result(), stock.result()), [(200, False), (409, True)])
        point.refresh_from_db()
        self.assertEqual(StockPosition.objects.filter(location=point).exists(), point.is_active)
