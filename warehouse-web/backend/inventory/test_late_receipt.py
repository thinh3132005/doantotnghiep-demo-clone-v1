from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase
from access_audit.models import AuditEntry, StaffLocationGrant
from . import test_transfers as tr
from .models import StockLedgerEntry, StockLot, StockPosition, TransferAllocation
from .ledger import apply_stock_change


class LateReceipt(TransactionTestCase):
    grant = staticmethod(tr.TransferTests.grant)
    policy, checks, evidence, tearDown = tr.TransferTests.policy, tr.TransferTests.checks, tr.TransferTests.evidence, tr.TransferTests.tearDown
    call, plan, draft, receive = tr.TransferTests.call, tr.TransferTests.plan, tr.TransferTests.draft, tr.TransferTests.receive
    url = '/api/inventory/transfers/'

    def setUp(self):
        tr.TransferConcurrencyTests.setUp(self)
        lot = StockLot.objects.get(pk=self.lot_a)
        apply_stock_change(location=self.central, lot=lot, physical_delta=Decimal(10),
                           actor=self.inspector, reason='Fixture', reference='TEST-OPEN')
        self.order = self.draft('10')
        self.tid = self.order.pk
        for action in ['approve','dispatch']:
            self.call(action, dict(transfer_id=self.tid, reason='test'))
        self.a = TransferAllocation.objects.get(line__transfer=self.order)
        self.first = self.receive(self.order, '8', code='FIRST')
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'PARTIAL')
        self.i = self.call('issue', dict(transfer_id=self.tid, allocation_id=self.a.pk,
                           kind='SHORTAGE', quantity='2', holding_location='test', reason='count'))['id']
        self.data = dict(transfer_id=self.tid,issue_id=self.i,reason='verified')

    def state(self):
        self.order.refresh_from_db()
        self.a.refresh_from_db()
        p=StockPosition.objects.get(location=self.other,lot_id=self.a.lot_id)
        return self.order.status, self.a.received, self.a.closed_shortage, p.physical, p.quarantined

    def late(self, *receipts):
        return dict(self.data, disposition='RECEIVED_LATE', receipt_ids=[r['id'] for r in receipts])

    def post(self, data, event='late'):
        return self.client.post(self.url, dict(action='resolve',event_id=event,data=data),content_type='application/json')

    def test_full_late_http_replay_audit(self):
        self.assertEqual(self.state(),('PARTIAL',8,0,8,0))
        receipt = self.receive(self.order,'2',code='LATE')
        self.assertEqual(self.state(),('REVIEW',10,0,10,0))
        before=StockLedgerEntry.objects.count()
        self.client.force_login(self.manager)
        def detail():
            return self.client.get(self.url, {'id':self.tid}).json()['transfer']
        issue,=detail()['issues']
        self.assertEqual([x['id'] for x in issue['late_receipts']],[receipt['id']])
        self.assertEqual(self.post(self.data).status_code,400)
        for bad in [self.late(), self.late(self.first), self.late(receipt,receipt),
                    dict(self.late(receipt),reason=' '), dict(self.late(receipt),receipt_ids=[True])]:
            self.assertEqual(self.post(bad).status_code,400)
        data=self.late(receipt)
        r=self.post(data)
        self.assertEqual(r.status_code,201,r.content)
        self.assertEqual(self.post(data).json(),r.json())
        self.assertEqual(self.post(dict(data,reason='changed')).status_code,400)
        self.assertEqual(self.post(data,'another').status_code,400)
        self.assertEqual(self.state(),('COMPLETED',10,0,10,0))
        self.assertEqual(before,StockLedgerEntry.objects.count())
        self.assertIn('LATE',detail()['issues'][0]['resolution'])
        log=AuditEntry.objects.get(action='inventory.transfer.issue.resolved')
        self.assertEqual(log.after_state['receipts'],issue['late_receipts'])
        self.assertEqual(log.after_state['allocation_id'],self.a.pk)
        self.assertEqual(log.actor_id,self.manager.pk)
        self.assertFalse(log.after_state['stock_changed'])
        print('10 shipped; 8 received; shortage 2; late 2; replay: COMPLETED physical 10 closed_shortage 0; 1 audit; no new ledger')

    def test_permissions_two_points_self(self):
        from access_audit.models import StaffActionGrant,StaffProfileGrant,StaffProfile
        from .transfer_permissions import ACTIONS
        r=self.receive(self.order,'2')
        self.assertEqual(self.post(self.late(r)).status_code,403)
        self.client.force_login(self.destination_user)
        self.assertEqual(self.post(self.late(r)).status_code,403)
        grant=StaffProfileGrant.objects.create(user=self.destination_user,profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=grant,action_code=ACTIONS['resolve'][0])
        StaffLocationGrant.objects.create(user=self.destination_user,location=self.central)
        self.assertEqual(self.post(self.late(r)).status_code,400)
        StaffLocationGrant.objects.filter(user=self.manager,location=self.other).delete()
        self.client.force_login(self.manager)
        self.assertEqual(self.post(self.late(r)).status_code,403)
        self.assertEqual(self.state()[0],'REVIEW')

    def test_split_late_expired_preserves_quarantine(self):
        one=self.receive(self.order,'1')
        with self.assertRaises(ValidationError):
            self.call('resolve',self.late(one))
        with patch('inventory.transfers.business_date',return_value=self.a.lot.expires_on+timedelta(days=1)):
            two=self.receive(self.order,'1')
        with self.assertRaises(ValidationError):
            self.call('resolve',self.late(two))
        self.call('resolve',self.late(one,two))
        self.assertEqual(self.state(),('REVIEW',10,0,10,1))
        self.assertTrue(self.order.issues.filter(kind='DAMAGE',resolved_at=None).exists())

    def test_ordinary_closure_cannot_reopen(self):
        self.call('resolve',self.data)
        with self.assertRaises(ValidationError):
            self.receive(self.order,'2')
        with self.assertRaises(ValidationError):
            self.call('resolve',self.late(self.first))
        self.assertEqual(self.state(),('CLOSED',8,2,8,0))

    def test_audit_failure_rolls_back(self):
        receipt=self.receive(self.order,'2')
        with patch('inventory.transfers.audit',side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.call('resolve',self.late(receipt))
        self.assertEqual(self.state(),('REVIEW',10,0,10,0))
        self.assertFalse(self.order.issues.get().resolved_at)

    def test_concurrent_replay(self):
        from django.db import connection,connections
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        if connection.vendor!='postgresql':
            self.skipTest('requires row locks')
        receipt=self.receive(self.order,'2')
        before=StockLedgerEntry.objects.count()
        barrier=Barrier(2)
        def run(_):
            try:
                barrier.wait(timeout=10)
                return self.call('resolve',self.late(receipt),key='repeat')
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=pool.map(run,range(2))
        self.assertEqual(a,b)
        self.assertEqual(StockLedgerEntry.objects.count(),before)
        self.assertEqual(AuditEntry.objects.filter(action='inventory.transfer.issue.resolved').count(),1)
        self.assertEqual(self.state(),('COMPLETED',10,0,10,0))
