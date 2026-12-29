from decimal import Decimal
from datetime import datetime, timezone
from unittest.mock import patch
from .business_time import business_date
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.test import TestCase, TransactionTestCase
from django.db import connections
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from access_audit.models import StaffProfile, StaffActionGrant, StaffProfileGrant, StaffLocationGrant, AuditEntry
from . import test_qc as fixtures
from .models import StockPosition, StockLedgerEntry, Stocktake, StocktakeLine, StocktakeObservation
from .ledger import apply_stock_change
from .stocktaking import execute
from .stocktake_permissions import ACTIONS


class StocktakingTests(TestCase):
    @staticmethod
    def grant(user,profile,actions,location):
        grant,_=StaffProfileGrant.objects.get_or_create(user=user,profile=profile)
        StaffLocationGrant.objects.get_or_create(user=user,location=location)
        for action in actions:StaffActionGrant.objects.get_or_create(profile_grant=grant,action_code=action)
    setUpTestData=classmethod(fixtures.QCTests.setUpTestData.__func__)
    tearDown=fixtures.QCTests.tearDown

    def setUp(self):
        fixtures.QCTests.setUp(self)
        self.grant(self.receiver,StaffProfile.POINT_OPERATIONS,[ACTIONS[a][0] for a in ['view','create','count']],self.central)
        self.grant(self.manager,StaffProfile.MANAGEMENT,[ACTIONS[a][0] for a in ['view','approve']],self.central)
        for position in StockPosition.objects.filter(location=self.central):
            if position.quarantined:apply_stock_change(location=self.central,lot=position.lot,quarantined_delta=-position.quarantined,actor=self.inspector,reason='Fixture kiểm kê',reference='COUNT-FIXTURE')

    def call(self,action,data,actor=None,key=None):
        return execute(actor=actor or (self.manager if action in ['approve','reject'] else self.receiver),action=action,event_id=key or str(uuid4()),data=data)

    def draft(self,lots=None):
        result=self.call('create',{'location':self.central.code,'lot_ids':lots or [self.lot_a],'reason':'Đếm fixture'})
        return Stocktake.objects.get(pk=result['id'])

    def test_number_replay_vietnam_midnight_cancel_and_old_codes(self):
        payload = dict(location=self.central.code, lot_ids=[self.lot_a], reason='  Đếm thực tế  ')
        with patch('inventory.business_time.timezone.now', return_value=datetime(2026,12,27,16,59,tzinfo=timezone.utc)):
            one = self.call('create',payload,key='first')
            self.assertEqual(one['code'],'KK-20261227-001')
            self.assertEqual(Stocktake.objects.get(pk=one['id']).reason,'Đếm thực tế')
            self.call('cancel',dict(stocktake_id=one['id'], reason='Hủy thử'))
            self.assertEqual(self.call('create',payload)['code'],'KK-20261227-002')
        with patch('inventory.business_time.timezone.now', return_value=datetime(2026,12,27,17,0,tzinfo=timezone.utc)):
            self.assertEqual(self.call('create',payload,key='first'),one)
            with self.assertRaises(ValidationError):
                self.call('create',payload|{'reason':'Khác'},key='first')
            self.assertEqual(self.call('create',payload)['code'],'KK-20261228-001')
            for code in ['kk-20261228-999','KK-20261228-MANUAL','KK-20261229-1234']:
                Stocktake.objects.create(location=self.other,code=code,reason='Cũ',created_by=self.receiver)
            self.assertEqual(self.call('create',payload)['code'],'KK-20261228-1000')
            self.assertEqual(self.call('create',payload)['code'],'KK-20261228-1001')

    def test_invalid_or_rolled_back_does_not_consume_number(self):
        data = dict(location=self.central.code,lot_ids=[self.lot_a],reason='Đếm')
        for bad in [dict(reason='  '), dict(reason=None),dict(code='KK-20261228-098'),dict(lot_ids=[])]:
            with self.assertRaises(ValidationError):
                self.call('create',data|bad,key='issue')
        with patch('inventory.stocktaking.audit',side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.call('create',data,key='issue')
        self.assertFalse(Stocktake.objects.exists())
        saved=self.call('create',data,key='issue')
        self.assertEqual(saved['code'],business_date().strftime('KK-%Y%m%d-001'))
        self.assertEqual(StocktakeLine.objects.filter(stocktake_id=saved['id']).count(),1)

    def count(self,item,quantity='3',verified=False,resnapshot=False):
        return self.call('count',{'stocktake_id':item.pk,'lines':[{'line_id':item.lines.first().pk,'counted':quantity,'reason':'Căn cứ kiểm đếm test','surplus_verified':verified,'resnapshot':resnapshot}]})

    def submit(self,item):return self.call('submit',{'stocktake_id':item.pk,'reason':'Gửi kiểm kê'})
    def approve(self,item,**kwargs):return self.call('approve',{'stocktake_id':item.pk,'reason':'Đã đối chiếu'},**kwargs)

    def test_shortage_only_applies_at_approval_and_once(self):
        item=self.draft();p=StockPosition.objects.get(location=self.central,lot_id=self.lot_a);before=p.physical
        count=StockLedgerEntry.objects.count();self.count(item);self.submit(item)
        p.refresh_from_db();self.assertEqual(p.physical,before);self.assertEqual(StockLedgerEntry.objects.count(),count)
        key=str(uuid4());result=self.approve(item,key=key);self.assertEqual(result,self.approve(item,key=key))
        p.refresh_from_db();self.assertEqual((p.physical,p.quarantined),(3,0));self.assertEqual(StockLedgerEntry.objects.count(),count+1)
        decision=AuditEntry.objects.get(action='inventory.stocktake.decided',target_id=str(item.pk))
        self.assertEqual((decision.requester_id,decision.decision_maker_id),(self.receiver.pk,self.manager.pk))
        with self.assertRaises(ValidationError):self.approve(item)

    def test_surplus_requires_verification_and_stays_quarantined(self):
        item=self.draft();self.count(item,'6');self.submit(item)
        with self.assertRaises(ValidationError):self.approve(item)
        self.call('reopen',{'stocktake_id':item.pk,'reason':'Xác minh lại'});self.count(item,'6',True);self.submit(item);self.approve(item)
        p=StockPosition.objects.get(location=self.central,lot_id=self.lot_a);self.assertEqual((p.physical,p.quarantined,p.available),(6,2,4))

    def test_blank_not_zero_and_zero_is_explicit_valid_count(self):
        item=self.draft()
        with self.assertRaises(ValidationError):self.submit(item)
        with self.assertRaises(ValidationError):self.count(item,'')
        self.count(item,'0');self.submit(item);self.approve(item)
        self.assertEqual(StockPosition.objects.get(location=self.central,lot_id=self.lot_a).physical,0)

    def test_stock_movement_blocks_approval_even_if_balance_returns(self):
        item=self.draft();self.count(item);self.submit(item)
        p=StockPosition.objects.get(location=self.central,lot_id=self.lot_a)
        for change in [Decimal('1'),Decimal('-1')]:apply_stock_change(location=self.central,lot=p.lot,reserved_delta=change,actor=self.receiver,reason='Giữ rồi giải phóng',reference='ORDER-TEST')
        with self.assertRaises(ValidationError):self.approve(item)
        self.call('reopen',{'stocktake_id':item.pk,'reason':'Đếm lại sau giao dịch'});self.count(item,'3',resnapshot=True);self.submit(item);self.approve(item)
        self.assertEqual(item.lines.get().snapshot_reserved,0)

    def test_new_hold_or_quarantine_cannot_be_reduced_by_shortage(self):
        for kind in ['reserved_delta','quarantined_delta']:
            p=StockPosition.objects.get(location=self.central,lot_id=self.lot_a)
            apply_stock_change(location=self.central,lot=p.lot,actor=self.receiver,reason='Fixture bảo vệ',reference='PROTECT',**{kind:Decimal('2')})
            item=self.draft();self.count(item,'1');self.submit(item)
            with self.assertRaises(ValidationError):self.approve(item)
            p.refresh_from_db();self.assertEqual(p.physical,4)
            apply_stock_change(location=self.central,lot=p.lot,actor=self.receiver,reason='Hoàn fixture',reference='PROTECT-END',**{kind:Decimal('-2')})

    def test_multi_line_approval_and_count_errors_rollback_all(self):
        item=self.draft([self.lot_a,self.lot_b]);first,second=list(item.lines.order_by('pk'))
        rows=[{'line_id':first.pk,'counted':'3','reason':'Đếm 1'},{'line_id':second.pk,'counted':'bad','reason':'Đếm 2'}]
        with self.assertRaises(ValidationError):self.call('count',{'stocktake_id':item.pk,'lines':rows})
        self.assertFalse(item.lines.filter(counted__isnull=False).exists())
        rows[1]['counted']='3';self.call('count',{'stocktake_id':item.pk,'lines':rows});self.submit(item)
        count=StockLedgerEntry.objects.count()
        with self.assertRaises(ValidationError):self.approve(item)
        self.assertEqual(StockLedgerEntry.objects.count(),count);self.assertEqual(StockPosition.objects.get(location=self.central,lot_id=self.lot_a).physical,4)

    def test_multi_line_mixed_adjustment_is_atomic_and_replay_safe(self):
        item=self.draft([self.lot_a,self.lot_b])
        lines={line.lot_id:line for line in item.lines.all()}
        rows=[{'line_id':lines[self.lot_a].pk,'counted':'3','reason':'Thiếu 1'},
              {'line_id':lines[self.lot_b].pk,'counted':'4','reason':'Thừa 2 đã xác minh','surplus_verified':True}]
        self.call('count',{'stocktake_id':item.pk,'lines':rows});self.submit(item)
        before=StockLedgerEntry.objects.count();key=str(uuid4())
        result=self.approve(item,key=key)
        self.assertEqual(result,self.approve(item,key=key))
        positions={p.lot_id:p for p in StockPosition.objects.filter(location=self.central)}
        self.assertEqual((positions[self.lot_a].physical,positions[self.lot_a].available),(3,3))
        self.assertEqual((positions[self.lot_b].physical,positions[self.lot_b].quarantined,positions[self.lot_b].available),(4,2,2))
        entries=StockLedgerEntry.objects.filter(reference='STOCKTAKE:'+str(item.pk))
        self.assertEqual(StockLedgerEntry.objects.count(),before+2)
        self.assertEqual(set(entries.values_list('lot_id','physical_delta','reserved_delta','quarantined_delta')),
                         {(self.lot_a,Decimal('-1'),Decimal('0'),Decimal('0')),
                          (self.lot_b,Decimal('2'),Decimal('0'),Decimal('2'))})
        self.assertEqual(AuditEntry.objects.filter(action='inventory.stocktake.decided',target_id=str(item.pk)).count(),1)

    def test_recount_only_refreshes_selected_line_snapshot(self):
        item=self.draft([self.lot_a,self.lot_b])
        first,second=list(item.lines.order_by('pk'))
        self.call('count',{'stocktake_id':item.pk,'lines':[
            {'line_id':first.pk,'counted':str(first.snapshot_physical),'reason':'Đếm lần đầu'},
            {'line_id':second.pk,'counted':str(second.snapshot_physical),'reason':'Đếm lần đầu'}]})
        self.submit(item)
        old_second=(second.snapshot_at,second.snapshot_ledger_id,second.snapshot_physical)
        for change in [Decimal('1'),Decimal('-1')]:
            apply_stock_change(location=self.central,lot=first.lot,reserved_delta=change,actor=self.receiver,reason='Giao dịch sau đếm',reference='COUNT-RECHECK')
        with self.assertRaises(ValidationError):self.approve(item)
        self.call('reopen',{'stocktake_id':item.pk,'reason':'Đếm lại lô phát sinh giao dịch'})
        self.call('count',{'stocktake_id':item.pk,'lines':[{'line_id':first.pk,'counted':str(first.snapshot_physical),'reason':'Đã đếm lại','resnapshot':True}]})
        first.refresh_from_db();second.refresh_from_db()
        self.assertEqual((second.snapshot_at,second.snapshot_ledger_id,second.snapshot_physical),old_second)
        self.assertGreater(first.snapshot_ledger_id,second.snapshot_ledger_id)
        before=StockLedgerEntry.objects.count();self.submit(item);self.approve(item)
        self.assertEqual(StockLedgerEntry.objects.count(),before)
        self.assertEqual(item.lines.filter(counted__isnull=False).count(),2)

    def test_creator_or_counter_cannot_decide(self):
        item=self.draft();self.count(item);self.submit(item)
        self.grant(self.receiver,StaffProfile.MANAGEMENT,[ACTIONS['approve'][0]],self.central)
        with self.assertRaises(PermissionError):self.approve(item,actor=self.receiver)
        self.call('reopen',{'stocktake_id':item.pk,'reason':'Đếm lại'})
        self.grant(self.manager,StaffProfile.POINT_OPERATIONS,[ACTIONS['count'][0]],self.central)
        self.call('count',{'stocktake_id':item.pk,'lines':[{'line_id':item.lines.get().pk,'counted':'3','reason':'Quản lý tham gia đếm'}]},actor=self.manager)
        self.submit(item)
        with self.assertRaises(PermissionError):self.approve(item)
        self.call('reopen',{'stocktake_id':item.pk,'reason':'Người khác đếm lại'})
        self.count(item,'3');self.submit(item)
        with self.assertRaises(PermissionError):self.approve(item)

    def test_outside_stock_observation_never_adds_balance(self):
        item=self.draft();before=list(StockPosition.objects.values('id','physical','quarantined','reserved'));count=StockLedgerEntry.objects.count()
        self.call('observe',{'stocktake_id':item.pk,'observed_sku':'CHUA-XAC-MINH','observed_lot':'?', 'quantity':'2','unit':'kiện','holding_location':'Khu xác minh','reason':'Không xác định SKU/lô'})
        self.assertEqual(StocktakeObservation.objects.count(),1);self.assertEqual(before,list(StockPosition.objects.values('id','physical','quarantined','reserved')));self.assertEqual(StockLedgerEntry.objects.count(),count)

    def test_reject_and_cancel_do_not_write_stock(self):
        item=self.draft();self.count(item);self.submit(item);count=StockLedgerEntry.objects.count()
        self.call('reject',{'stocktake_id':item.pk,'reason':'Cần lập phiếu khác'});self.assertEqual(StockLedgerEntry.objects.count(),count)
        with self.assertRaises(ValidationError):self.approve(item)
        other=self.draft();self.call('cancel',{'stocktake_id':other.pk,'reason':'Hủy trước gửi'})
        with self.assertRaises(ValidationError):self.count(other)

    def test_payload_conflict_and_permission_rechecked_on_replay(self):
        item=self.draft();key=str(uuid4());data={'stocktake_id':item.pk,'reason':'Gửi'};self.count(item);self.call('submit',data,key=key)
        with self.assertRaises(ValidationError):self.call('submit',dict(data,reason='Nội dung khác'),key=key)
        grant=StaffProfileGrant.objects.get(user=self.receiver,profile=StaffProfile.POINT_OPERATIONS)
        StaffActionGrant.objects.filter(profile_grant=grant,action_code=ACTIONS['count'][0]).delete()
        with self.assertRaises(PermissionError):self.call('submit',data,key=key)

    def test_api_scopes_positions_session_and_pagination(self):
        item=self.draft([self.lot_a,self.lot_b]);self.client.force_login(self.receiver)
        self.assertTrue(self.client.get('/api/admin/session/').json()['stocktake_access'])
        response=self.client.get('/api/inventory/stocktakes/?positions=1&location='+self.central.code)
        self.assertEqual(response.status_code,200);self.assertTrue(response.json()['positions'])
        self.assertTrue(all(item['product_name'] for item in response.json()['positions']))
        self.assertEqual(self.client.get('/api/inventory/stocktakes/?positions=1&location='+self.other.code).status_code,403)
        self.client.force_login(self.inspector)
        self.assertEqual(self.client.get('/api/inventory/stocktakes/?id='+str(item.pk)).status_code,403)
        self.client.force_login(self.receiver)
        for i in range(20):self.draft()
        a=self.client.get('/api/inventory/stocktakes/').json();b=self.client.get('/api/inventory/stocktakes/?page=2').json()
        self.assertEqual((a['count'],len(a['results']),len(b['results'])),(21,20,1))
        self.assertFalse(set(r['id'] for r in a['results']) & set(r['id'] for r in b['results']))
        # Both lots share one SKU: a search must not duplicate the two-line document.
        filtered=self.client.get('/api/inventory/stocktakes/',{'q':self.product.sku,'location':self.central.code,'status':'DRAFT','page':2})
        self.assertEqual(filtered.status_code,200)
        self.assertEqual((filtered.json()['count'],len(filtered.json()['results'])),(21,1))
        exact=self.client.get('/api/inventory/stocktakes/',{'q':item.code}).json()
        self.assertEqual((exact['count'],exact['results'][0]['id']),(1,item.pk))
        self.assertEqual(self.client.get('/api/inventory/stocktakes/',{'status':'SUBMITTED'}).json()['count'],0)
        for page in ['0','-1','abc','3']:
            self.assertEqual(self.client.get('/api/inventory/stocktakes/',{'page':page}).status_code,400)

    def test_no_difference_approval_has_audit_but_no_ledger_change(self):
        item=self.draft();self.count(item,'4');self.submit(item);count=StockLedgerEntry.objects.count();self.approve(item)
        self.assertEqual(StockLedgerEntry.objects.count(),count);item.refresh_from_db();self.assertEqual(item.status,'APPROVED')


class StocktakingConcurrencyTests(TransactionTestCase):
    reset_sequences=True
    grant=staticmethod(StocktakingTests.grant)
    call,draft,count,submit,approve,tearDown=StocktakingTests.call,StocktakingTests.draft,StocktakingTests.count,StocktakingTests.submit,StocktakingTests.approve,StocktakingTests.tearDown
    def setUp(self):
        fixtures.QCTests.setUpTestData.__func__(type(self));StocktakingTests.setUp(self)

    def test_distinct_locations_and_concurrent_replay(self):
        self.grant(self.receiver,StaffProfile.POINT_OPERATIONS,[ACTIONS['create'][0]],self.other)
        StockPosition.objects.create(location=self.other,lot_id=self.lot_b,physical=Decimal('1'))
        barrier=Barrier(3)
        def issue(i):
            try:
                data=dict(location=self.other.code if i else self.central.code,
                          lot_ids=[self.lot_b if i else self.lot_a],reason='Thử đồng thời')
                barrier.wait(timeout=20)
                return self.call('create',data,key='same' if i else 'second')
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=3) as pool:
            a,b,c=pool.map(issue,[0,1,1])
        self.assertEqual(b,c)
        self.assertEqual({a['code'],b['code']},{business_date().strftime('KK-%Y%m%d-')+s for s in ('001','002')})
        self.assertEqual(Stocktake.objects.count(),2)
        self.assertEqual(StocktakeLine.objects.count(),2)

    def test_competing_approvals_same_snapshot_only_apply_once(self):
        one,two=self.draft(),self.draft()
        for item in [one,two]:self.count(item);self.submit(item)
        barrier=Barrier(2);actor_id=self.manager.pk
        def attempt(pk):
            try:
                actor=get_user_model().objects.get(pk=actor_id);barrier.wait(timeout=15)
                execute(actor=actor,action='approve',event_id=str(uuid4()),data={'stocktake_id':pk,'reason':'Đối soát đồng thời'})
                return 'ok'
            except ValidationError:return 'stale'
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sorted(pool.map(attempt,[one.pk,two.pk])),['ok','stale'])
        self.assertEqual(StockPosition.objects.get(location=self.central,lot_id=self.lot_a).physical,3)
