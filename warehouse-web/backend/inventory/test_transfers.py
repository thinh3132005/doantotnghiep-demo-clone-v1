from decimal import Decimal
from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch
from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.contrib.auth import get_user_model
from django.utils import timezone
from access_audit.models import StaffProfile, StaffProfileGrant, StaffLocationGrant, StaffActionGrant
from . import test_qc as qc_tests
from . import test_demand_forecasts as forecast_tests
from .business_time import business_date
from .forecast_test_data import confirmed
from .ledger import apply_stock_change
from .models import ReplenishmentProposal, ReplenishmentTransferDraft, Store, StockLocation, StockLot, StockPosition, StockLedgerEntry, StockTransfer, TransferAllocation, TransferReceipt, TransferSourcePlan
from .permissions import VIEW_STOCK_ACTION
from .qc import configure_evidence, create_part, decide_part
from .replenishment_preview import configure_store_replenishment, preview_central_source
from .replenishment_proposals import CREATE, REVIEW
from .transfers import execute
from .transfer_permissions import ACTIONS
from .receiving import transfer_incoming_quantity


class TransferTests(TestCase):
    grant = staticmethod(qc_tests.QCTests.grant)
    setUpTestData = classmethod(qc_tests.QCTests.setUpTestData.__func__)
    policy, checks, evidence, tearDown = qc_tests.QCTests.policy, qc_tests.QCTests.checks, qc_tests.QCTests.evidence, qc_tests.QCTests.tearDown

    def setUp(self):
        qc_tests.QCTests.setUp(self)
        Store.objects.create(code='TR-STORE', stock_location=self.other)
        self.destination_user = get_user_model().objects.create_user(username='tr-destination')
        qc_tests.QCTests.grant(self.destination_user, StaffProfile.POINT_OPERATIONS,[ACTIONS[x][0] for x in ['view','receive']], self.other)
        for user in [self.receiver,self.manager]: StaffLocationGrant.objects.get_or_create(user=user,location=self.other)
        for user,profile,keys in [(self.receiver,StaffProfile.POINT_OPERATIONS,['view','create','dispatch']),(self.manager,StaffProfile.MANAGEMENT,['view','approve','configure','resolve'])]:
            grant=StaffProfileGrant.objects.get(user=user,profile=profile)
            for key in keys: StaffActionGrant.objects.get_or_create(profile_grant=grant,action_code=ACTIONS[key][0])
        self.policy(min_days=10)
        configure_evidence(actor=self.manager,max_file_bytes=1000,retention_days=365,business_timezone='Asia/Ho_Chi_Minh')
        for lot,qty in [(self.lot_a,'4'),(self.lot_b,'2')]:
            part=create_part(actor=self.inspector,lot_id=lot,quantity=qty); self.checks(part)
            decide_part(actor=self.inspector,part_id=part.pk,outcome='RELEASE',reason='Dữ liệu test cô lập')
        self.plan()

    def call(self, action, data, actor=None, key=None):
        users={'configure':self.manager,'create':self.receiver,'approve':self.manager,'dispatch':self.receiver,'cancel':self.receiver,'reject':self.manager,'receive':self.destination_user,'issue':self.destination_user,'resolve':self.manager}
        return execute(actor=actor or users[action],action=action,event_id=key or str(uuid4()),data=data)

    def plan(self, safety='1'):
        self.call('configure',dict(sku='QC-SKU',planned_demand='0',safety_stock=safety,effective_from=business_date().isoformat(),reason='Kế hoạch test, không phải AI'))

    def draft(self, qty='3'):
        result=self.call('create',dict(code='TR-'+str(uuid4()),destination=self.other.code,reason='Cấp cửa hàng',lines=[dict(sku='QC-SKU',quantity=qty)]))
        return StockTransfer.objects.get(pk=result['id'])

    def ship(self):
        transfer=self.draft(); self.call('approve',dict(transfer_id=transfer.pk,reason='Duyệt')); self.call('dispatch',dict(transfer_id=transfer.pk,reason='Xuất'))
        return transfer

    def receive(self, transfer, good='1', damaged='0', key=None, code=None):
        allocation=TransferAllocation.objects.filter(line__transfer=transfer).first()
        return self.call('receive',dict(transfer_id=transfer.pk,code=code or str(uuid4()),reason='Thực nhận',lines=[dict(allocation_id=allocation.pk if allocation else 0,good=good,damaged=damaged)]),key=key)

    def test_hold_ship_partial_receive_and_damage(self):
        transfer=self.draft(); self.call('approve',dict(transfer_id=transfer.pk,reason='Duyệt'))
        p=StockPosition.objects.get(lot_id=self.lot_a,location=self.central)
        self.assertEqual((p.physical,p.reserved,p.available),(4,3,1))
        self.assertEqual(transfer_incoming_quantity(location=self.other,sku='QC-SKU'),0)
        self.call('dispatch',dict(transfer_id=transfer.pk,reason='Xuất'))
        self.assertEqual(transfer_incoming_quantity(location=self.other,sku='QC-SKU'),3)
        self.receive(transfer); self.assertEqual(transfer_incoming_quantity(location=self.other,sku='QC-SKU'),2)
        self.receive(transfer,good='0',damaged='2'); transfer.refresh_from_db(); self.assertEqual(transfer.status,'REVIEW')
        p=StockPosition.objects.get(lot_id=self.lot_a,location=self.other)
        self.assertEqual((p.physical,p.quarantined,p.available),(3,2,1))
        self.call('resolve',dict(transfer_id=transfer.pk,issue_id=transfer.issues.get().pk,reason='Giữ cách ly, không giải phóng'))
        p.refresh_from_db(); transfer.refresh_from_db(); self.assertEqual((transfer.status,p.quarantined),('COMPLETED',2))

    def test_catalog_selection_requires_released_surplus_and_rechecks_at_draft_save(self):
        self.client.force_login(self.receiver)
        url = '/api/inventory/product-catalog/products/'
        params = {'context': 'transfer', 'q': self.product.sku}
        self.assertEqual(self.client.get(url, params).json()['exact']['id'], self.product.pk)
        data = dict(code='TR-CATALOG', destination=self.other.code, reason='Lập từ danh mục',
                    lines=[dict(sku=self.product.sku, catalog_product_id=self.product.pk, quantity='0.3')])
        with self.assertRaises(ValidationError):
            self.call('create', data)
        data['lines'][0]['quantity'] = '1'
        self.plan(safety='6')
        self.assertIsNone(self.client.get(url, params).json()['exact'])
        with self.assertRaisesMessage(ValidationError, 'không đủ lượng khả dụng'):
            self.call('create', data)
        self.assertFalse(StockTransfer.objects.filter(code=data['code']).exists())
        self.plan(safety='1')
        StockLocation.objects.filter(pk=self.other.pk).update(is_active=False)
        with self.assertRaisesMessage(ValidationError, 'đã ngừng hoạt động'):
            self.call('create', data)
        StockLocation.objects.filter(pk=self.other.pk).update(is_active=True)
        data['lines'][0]['catalog_product_id'] = self.product.pk + 1
        with self.assertRaisesMessage(ValidationError, 'SKU đã thay đổi'):
            self.call('create', data)
        data['lines'][0]['catalog_product_id'] = self.product.pk
        self.call('create', data)
        self.assertEqual(StockTransfer.objects.get(code=data['code']).status, StockTransfer.Status.DRAFT)

    def test_catalog_excludes_expired_unreleased_and_quarantined_stock(self):
        self.client.force_login(self.receiver)
        url = '/api/inventory/product-catalog/products/'
        params = {'context': 'transfer', 'q': self.product.sku}
        expired = business_date() - timedelta(days=1)
        StockLot.objects.filter(pk=self.lot_a).update(expires_on=expired)
        unverified = StockLot.objects.create(
            product=self.product, supplier_lot_code='UNVERIFIED-CATALOG',
            receipt_line_ref='UNVERIFIED-CATALOG', expires_on=business_date() + timedelta(days=90),
        )
        apply_stock_change(location=self.central, lot=unverified, physical_delta=Decimal(10),
                           system_actor='test', reason='Fixture', reference='NO-SOURCE-QC')
        self.assertEqual(self.client.get(url, params).json()['exact']['id'], self.product.pk)
        apply_stock_change(location=self.central, lot=StockLot.objects.get(pk=self.lot_b), quarantined_delta=Decimal(1),
                           system_actor='test', reason='Fixture', reference='SOURCE-RETURN-QC')
        self.assertIsNone(self.client.get(url, params).json()['exact'])

    def test_replenishment_source_preview_protects_stock_and_respects_scope(self):
        today = business_date()
        store = Store.objects.get(code='TR-STORE')
        configure_store_replenishment(store=store, product=self.product, effective_from=today,
                                      lead_time_days=2, safety_stock=Decimal(1), reason='Fixture')
        payload = forecast_tests.DemandForecastTests().payload()
        payload['forecast_as_of'] = today.isoformat()
        payload['forecasts'] = [{'sku_ref': self.product.sku, 'store_ref': store.code, 'quality': 'READY',
                                 'days': [{'date': (today + timedelta(days=day)).isoformat(), 'quantity': '3'}
                                          for day in range(1, 31)]}]
        confirmed(payload)
        self.call('approve', dict(transfer_id=self.draft('1').pk, reason='Giữ một đơn vị'))
        apply_stock_change(location=self.central, lot=StockLot.objects.get(pk=self.lot_a),
                           quarantined_delta=Decimal(1), system_actor='test', reason='Fixture', reference='HOLD-QC')
        unverified = StockLot.objects.create(product=self.product, supplier_lot_code='UNVERIFIED',
                                             receipt_line_ref='UNVERIFIED', expires_on=today + timedelta(days=10))
        apply_stock_change(location=self.central, lot=unverified, physical_delta=Decimal(9),
                           system_actor='test', reason='Fixture', reference='NO-QC')
        ledger_count = StockLedgerEntry.objects.count()
        positions = list(StockPosition.objects.order_by('pk').values())
        grant = StaffProfileGrant.objects.get(user=self.destination_user, profile=StaffProfile.POINT_OPERATIONS)
        StaffActionGrant.objects.create(profile_grant=grant, action_code=VIEW_STOCK_ACTION)
        self.client.force_login(self.destination_user)
        url = '/api/inventory/replenishment/preview/'
        params = {'store': store.code, 'sku': self.product.sku}
        self.assertEqual(self.client.get(url, params).json()['central_source'], {'status': 'SOURCE_UNAVAILABLE'})

        StaffLocationGrant.objects.create(user=self.destination_user, location=self.central)
        source = self.client.get(url, params).json()['central_source']
        self.assertEqual(source['status'], 'READY')
        self.assertEqual({key: Decimal(value) for key, value in source['calculation'].items()},
                         {'eligible_available': 4, 'planned_demand': 0, 'safety_stock': 1, 'protected': 1,
                          'surplus': 3, 'possible': 3, 'remaining_shortfall': 4})
        args = {'source': self.central, 'product': self.product, 'as_of': today, 'shortfall': Decimal('2.5')}
        total = preview_central_source(**args)['calculation']
        self.assertEqual((Decimal(total['possible']), Decimal(total['remaining_shortfall'])), (Decimal('2.5'), 0))
        after_expiry = preview_central_source(**(args | {'as_of': today + timedelta(days=110)}))['calculation']
        self.assertEqual(Decimal(after_expiry['eligible_available']), 0)

        TransferSourcePlan.objects.filter(pk=source['plan_id']).update(effective_until=today)
        self.assertEqual(preview_central_source(**(args | {'as_of': today + timedelta(days=1)}))['status'], 'MISSING_PLAN')
        self.assertEqual(StockLedgerEntry.objects.count(), ledger_count)
        self.assertEqual(list(StockPosition.objects.order_by('pk').values()), positions)

    def test_replenishment_allocation_ranks_visible_stores_and_spends_surplus_once(self):
        today = business_date()
        payload = forecast_tests.DemandForecastTests().payload()
        payload.update(forecast_as_of=today.isoformat(), forecasts=[])
        lot = StockLot.objects.get(pk=self.lot_a)
        for code, available, demand, visible in [
            ('TR-STORE', 1, '3.5', True), ('A-TIE', 1, '2.5', True),
            ('B-EARLY', 0, '3.75', True), ('HIDDEN', 0, '9', False), ('NO-STOCKOUT', 1, '0', True),
        ]:
            if code == 'TR-STORE':
                store = Store.objects.get(code=code)
            else:
                point = StockLocation.objects.create(code=code, name=code)
                store = Store.objects.create(code=code, stock_location=point)
                if visible:
                    StaffLocationGrant.objects.create(user=self.destination_user, location=point)
            configure_store_replenishment(store=store, product=self.product, effective_from=today,
                                          lead_time_days=1, safety_stock=Decimal(2 if code == 'NO-STOCKOUT' else 0),
                                          reason='Fixture')
            if available:
                apply_stock_change(location=store.stock_location, lot=lot, physical_delta=Decimal(available),
                                   system_actor='test', reason='Fixture', reference='DESTINATION')
            payload['forecasts'].append({
                'sku_ref': self.product.sku, 'store_ref': code, 'quality': 'READY',
                'days': [{'date': (today + timedelta(days=day)).isoformat(), 'quantity': demand}
                         for day in range(1, 31)],
            })
        confirmed(payload)
        unplanned = StockLocation.objects.create(code='UNPLANNED', name='Chưa cấu hình')
        Store.objects.create(code='UNPLANNED', stock_location=unplanned)
        StaffLocationGrant.objects.create(user=self.destination_user, location=unplanned)
        ledger_count = StockLedgerEntry.objects.count()
        grant = StaffProfileGrant.objects.get(user=self.destination_user, profile=StaffProfile.POINT_OPERATIONS)
        StaffActionGrant.objects.create(profile_grant=grant, action_code=VIEW_STOCK_ACTION)
        self.client.force_login(self.destination_user)
        url = '/api/inventory/replenishment/allocation-preview/'
        params = {'sku': self.product.sku}
        self.assertEqual(self.client.get(url, params).status_code, 403)
        StaffLocationGrant.objects.create(user=self.destination_user, location=self.central)

        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        result = response.json()
        self.assertEqual(result['status'], 'READY')
        self.assertEqual([(r['store'], r['projected_stockout'], Decimal(r['allocated']), Decimal(r['remaining_shortfall']))
                          for r in result['allocations']], [
            ('B-EARLY', today.isoformat(), 3, Decimal('0.75')),
            ('A-TIE', (today + timedelta(days=1)).isoformat(), 1, Decimal('0.5')),
            ('TR-STORE', (today + timedelta(days=1)).isoformat(), 1, Decimal('1.5')),
            ('NO-STOCKOUT', None, 0, Decimal(1)),
        ])
        self.assertEqual((Decimal(result['total_allocated']), Decimal(result['remaining_surplus'])), (5, 0))
        self.assertEqual(result['skipped'], [{'store': 'UNPLANNED', 'location': 'UNPLANNED', 'status': 'MISSING_POLICY'}])
        self.assertNotIn('HIDDEN', response.content.decode())
        self.assertEqual(self.client.post(url, params).status_code, 405)
        missing_step = type(self.product).objects.create(
            sku='NO-STEP', name='Test thiếu bước lượng', base_unit=self.product.base_unit,
        )
        self.assertEqual(self.client.get(url, {'sku': missing_step.sku}).json()['status'], 'MISSING_QUANTITY_STEP')
        TransferSourcePlan.objects.all().delete()
        self.assertEqual(self.client.get(url, params).json()['status'], 'MISSING_PLAN')
        self.assertEqual(StockLedgerEntry.objects.count(), ledger_count)

    def test_cancel_returns_hold(self):
        transfer=self.draft(); self.call('approve',dict(transfer_id=transfer.pk,reason='Duyệt')); self.call('cancel',dict(transfer_id=transfer.pk,reason='Hủy'))
        p=StockPosition.objects.get(lot_id=self.lot_a,location=self.central); self.assertEqual((p.physical,p.reserved,p.available),(4,0,4))
        with self.assertRaises(ValidationError): self.call('dispatch',dict(transfer_id=transfer.pk,reason='Không xuất'))

    def proposal_fixture(self):
        today = business_date()
        store = Store.objects.get(code='TR-STORE')
        configure_store_replenishment(store=store, product=self.product, effective_from=today,
                                      lead_time_days=2, safety_stock=Decimal(1), reason='Kiểm thử')
        payload = forecast_tests.DemandForecastTests().payload()
        payload.update(forecast_as_of=today.isoformat(), forecasts=[{
            'sku_ref': self.product.sku, 'store_ref': store.code, 'quality': 'READY',
            'days': [{'date': (today + timedelta(days=day)).isoformat(), 'quantity': '3'}
                     for day in range(1, 31)],
        }])
        confirmed(payload)
        operations = StaffProfileGrant.objects.get(user=self.receiver, profile=StaffProfile.POINT_OPERATIONS)
        management = StaffProfileGrant.objects.get(user=self.manager, profile=StaffProfile.MANAGEMENT)
        for grant, actions in [(operations, [CREATE, VIEW_STOCK_ACTION]), (management, [REVIEW, VIEW_STOCK_ACTION])]:
            for action in actions:
                StaffActionGrant.objects.get_or_create(profile_grant=grant, action_code=action)

    proposal_url = '/api/inventory/replenishment/proposals/'

    def proposal_request(self, actor, action, data, event=None):
        self.client.force_login(actor)
        return self.client.post(self.proposal_url, {'action': action, 'data': data, 'event_id': event or str(uuid4())},
                                content_type='application/json')

    def test_expired_forecast_cannot_start_transfer_but_replay_is_read_only(self):
        self.proposal_fixture()
        item = self.proposal_request(self.receiver, 'create', {'sku': self.product.sku}).json()['id']
        decision = {'id': item, 'reason': 'Review', 'quantities': {'TR-STORE': '3'}}
        self.assertEqual(self.proposal_request(self.manager, 'accept', decision).status_code, 200)
        data = {'id': item, 'destination': self.other.code}
        late = business_date() + timedelta(days=30)
        with patch('inventory.replenishment_proposals.business_date', return_value=late):
            self.assertEqual(self.proposal_request(self.receiver, 'draft', data).status_code, 400)
            self.assertFalse(StockTransfer.objects.exists())
        response = self.proposal_request(self.receiver, 'draft', data, 'one')
        self.assertEqual(response.status_code, 200)
        with patch('inventory.replenishment_proposals.business_date', return_value=late):
            self.assertEqual(self.proposal_request(self.receiver, 'draft', data, 'one').json(), response.json())
            self.assertEqual(StockTransfer.objects.count(), 1)

    def test_proposal_separates_review_from_draft_and_replays_safely(self):
        self.proposal_fixture()
        ledger = StockLedgerEntry.objects.count()
        create = {'sku': self.product.sku}
        first = self.proposal_request(self.receiver, 'create', create, 'CREATE')
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(self.proposal_request(self.receiver, 'create', create, 'CREATE').json(), first.json())
        item = ReplenishmentProposal.objects.get(pk=first.json()['id'])
        self.assertEqual(Decimal(item.snapshot['allocations'][0]['allocated']), 5)
        self.assertEqual(item.snapshot['basis'][0]['forecast']['quality'], 'READY')
        decision = {'id': item.pk, 'reason': 'Giảm theo nhu cầu đã kiểm tra', 'quantities': {'TR-STORE': '3'}}
        self.assertEqual(self.proposal_request(self.receiver, 'accept', decision).status_code, 403)
        changed = decision | {'quantities': {'TR-STORE': '5.5'}}
        self.assertEqual(self.proposal_request(self.manager, 'accept', changed).status_code, 400)
        increased = decision | {'quantities': {'TR-STORE': '6'}}
        self.assertEqual(self.proposal_request(self.manager, 'accept', increased).status_code, 400)
        approved = self.proposal_request(self.manager, 'accept', decision, 'APPROVE')
        self.assertEqual(approved.status_code, 200, approved.content)
        self.assertEqual(self.proposal_request(self.manager, 'accept', decision, 'APPROVE').json(), approved.json())
        details = self.client.get(self.proposal_url, {'id': item.pk}).json()
        self.assertEqual(Decimal(details['remaining']['TR-STORE']), 4)
        self.assertFalse(StockTransfer.objects.exists())
        draft = {'id': item.pk, 'destination': self.other.code}
        self.assertEqual(self.proposal_request(self.manager, 'draft', draft).status_code, 403)
        result = self.proposal_request(self.receiver, 'draft', draft)
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(self.proposal_request(self.receiver, 'draft', draft).json(), result.json())
        transfer = StockTransfer.objects.get(pk=result.json()['transfer_id'])
        self.assertEqual((transfer.status, transfer.lines.get().quantity), ('DRAFT', Decimal(3)))
        self.assertEqual(ReplenishmentTransferDraft.objects.count(), 1)
        self.assertEqual(StockLedgerEntry.objects.count(), ledger)
        StaffLocationGrant.objects.filter(user=self.manager, location=self.other).delete()
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(self.proposal_url, {'id': item.pk}).status_code, 404)
        self.assertEqual(self.client.get(self.proposal_url).json()['results'], [])

    def test_proposal_blocks_stale_acceptance_and_preserves_original_revision(self):
        self.proposal_fixture()
        first = self.proposal_request(self.receiver, 'create', {'sku': self.product.sku}).json()
        lot = StockLot.objects.get(pk=self.lot_a)
        apply_stock_change(location=self.other, lot=lot, physical_delta=Decimal(4),
                           system_actor='test', reason='Fixture', reference='NEW-DEST-STOCK')
        review = {'id': first['id'], 'reason': 'Duyệt theo căn cứ'}
        blocked = self.proposal_request(self.manager, 'accept', review)
        self.assertEqual(blocked.status_code, 409, blocked.content)
        self.assertIn('Thứ tự ưu tiên hoặc hạn mức phân bổ', blocked.json()['changes'])
        refreshed = self.proposal_request(self.receiver, 'refresh', first, 'REFRESH')
        self.assertEqual(refreshed.status_code, 200, refreshed.content)
        self.assertEqual(self.proposal_request(self.receiver, 'refresh', first, 'REFRESH').json(), refreshed.json())
        old = ReplenishmentProposal.objects.get(pk=first['id'])
        newer = ReplenishmentProposal.objects.get(pk=refreshed.json()['id'])
        self.assertEqual((old.status, newer.previous_id, newer.status), ('SUPERSEDED', old.pk, 'PENDING'))
        self.assertEqual(Decimal(old.snapshot['allocations'][0]['allocated']), 5)
        self.assertEqual(Decimal(newer.snapshot['allocations'][0]['allocated']), 3)
        self.assertEqual(self.proposal_request(self.manager, 'accept', review | {'id': newer.pk}).status_code, 200)
        apply_stock_change(location=self.central, lot=lot, physical_delta=Decimal(-3),
                           system_actor='test', reason='Fixture', reference='SOURCE-CONSUMED')
        without_source = self.proposal_request(self.receiver, 'draft', {'id': newer.pk, 'destination': self.other.code})
        self.assertEqual(without_source.status_code, 409, without_source.content)
        self.assertFalse(StockTransfer.objects.exists())
        rejectable = self.proposal_request(self.receiver, 'create', {'sku': self.product.sku}).json()
        apply_stock_change(location=self.other, lot=lot, physical_delta=Decimal(1),
                           system_actor='test', reason='Fixture', reference='MORE-DEST-STOCK')
        rejected = self.proposal_request(self.manager, 'reject', rejectable | {'reason': 'Nhu cầu đã đổi'})
        self.assertEqual(rejected.status_code, 200, rejected.content)
        self.assertEqual(ReplenishmentProposal.objects.get(pk=rejectable['id']).status, 'REJECTED')

    def test_proposal_keeps_original_scope_when_skipped_store_moves(self):
        self.proposal_fixture()
        old = StockLocation.objects.create(code='SCOPE-OLD', name='Điểm trước đây')
        new = StockLocation.objects.create(code='SCOPE-NEW', name='Điểm mới')
        store = Store.objects.create(code='SCOPE-STORE', stock_location=old)
        StaffLocationGrant.objects.create(user=self.receiver, location=old)
        result = self.proposal_request(self.receiver, 'create', {'sku': self.product.sku})
        self.assertEqual(result.status_code, 200, result.content)
        item = ReplenishmentProposal.objects.get(pk=result.json()['id'])
        self.assertIn(old.pk, item.destinations.values_list('pk', flat=True))
        self.assertEqual(item.snapshot['skipped'][0]['status'], 'MISSING_POLICY')

        store.stock_location = new
        store.save(update_fields=['stock_location'])
        StaffLocationGrant.objects.filter(location=old).delete()
        StaffLocationGrant.objects.create(user=self.manager, location=new)
        with self.assertRaises(ProtectedError):
            old.delete()
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(self.proposal_url, {'id': item.pk}).status_code, 404)
        self.assertEqual(self.client.get(self.proposal_url).json()['results'], [])
        self.assertEqual(self.proposal_request(self.manager, 'accept', {'id': item.pk, 'reason': 'Kiểm thử'}).status_code, 403)

    def test_missing_and_changed_plan_block_without_partial_writes(self):
        TransferSourcePlan.objects.all().delete(); transfer=self.draft(); count=StockLedgerEntry.objects.count()
        with self.assertRaises(ValidationError): self.call('approve',dict(transfer_id=transfer.pk,reason='Thiếu kế hoạch'))
        self.assertEqual(StockLedgerEntry.objects.count(),count); self.assertFalse(TransferAllocation.objects.exists())
        self.plan(); self.call('approve',dict(transfer_id=transfer.pk,reason='Duyệt')); self.plan(safety='4')
        with self.assertRaises(ValidationError): self.call('dispatch',dict(transfer_id=transfer.pk,reason='Cấu hình mới chặn'))
        transfer.refresh_from_db(); self.assertEqual(transfer.status,'APPROVED')

    def test_permissions_and_no_self_approval(self):
        transfer=self.draft(); grant,_=StaffProfileGrant.objects.get_or_create(user=self.receiver,profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=grant,action_code=ACTIONS['approve'][0])
        with self.assertRaises(ValidationError): self.call('approve',dict(transfer_id=transfer.pk,reason='Tự duyệt'),actor=self.receiver)
        with self.assertRaises(PermissionError): self.call('dispatch',dict(transfer_id=transfer.pk,reason='Sai điểm'),actor=self.destination_user)
        StaffLocationGrant.objects.filter(user=self.manager,location=self.other).delete()
        with self.assertRaises(PermissionError): self.call('approve',dict(transfer_id=transfer.pk,reason='Thiếu phạm vi'))
        self.client.force_login(self.outsider); self.assertEqual(self.client.get('/api/inventory/transfers/').status_code,403)
        self.client.force_login(self.destination_user); self.assertEqual(self.client.get('/api/inventory/transfers/?location='+self.central.code).status_code,403)

    def test_receive_replay_conflict_and_over_receipt(self):
        transfer=self.ship(); key=str(uuid4()); self.receive(transfer,key=key,code='RETRY'); count=StockLedgerEntry.objects.count()
        self.receive(transfer,key=key,code='RETRY'); self.assertEqual(StockLedgerEntry.objects.count(),count); self.assertEqual(TransferReceipt.objects.count(),1)
        with self.assertRaises(ValidationError): self.receive(transfer,good='2',key=key,code='RETRY')
        with self.assertRaises(ValidationError): self.receive(transfer,good='3')
        with self.assertRaises(ValidationError): self.call('cancel',dict(transfer_id=transfer.pk,reason='Đã xuất'))

    def test_shortage_closure_does_not_adjust_stock(self):
        transfer=self.ship(); self.receive(transfer); a=TransferAllocation.objects.filter(line__transfer=transfer).first()
        item=self.call('issue',dict(transfer_id=transfer.pk,kind='SHORTAGE',allocation_id=a.pk,quantity='2',holding_location='Đối soát chuyến',reason='Không giao tiếp'))
        count=StockLedgerEntry.objects.count(); self.call('resolve',dict(transfer_id=transfer.pk,issue_id=item['id'],reason='Xác nhận kết thúc thiếu có căn cứ'))
        self.assertEqual(StockLedgerEntry.objects.count(),count); self.assertEqual(transfer_incoming_quantity(location=self.other,sku='QC-SKU'),0)
        transfer.refresh_from_db(); self.assertEqual(transfer.status,'CLOSED')

    def test_excess_wrong_sku_off_stock_and_separate_resolver(self):
        transfer=self.ship(); count=StockLedgerEntry.objects.count()
        for kind in ['EXCESS','WRONG_SKU']: self.call('issue',dict(transfer_id=transfer.pk,kind=kind,quantity='2',observed_sku='UNKNOWN',quantity_unit='thùng',holding_location='Kệ giữ riêng',reason='Ngoài phiếu'))
        self.assertEqual(StockLedgerEntry.objects.count(),count)
        grant,_=StaffProfileGrant.objects.get_or_create(user=self.destination_user,profile=StaffProfile.MANAGEMENT); StaffActionGrant.objects.create(profile_grant=grant,action_code=ACTIONS['resolve'][0]); StaffLocationGrant.objects.create(user=self.destination_user,location=self.central)
        with self.assertRaises(ValidationError): self.call('resolve',dict(transfer_id=transfer.pk,issue_id=transfer.issues.first().pk,reason='Tự duyệt'),actor=self.destination_user)

    def test_expired_hold_blocks_dispatch_and_expired_receipt_is_quarantined(self):
        transfer=self.draft(); self.call('approve',dict(transfer_id=transfer.pk,reason='Duyệt')); expiry=TransferAllocation.objects.filter(line__transfer=transfer).first().lot.expires_on
        with patch('inventory.transfers.business_date',return_value=expiry+timedelta(days=1)):
            with self.assertRaises(ValidationError): self.call('dispatch',dict(transfer_id=transfer.pk,reason='Quá hạn'))
        self.call('dispatch',dict(transfer_id=transfer.pk,reason='Hợp lệ'))
        with patch('inventory.transfers.business_date',return_value=expiry+timedelta(days=1)): self.receive(transfer,good='3')
        p=StockPosition.objects.get(location=self.other,lot_id=self.lot_a); self.assertEqual((p.physical,p.quarantined,p.available),(3,3,0))

    def test_bad_step_and_ledger_failure_rollback(self):
        with self.assertRaises(ValidationError): self.draft('1.0000001')
        self.assertFalse(StockTransfer.objects.exists()); transfer=self.draft()
        with patch('inventory.transfers.apply_stock_change',side_effect=RuntimeError('Failure')):
            with self.assertRaises(RuntimeError): self.call('approve',dict(transfer_id=transfer.pk,reason='Lỗi'))
        self.assertFalse(TransferAllocation.objects.exists()); self.assertEqual(StockPosition.objects.get(lot_id=self.lot_a,location=self.central).reserved,0)

    def test_api_scope_and_receiving_before_dispatch(self):
        transfer=self.draft()
        with self.assertRaises(ValidationError): self.receive(transfer)
        self.call('approve',dict(transfer_id=transfer.pk,reason='Có snapshot nguồn trước khi kiểm tra quyền xem'))
        self.client.force_login(self.destination_user); response=self.client.get('/api/inventory/transfers/?id='+str(transfer.pk)); self.assertEqual(response.status_code,200); self.assertIsNone(response.json()['transfer']['protection_snapshot'])
        self.assertEqual(self.client.get('/api/inventory/transfers/?page=0').status_code,400)
        self.client.force_login(self.outsider); self.assertEqual(self.client.get('/api/inventory/transfers/?id='+str(transfer.pk)).status_code,403)

    def test_fefo_and_multiline_failure_keep_other_stock_untouched(self):
        from .models import StockLot
        from sales.models import Product
        StockLot.objects.filter(pk=self.lot_b).update(expires_on=timezone.localdate()+timedelta(days=20))
        transfer=self.draft('1'); self.call('approve',dict(transfer_id=transfer.pk,reason='FEFO'))
        self.assertEqual(TransferAllocation.objects.get(line__transfer=transfer).lot_id,self.lot_b)
        self.call('cancel',dict(transfer_id=transfer.pk,reason='Dừng test FEFO'))
        Product.objects.create(sku='NO-STOCK',name='Không có tồn',base_unit=self.product.base_unit,quantity_step=Decimal('1'))
        result=self.call('create',dict(code='MULTI',destination=self.other.code,reason='Toàn phiếu',lines=[dict(sku='QC-SKU',quantity='1'),dict(sku='NO-STOCK',quantity='1')]))
        count=StockLedgerEntry.objects.count()
        with self.assertRaises(ValidationError): self.call('approve',dict(transfer_id=result['id'],reason='Thiếu một SKU'))
        self.assertEqual(StockLedgerEntry.objects.count(),count)
        self.assertFalse(TransferAllocation.objects.filter(line__transfer_id=result['id']).exists())
        self.assertEqual(sum(StockPosition.objects.filter(location=self.central).values_list('reserved',flat=True)),0)

    def test_only_qc_released_available_stock_can_be_allocated(self):
        p=StockPosition.objects.get(location=self.central,lot_id=self.lot_a)
        from .ledger import apply_stock_change
        apply_stock_change(location=self.central,lot=p.lot,quarantined_delta=Decimal('4'),actor=self.inspector,reason='Cách ly test',reference='TEST-HOLD')
        transfer=self.draft('3')
        with self.assertRaises(ValidationError): self.call('approve',dict(transfer_id=transfer.pk,reason='Không lấy cách ly'))
        self.assertFalse(TransferAllocation.objects.exists())


    def test_bad_second_receipt_line_rolls_back_first_and_does_not_leak_source_plan(self):
        transfer=self.draft('5'); self.call('approve',dict(transfer_id=transfer.pk,reason='Duyệt hai lô')); self.call('dispatch',dict(transfer_id=transfer.pk,reason='Xuất hai lô'))
        allocations=list(TransferAllocation.objects.filter(line__transfer=transfer).order_by('pk'))
        self.assertEqual(len(allocations),2)
        count=StockLedgerEntry.objects.count()
        with self.assertRaises(ValidationError):
            self.call('receive',dict(transfer_id=transfer.pk,code='BAD-SECOND',reason='Rollback toàn đợt',lines=[dict(allocation_id=allocations[0].pk,good='1',damaged='0'),dict(allocation_id=allocations[1].pk,good='2',damaged='0')]))
        self.assertFalse(TransferReceipt.objects.exists()); self.assertEqual(StockLedgerEntry.objects.count(),count)
        self.assertFalse(StockPosition.objects.filter(location=self.other).exists())
        self.client.force_login(self.destination_user)
        self.assertEqual(self.client.get('/api/inventory/transfers/').json()['plans'],[])


    def test_document_pagination_filters_scope_without_stock_writes(self):
        from .models import StockLocation, TransferLine
        hidden = StockLocation.objects.create(code='TR-HIDDEN', name='Ngoài phạm vi')
        Store.objects.create(code='TR-HIDDEN-STORE', stock_location=hidden)
        rows = StockTransfer.objects.bulk_create([
            StockTransfer(code=f'PAGE-{index:02}', source=self.central, destination=self.other,
                          created_by=self.receiver, reason='Kiểm tra phân trang cô lập')
            for index in range(21)
        ])
        StockTransfer.objects.create(code='PAGE-HIDDEN', source=self.central, destination=hidden,
                                     created_by=self.receiver, reason='Ngoài phạm vi xem')
        TransferLine.objects.create(transfer=rows[0], product_id=self.product.pk, quantity=Decimal('1'))
        before = list(StockPosition.objects.order_by('pk').values('id','physical','reserved','quarantined'))
        ledger_count = StockLedgerEntry.objects.count()
        self.client.force_login(self.destination_user)
        first = self.client.get('/api/inventory/transfers/?page=1').json()
        second = self.client.get('/api/inventory/transfers/?page=2').json()
        self.assertEqual((first['count'], first['pages'], len(first['results']), len(second['results'])), (21, 2, 20, 1))
        ids = [row['id'] for row in first['results'] + second['results']]
        self.assertEqual(len(set(ids)), 21)
        self.assertEqual(set(ids), {row.pk for row in rows})
        filtered = self.client.get('/api/inventory/transfers/?q=QC-SKU&status=DRAFT&location=' + self.other.code).json()
        self.assertEqual(filtered['count'], 1)
        self.assertEqual(filtered['results'][0]['id'], rows[0].pk)
        self.assertEqual(self.client.get('/api/inventory/transfers/?page=3').status_code, 400)
        self.assertEqual(self.client.get('/api/inventory/transfers/?location=' + hidden.code).status_code, 403)
        self.assertEqual(before, list(StockPosition.objects.order_by('pk').values('id','physical','reserved','quarantined')))
        self.assertEqual(StockLedgerEntry.objects.count(), ledger_count)


