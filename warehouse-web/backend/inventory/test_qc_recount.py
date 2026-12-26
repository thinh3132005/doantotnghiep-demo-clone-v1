from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import timedelta
from tempfile import TemporaryDirectory

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import TransactionTestCase
from django.core.files.storage import FileSystemStorage
from unittest.mock import patch

from access_audit.models import StaffProfile, AuditEntry
from . import test_purchase_receipts as fixture
from .models import (QCPartRevision, PurchaseReceiptLine, StockPosition, StockLedgerEntry,
                     QCDecision, QCEvidence)
from .qc import (CRITERIA, create_part, save_check, configure_evidence, create_policy, decide_part,
                 qc_today, upload_evidence, resolve_discrepancy)
from .qc_recount import revise
from .purchase_closure import change_purchase_closure, received_by_order_line
from .purchase_replenishment import purchase_allocation_lines
from .receiving import post_purchase_receipt, read_incoming_quantity
from .permissions import CREATE_PO_ACTION, APPROVE_PO_ACTION
from . import qc, receiving


class RecountTests(TransactionTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        storage = patch.object(QCEvidence._meta.get_field('file'), 'storage', FileSystemStorage(location=temp.name))
        storage.start()
        self.addCleanup(storage.stop)
        f = fixture.PurchaseReceiptTests
        f.setUpTestData()
        self.f = f
        self.a, self.b, self.c = f.receiver, f.manager, f.buyer
        for actor, role, point in [(self.a, 'STAFF', f.central), (self.b, 'MANAGER', f.central),
                                   (self.c, 'MANAGER', f.central), (f.outsider, 'MANAGER', f.store)]:
            permissions = [(StaffProfile.POINT_OPERATIONS, [receiving.RECEIVE_ACTION, qc.RECORD_DISCREPANCY])]
            if role == 'MANAGER':
                permissions += [(StaffProfile.MANAGEMENT, [qc.CONFIGURE, qc.RESOLVE_DISCREPANCY, APPROVE_PO_ACTION]),
                                (StaffProfile.QUALITY_CONTROL, [qc.CHECK, qc.RELEASE, qc.VERIFY]),
                                (StaffProfile.PURCHASING, [CREATE_PO_ACTION])]
            for profile, actions in permissions:
                for action in actions:
                    f.grant(self, actor, location=point, profile=profile, action=action)
        self.receive('10','P1')
        self.line = PurchaseReceiptLine.objects.get()
        self.part = create_part(actor=self.b, lot_id=self.line.lot_id, quantity='10')
        configure_evidence(actor=self.b, max_file_bytes=1000, retention_days=60, business_timezone='Asia/Ho_Chi_Minh')
        create_policy(actor=self.b, sku=f.product.sku, effective_from=qc_today().isoformat(), expiry_mode='REQUIRED',
                      min_remaining_days=1, na_allowed=[], required_document_types=['DELIVERY_NOTE'])
        self.request = dict(action='request_shortage', part_id=self.part.pk, quantity='1',
                            reason='test recount', evidence_id=self.proof(self.a).pk)
        self.split = dict(action='split_part', part_id=self.part.pk, quantity='1', reason='test split')

    def receive(self, amount, code):
        payload = self.f.payload(self.f, code=code, supplier_document_number=code)
        payload['lines'][0].update(received_quantity=amount, document_quantity=amount,
                                   expires_on=(qc_today()+timedelta(days=30)).isoformat())
        return post_purchase_receipt(actor=self.a, **payload)

    def proof(self, actor, purpose='RECOUNT', part=None):
        part = part or self.part
        return upload_evidence(actor=actor, purpose=purpose, receipt_id=self.line.receipt_id,
            lot_id=self.line.lot_id, part_id=None if purpose.startswith("DOCUMENT") else part.pk,
            file=SimpleUploadedFile('test.pdf', b'%PDF-fixture'))

    def state(self, quantity, due):
        pos = StockPosition.objects.get(lot_id=self.line.lot_id)
        self.assertEqual((pos.physical,pos.quarantined,pos.reserved,pos.available),(quantity,quantity,0,0))
        self.assertEqual(read_incoming_quantity(location=self.f.central,sku=self.f.product.sku),due)
        self.assertEqual(received_by_order_line(self.f.order)[self.f.order_line.pk],purchase_allocation_lines().get().received)
        self.line.refresh_from_db()
        self.assertEqual(self.line.received_quantity,10)

    def decision(self, req, approve=True):
        return dict(action='decide_shortage', part_id=self.part.pk, revision_id=req.pk, approve=approve, reason='test review')

    def test_net_history_gates_and_makeup(self):
        save_check(actor=self.b,part_id=self.part.pk,criterion='SKU',result='PASS',note='test')
        req = revise(self.a,self.request)
        self.state(10,0)
        self.assertEqual(req.pk,revise(self.a,self.request).pk)
        with self.assertRaises(ValidationError):
            resolve_discrepancy(actor=self.b,discrepancy_id=req.discrepancy_id,resolution='bypass')
        decision=self.decision(req)
        child=revise(self.b,decision).first
        self.assertEqual(child.pk,revise(self.b,decision).first_id)
        self.assertFalse(child.checks.exists())
        self.assertEqual(child.quantity,9)
        self.assertEqual(self.part.checks.get().note,'test')
        self.assertTrue(AuditEntry.objects.filter(action='inventory.qc.decide_shortage').exists())
        self.state(9,1)
        with self.assertRaises(ValidationError):
            create_part(actor=self.b, lot_id=self.line.lot_id, quantity='1')
        with self.assertRaises(ValidationError):
            save_check(actor=self.b,part_id=self.part.pk,criterion='SKU',result='PASS',note='overwrite')
        with self.assertRaises(ValidationError):
            revise(self.b,dict(decision,reason='changed'))
        self.receive('1','P2')
        with self.assertRaises(ValidationError):
            self.receive('1','P3')
        self.state(9,0)
        for criterion in CRITERIA:
            save_check(actor=self.b,part_id=child.pk,criterion=criterion,result='PASS',note='test')
        with self.assertRaises(ValidationError):
            decide_part(actor=self.b,part_id=child.pk,outcome='RELEASE',reason='no document')
        self.proof(self.a,'DOCUMENT:DELIVERY_NOTE')
        decide_part(actor=self.b,part_id=child.pk,outcome='RELEASE',reason='test')
        self.assertEqual(StockPosition.objects.get(lot_id=child.lot_id).available,9)
        with self.assertRaises(ValidationError):
            revise(self.b,dict(self.split,part_id=child.pk))

    def test_denied_and_invalid(self):
        for amount in ['0','-1','11','0.5','NaN','1e0','1_0','1e99999999']:
            with self.assertRaises(ValidationError):
                revise(self.a,dict(self.request,quantity=amount))
        for evidence in [None,999999,self.proof(self.b).pk,self.proof(self.a,'DOCUMENT:DELIVERY_NOTE').pk]:
            with self.assertRaises(ValidationError):
                revise(self.a,dict(self.request,evidence_id=evidence))
        with self.assertRaises(PermissionError):
            revise(self.f.outsider,self.request)
        with self.assertRaises(PermissionError):
            revise(self.a,self.split)
        req=revise(self.b,dict(self.request,evidence_id=self.proof(self.b).pk))
        for actor in [self.a,self.b,self.f.outsider]:
            with self.assertRaises(PermissionError):
                revise(actor,self.decision(req))
        with self.assertRaises(ValidationError):
            revise(self.c,self.split)
        revise(self.c,self.decision(req,False))
        self.state(10,0)
        self.assertFalse(QCDecision.objects.exists())

    def test_split_no_pass_or_ledger(self):
        save_check(actor=self.b,part_id=self.part.pk,criterion='SKU',result='PASS',note='test')
        before=StockLedgerEntry.objects.count()
        item=revise(self.b,self.split)
        self.assertEqual(item.pk,revise(self.b,self.split).pk)
        self.assertEqual((item.first.quantity,item.second.quantity),(9,1))
        self.assertFalse(item.first.checks.exists() or item.second.checks.exists())
        self.assertEqual(before,StockLedgerEntry.objects.count())
        with self.assertRaises(ValidationError):
            decide_part(actor=self.b,part_id=self.part.pk,outcome='RELEASE',reason='stale')
        with self.assertRaises(ValidationError):
            revise(self.a,self.request)
        self.state(10,0)

    def test_close_after_shortage(self):
        approved=revise(self.b,self.decision(revise(self.a,self.request)))
        request=change_purchase_closure(actor=self.b,code='PO-1',data=dict(action='request',
            event_id='close',reason='test',evidence_reference='test'))
        change_purchase_closure(actor=self.c,code='PO-1',data=dict(action='approve',request_id=request['id'],
            event_id='approve',reason='test'))
        self.state(9,0)
        with self.assertRaises(ValidationError):
            self.receive('1','P2')
        with self.assertRaises(ValidationError):
            revise(self.a,dict(self.request,part_id=approved.first_id,evidence_id=self.proof(self.a,part=approved.first).pk))

    def race(self, *jobs):
        gate=Barrier(len(jobs))
        def run(job):
            try:
                gate.wait(timeout=10)
                return job()
            except ValidationError:
                return None
            finally:
                connections.close_all()
        with ThreadPoolExecutor(len(jobs)) as pool:
            return list(pool.map(run,jobs))

    def test_parallel_approval_and_makeup(self):
        decision=self.decision(revise(self.a,self.request))
        a,b=self.race(lambda:revise(self.b,decision),lambda:revise(self.b,decision))
        self.assertEqual(a.pk,b.pk)
        self.assertEqual(StockLedgerEntry.objects.filter(reference__startswith='QC-SHORT:').count(),1)
        self.state(9,1)
        results=self.race(lambda:self.receive('1','P2'),lambda:self.receive('1','P3'))
        self.assertEqual(results.count(None),1)
        self.state(9,0)

    def test_parallel_request_split(self):
        self.assertEqual(self.race(lambda:revise(self.b,self.split),lambda:revise(self.a,self.request)).count(None),1)
        self.assertEqual(QCPartRevision.objects.count(),1)
        self.state(10,0)

    def test_wrong_receipt_lot_part_and_stale_proof(self):
        args = dict(actor=self.a, purpose='RECOUNT', receipt_id=self.line.receipt_id,
                    lot_id=self.line.lot_id, part_id=self.part.pk)
        for changed in [dict(receipt_id=999999), dict(lot_id=999999), dict(part_id=999999)]:
            with self.assertRaises(ValidationError):
                upload_evidence(**(args | changed), file=SimpleUploadedFile('test.pdf', b'%PDF-fixture'))
        req = revise(self.a,self.request)
        with self.assertRaises(ValidationError):
            revise(self.a,dict(self.request, quantity='2'))
        from unittest.mock import patch
        with patch.object(req.evidence.file.storage,'size',side_effect=FileNotFoundError):
            with self.assertRaises(ValidationError):
                revise(self.b,self.decision(req))
        self.assertIsNone(QCPartRevision.objects.get().approved)
        self.state(10,0)

    def test_full_shortage_and_stale_allocation(self):
        req=revise(self.a,dict(self.request,quantity='10'))
        item=revise(self.b,self.decision(req))
        self.assertIsNone(item.first)
        self.state(0,10)
        with self.assertRaises(ValidationError):
            create_part(actor=self.b, lot_id=self.line.lot_id, quantity='1')

    def test_split_then_recount_both_children(self):
        split=revise(self.b,self.split)
        for child in (split.first,split.second):
            proof=self.proof(self.a,part=child)
            with self.assertRaises(ValidationError):
                revise(self.a,dict(self.request,part_id=child.pk))
            req=revise(self.a,dict(self.request,part_id=child.pk,evidence_id=proof.pk))
            revise(self.b,dict(self.decision(req),part_id=child.pk))
        self.state(8,2)
        self.assertEqual(received_by_order_line(self.f.order)[self.f.order_line.pk],8)

    def test_damage_stays_physical_and_blocked(self):
        item=revise(self.b,self.split)
        proof=self.proof(self.b,'DEFECT',item.second)
        save_check(actor=self.b,part_id=item.second_id,criterion='SEAL',result='FAIL',note='test')
        decide_part(actor=self.b,part_id=item.second_id,outcome='REJECT',reason='test')
        self.assertEqual(proof.part_id,item.second_id)
        self.state(10,0)
        with self.assertRaises(ValidationError):
            revise(self.b,dict(self.split,part_id=item.second_id))

    def test_transaction_rollback(self):
        from unittest.mock import patch
        req=revise(self.a,self.request)
        with patch('inventory.qc_recount._audit',side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                revise(self.b,self.decision(req))
        self.state(10,0)
        self.assertFalse(StockLedgerEntry.objects.filter(reference__startswith='QC-SHORT:').exists())
        self.assertIsNone(QCPartRevision.objects.get().approved)