from django.test import TransactionTestCase
from django.db import connections
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


class TransferConcurrencyTests(TransactionTestCase):
    reset_sequences = True
    grant = staticmethod(qc_tests.QCTests.grant)
    policy, checks, evidence, tearDown = TransferTests.policy, TransferTests.checks, TransferTests.evidence, TransferTests.tearDown
    call, plan, draft, ship, receive = TransferTests.call, TransferTests.plan, TransferTests.draft, TransferTests.ship, TransferTests.receive

    def setUp(self):
        qc_tests.QCTests.setUpTestData.__func__(type(self))
        TransferTests.setUp(self)

    def parallel(self, action, payloads, actor_id):
        barrier=Barrier(2)
        def attempt(data):
            try:
                actor=get_user_model().objects.get(pk=actor_id)
                barrier.wait(timeout=10)
                execute(actor=actor,action=action,event_id=str(uuid4()),data=data)
                return 'ok'
            except ValidationError:
                return 'blocked'
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            return sorted(pool.map(attempt,payloads))

    def test_competing_approvals_and_receipts_never_over_allocate(self):
        first,second=self.draft('4'),self.draft('4')
        result=self.parallel('approve',[dict(transfer_id=first.pk,reason='A'),dict(transfer_id=second.pk,reason='B')],self.manager.pk)
        self.assertEqual(result,['blocked','ok'])
        winner=StockTransfer.objects.get(status='APPROVED')
        self.assertEqual(sum(StockPosition.objects.filter(location=self.central).values_list('reserved',flat=True)),4)
        self.call('cancel',dict(transfer_id=winner.pk,reason='Kết thúc tình huống'))
        transfer=self.ship(); a=TransferAllocation.objects.get(line__transfer=transfer)
        result=self.parallel('receive',[dict(transfer_id=transfer.pk,code='R-A',reason='A',lines=[dict(allocation_id=a.pk,good='2',damaged='0')]),dict(transfer_id=transfer.pk,code='R-B',reason='B',lines=[dict(allocation_id=a.pk,good='2',damaged='0')])],self.destination_user.pk)
        self.assertEqual(result,['blocked','ok'])
        a.refresh_from_db(); self.assertEqual(a.received,2)
        self.assertEqual(StockPosition.objects.get(location=self.other,lot_id=a.lot_id).physical,2)
    def test_transfer_only_session_and_configuration_does_not_grant_document_read(self):
        transfer=self.draft()
        self.client.force_login(self.destination_user)
        session=self.client.get('/api/admin/session/').json()
        self.assertTrue(session['transfer_access']); self.assertIn('warehouse',session['areas'])
        grant=StaffProfileGrant.objects.get(user=self.manager,profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.filter(profile_grant=grant,action_code=ACTIONS['view'][0]).delete()
        self.client.force_login(self.manager)
        result=self.client.get('/api/inventory/transfers/').json()
        self.assertEqual(result['count'],0)
        self.assertEqual(self.client.get('/api/inventory/transfers/?id='+str(transfer.pk)).status_code,403)
