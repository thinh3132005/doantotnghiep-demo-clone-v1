import json
from datetime import date, datetime, timedelta, timezone as datetime_timezone
from unittest.mock import patch
from tempfile import TemporaryDirectory
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.storage import FileSystemStorage
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Sum
from django.db import transaction
from django.test import TestCase
from django.utils import timezone

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from sales.models import Product, UnitOfMeasure

from .models import (
    QCDecision, QCDiscrepancy, QCEvidence, QCEvidenceSettings, QCPart, PurchaseOrder, PurchaseOrderLine,
    PurchaseReceiptLine, StockLedgerEntry, StockLocation, StockLot, StockPosition, Supplier,
    SupplierPriceVersion,
)
from .qc import (
    APPROVE_EXCEPTION, CHECK, CONFIGURE, RECORD_DISCREPANCY, RELEASE,
    RESOLVE_DISCREPANCY, VERIFY, configure_evidence, create_part, create_policy,
    decide_expiry_exception, decide_lot_verification, decide_part,
    record_discrepancy, request_expiry_exception, request_lot_verification,
    resolve_discrepancy, save_check, upload_evidence,
)
from .receiving import RECEIVE_ACTION, post_purchase_receipt


class QCTests(TestCase):
    def test_confirmed_threshold_boundaries_and_vietnam_decision_date(self):
        # 17:30 UTC is already the next day in Vietnam. Global Django time stays UTC.
        instant = datetime(2026, 11, 22, 17, 30, tzinfo=datetime_timezone.utc)
        today = date(2026, 11, 23)
        for minimum in (60, 90):
            for offset in (-1, 0, 1):
                with self.subTest(minimum=minimum, offset=offset), transaction.atomic():
                    with patch('inventory.qc.timezone.now', return_value=instant):
                        policy = self.policy(min_days=minimum, effective_from=today.isoformat())
                        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10,
                                           business_timezone='Asia/Ho_Chi_Minh')
                        line = PurchaseReceiptLine.objects.select_related('lot').get(lot_id=self.lot_a)
                        line.lot.expires_on = today + timedelta(days=minimum + offset)
                        line.lot.save(update_fields=['expires_on'])
                        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='1')
                        self.checks(part)
                        if offset < 0:
                            with self.assertRaises(ValidationError):
                                decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Dưới ngưỡng')
                            self.assertFalse(QCDecision.objects.filter(part=part).exists())
                            self.assertEqual(StockPosition.objects.get(lot_id=self.lot_a).quarantined, Decimal('4'))
                        else:
                            decision = decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Đạt ngưỡng')
                            self.assertEqual(decision.policy_id, policy.pk)
                            self.assertEqual(decision.policy_snapshot['decision_date'], today.isoformat())
                            self.assertEqual(decision.policy_snapshot['business_timezone'], 'Asia/Ho_Chi_Minh')
                            self.assertEqual(decision.policy_snapshot['remaining_days'], minimum + offset)
                            self.assertEqual(decision.policy_snapshot['min_remaining_days'], minimum)
                            self.assertEqual(StockPosition.objects.get(lot_id=self.lot_a).available, Decimal('1'))
                    transaction.set_rollback(True)

    def test_policy_missing_or_expired_never_uses_a_default_threshold(self):
        from .qc import effective_policy, qc_today
        self.assertIsNone(effective_policy(self.product))
        self.policy(min_days=90, effective_from=(qc_today() - timedelta(days=2)).isoformat(),
                    effective_until=(qc_today() - timedelta(days=1)).isoformat())
        self.assertIsNone(effective_policy(self.product))
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='1')
        self.checks(part)
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Thiếu cấu hình hiệu lực')
        self.assertEqual(StockPosition.objects.get(lot_id=self.lot_a).quarantined, Decimal('4'))
        with self.assertRaises(ValidationError):
            configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone='UTC')

    def test_sku_policy_precedes_sales_group_policy_without_changing_sales(self):
        from .models import QCPolicyVersion
        from .qc import effective_policy, qc_today
        group_policy = QCPolicyVersion.objects.create(
            group_code='SALES-DRINKS', version=1, effective_from=qc_today(),
            expiry_mode='REQUIRED', min_remaining_days=60, na_allowed=[],
            required_document_types=['DELIVERY_NOTE'], created_by=self.manager,
        )
        with patch('inventory.qc._group_code', return_value='SALES-DRINKS'):
            self.assertEqual(effective_policy(self.product), group_policy)
            sku_policy = self.policy(min_days=90, effective_from=qc_today().isoformat())
            self.assertEqual(effective_policy(self.product), sku_policy)
        with patch('inventory.qc._group_code', return_value=''):
            self.assertEqual(effective_policy(self.product), sku_policy)

    @classmethod
    def setUpTestData(cls):
        cls.central = StockLocation.objects.create(code="QC-CENTRAL", name="Kho QC", is_central=True)
        cls.other = StockLocation.objects.create(code="QC-OTHER", name="Điểm khác")
        unit = UnitOfMeasure.objects.create(code="QC-EA", name="Cái")
        cls.product = Product.objects.create(sku="QC-SKU", name="Hàng QC", base_unit=unit,
                                              quantity_step=Decimal("1"))
        cls.supplier = Supplier.objects.create(code="QC-SUP", name="NCC QC")
        User = get_user_model()
        cls.receiver = User.objects.create_user(username="qc-receiver")
        cls.checker = User.objects.create_user(username="independent-checker")
        cls.inspector = User.objects.create_user(username="qc-inspector")
        cls.manager = User.objects.create_user(username="qc-manager")
        cls.outsider = User.objects.create_user(username="qc-outsider")
        now = timezone.now()
        price = SupplierPriceVersion.objects.create(
            supplier=cls.supplier, product=cls.product, version="QC-V1",
            unit_price=Decimal("10"), valid_from=now.date(),
            status=SupplierPriceVersion.Status.APPROVED,
            created_by=cls.receiver, submitted_by=cls.receiver, submitted_at=now,
            approved_by=cls.manager, approved_at=now,
        )
        cls.order = PurchaseOrder.objects.create(code="QC-PO", supplier=cls.supplier,
                                                 destination=cls.central, created_by=cls.receiver)
        PurchaseOrderLine.objects.create(order=cls.order, product=cls.product,
                                         quantity=Decimal("10"), price_version=price,
                                         unit_price=price.unit_price)
        cls.order.status = PurchaseOrder.Status.APPROVED
        cls.order.approved_by = cls.manager
        cls.order.approved_at = now
        cls.order.save(update_fields=["status", "approved_by", "approved_at"])
        cls.grant(cls.receiver, StaffProfile.POINT_OPERATIONS, [RECEIVE_ACTION, RECORD_DISCREPANCY], cls.central)
        cls.grant(cls.checker, StaffProfile.QUALITY_CONTROL, [CHECK], cls.central)
        cls.grant(cls.inspector, StaffProfile.QUALITY_CONTROL, [CHECK, RELEASE, VERIFY], cls.central)
        cls.grant(cls.manager, StaffProfile.MANAGEMENT,
                  [CONFIGURE, RESOLVE_DISCREPANCY, APPROVE_EXCEPTION], cls.central)

    @staticmethod
    def grant(user, profile, actions, location):
        profile_grant = StaffProfileGrant.objects.create(user=user, profile=profile)
        StaffLocationGrant.objects.create(user=user, location=location)
        for code in actions:
            StaffActionGrant.objects.create(profile_grant=profile_grant, action_code=code)

    def setUp(self):
        evidence_dir = TemporaryDirectory(prefix='datn-qc-test-')
        self.addCleanup(evidence_dir.cleanup)
        storage_patch = patch.object(QCEvidence._meta.get_field('file'), 'storage', FileSystemStorage(location=evidence_dir.name))
        storage_patch.start()
        self.addCleanup(storage_patch.stop)
        self.receipt = post_purchase_receipt(
            actor=self.receiver, code="QC-PN", po_code="QC-PO", supplier_code="QC-SUP",
            supplier_document_number="QC-DN", supplier_document_date=timezone.localdate().isoformat(),
            lines=[
                {"sku": "QC-SKU", "document_quantity": "4", "received_quantity": "4",
                 "supplier_lot_code": "LOT-A", "expires_on": (timezone.localdate() + timedelta(days=100)).isoformat()},
                {"sku": "QC-SKU", "document_quantity": "2", "received_quantity": "2",
                 "supplier_lot_code": "LOT-B", "expires_on": (timezone.localdate() + timedelta(days=100)).isoformat()},
            ],
        )
        self.lot_a, self.lot_b = [row["lot_id"] for row in self.receipt["lines"]]

    def tearDown(self):
        for item in QCEvidence.objects.all():
            item.file.delete(save=False)

    def policy(self, min_days=30, **overrides):
        args = dict(actor=self.manager, sku="QC-SKU", effective_from=timezone.localdate().isoformat(),
                    effective_until=None, expiry_mode="REQUIRED", min_remaining_days=min_days,
                    na_allowed=[], required_document_types=["DELIVERY_NOTE"])
        args.update(overrides)
        return create_policy(**args)

    def checks(self, part, *, na_expiry=False, with_delivery=True):
        from .qc import CRITERIA
        if with_delivery and QCEvidenceSettings.objects.exists() and not QCEvidence.objects.filter(
            receipt_id=PurchaseReceiptLine.objects.get(lot=part.lot).receipt_id, purpose='DOCUMENT:DELIVERY_NOTE', lot__isnull=True
        ).exists():
            upload_evidence(actor=self.inspector, receipt_id=PurchaseReceiptLine.objects.get(lot=part.lot).receipt_id,
                            file=SimpleUploadedFile('delivery.pdf', b'%PDF-test delivery', content_type='application/pdf'),
                            purpose='DOCUMENT:DELIVERY_NOTE')
        for code in CRITERIA:
            result = "NA" if code == "EXPIRY" and na_expiry else "PASS"
            save_check(actor=self.checker, part_id=part.pk, criterion=code, result=result,
                       note="Không áp dụng cho SKU" if result == "NA" else "Đã đối chiếu")

    def evidence(self, *, lot_id, part_id=None, purpose="LOT_VERIFICATION"):
        file = SimpleUploadedFile("proof.png", b"\x89PNG\r\n\x1a\nproof", content_type="image/png")
        return upload_evidence(actor=self.inspector, receipt_id=PurchaseReceiptLine.objects.get(lot_id=lot_id).receipt_id,
                               lot_id=lot_id, part_id=part_id, file=file, purpose=purpose)

    def test_release_requires_config_complete_checklist_and_point_permission(self):
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity="2")
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Đạt")
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone="Asia/Ho_Chi_Minh")
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Đạt")
        self.checks(part)
        with self.assertRaises(PermissionError):
            decide_part(actor=self.outsider, part_id=part.pk, outcome="RELEASE", reason="Đạt")
        with self.assertRaises(PermissionError):
            decide_part(actor=self.receiver, part_id=part.pk, outcome="RELEASE", reason="Đạt")
        decision = decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Đạt")
        self.assertEqual(decision.policy_snapshot["min_remaining_days"], 30)
        position = StockPosition.objects.get(location=self.central, lot_id=self.lot_a)
        self.assertEqual((position.physical, position.quarantined, position.available),
                         (Decimal("4"), Decimal("2"), Decimal("2")))
        self.assertEqual(StockLedgerEntry.objects.filter(reference=f"QC:{decision.pk}").count(), 1)
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Lặp")
        self.assertEqual(StockLedgerEntry.objects.filter(reference=f"QC:{decision.pk}").count(), 1)

    def test_partial_lot_release_other_part_stays_quarantined(self):
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone="Asia/Ho_Chi_Minh")
        passed = create_part(actor=self.inspector, lot_id=self.lot_a, quantity="1")
        held = create_part(actor=self.inspector, lot_id=self.lot_a, quantity="3")
        with self.assertRaises(ValidationError):
            create_part(actor=self.inspector, lot_id=self.lot_a, quantity="1")
        self.checks(passed)
        decide_part(actor=self.inspector, part_id=passed.pk, outcome="RELEASE", reason="Một phần đạt")
        held.refresh_from_db()
        position = StockPosition.objects.get(location=self.central, lot_id=self.lot_a)
        self.assertEqual(held.status, QCPart.Status.PENDING)
        self.assertEqual((position.quarantined, position.available), (Decimal("3"), Decimal("1")))

    def test_discrepancy_separation_and_off_stock_goods(self):
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone="Asia/Ho_Chi_Minh")
        item = record_discrepancy(actor=self.receiver, receipt_id=PurchaseReceiptLine.objects.get(lot_id=self.lot_a).receipt_id,
                                  kind="WRONG_SKU", observed_sku="WRONG", quantity="2", quantity_unit="cái",
                                  holding_location="Kệ cách ly A", description="Sai SKU")
        self.assertIsNone(item.lot_id)
        self.assertEqual(StockPosition.objects.aggregate(total=Sum("physical"))["total"], Decimal("6"))
        with self.assertRaises(PermissionError):
            resolve_discrepancy(actor=self.receiver, discrepancy_id=item.pk, resolution="Đã trả NCC")
        with self.assertRaises(PermissionError):
            resolve_discrepancy(actor=self.outsider, discrepancy_id=item.pk, resolution="Đã trả NCC")
        resolve_discrepancy(actor=self.manager, discrepancy_id=item.pk, resolution="Đã trả NCC")
        part = create_part(actor=self.inspector, lot_id=self.lot_b, quantity="2")
        self.checks(part)
        decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Lô khác đạt")
        self.assertEqual(StockPosition.objects.get(location=self.central, lot_id=self.lot_b).available, Decimal("2"))

    def test_entire_off_po_delivery_can_be_recorded_without_receipt(self):
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10,
                           business_timezone="Asia/Ho_Chi_Minh")
        before = StockPosition.objects.aggregate(total=Sum("physical"))["total"]
        item = record_discrepancy(actor=self.receiver, po_code=self.order.code,
                                  kind="WRONG_SKU", observed_sku="UNKNOWN-SKU", quantity="3", quantity_unit="thùng",
                                  holding_location="Kệ giữ riêng B", description="Toàn bộ chuyến giao sai SKU")
        self.assertIsNone(item.receipt_id)
        self.assertIsNone(item.lot_id)
        self.assertEqual(item.order_id, self.order.pk)
        self.assertEqual(StockPosition.objects.aggregate(total=Sum("physical"))["total"], before)
        file = SimpleUploadedFile("label.png", b"\x89PNG\r\n\x1a\nproof", content_type="image/png")
        evidence = upload_evidence(actor=self.receiver, discrepancy_id=item.pk,
                                   purpose="DISCREPANCY", file=file)
        self.assertIsNone(evidence.receipt_id)
        self.assertEqual(evidence.order_id, self.order.pk)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(f"/api/inventory/qc/evidence/{evidence.pk}/").status_code, 403)
        self.client.force_login(self.inspector)
        response = self.client.get(f"/api/inventory/qc/evidence/{evidence.pk}/")
        self.assertEqual(response.status_code, 200)
        for close_resource in response._resource_closers:
            close_resource()

    def test_below_threshold_needs_separate_manager_exception(self):
        self.policy(min_days=200)
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone="Asia/Ho_Chi_Minh")
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity="4")
        self.checks(part)
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Đạt")
        proof = self.evidence(lot_id=self.lot_a, part_id=part.pk, purpose="EXCEPTION")
        request = request_expiry_exception(actor=self.inspector, part_id=part.pk,
                                           evidence_id=proof.pk, reason="NCC xác nhận")
        dual_profile = StaffProfileGrant.objects.create(user=self.inspector, profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=dual_profile, action_code=APPROVE_EXCEPTION)
        with self.assertRaises(PermissionError):
            decide_expiry_exception(actor=self.inspector, exception_id=request.pk,
                                    approved=True, reason="Tự duyệt")
        decide_expiry_exception(actor=self.manager, exception_id=request.pk,
                                approved=True, reason="Chấp nhận có kiểm soát")
        decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Đạt ngoại lệ")
        self.assertEqual(StockPosition.objects.get(location=self.central, lot_id=self.lot_a).available, Decimal("4"))

    def test_verified_expiry_is_effective_without_rewriting_receipt(self):
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone="Asia/Ho_Chi_Minh")
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity="4")
        self.checks(part)
        original = PurchaseReceiptLine.objects.get(lot_id=self.lot_a).original_expires_on
        proof = self.evidence(lot_id=self.lot_a)
        new_expiry = timezone.localdate() + timedelta(days=300)
        request = request_lot_verification(actor=self.inspector, lot_id=self.lot_a,
                                           proposed_lot_code="VERIFIED-A",
                                           proposed_expires_on=new_expiry.isoformat(),
                                           evidence_id=proof.pk, reason="Ảnh nhãn bổ sung")
        decide_lot_verification(actor=self.inspector, verification_id=request.pk,
                                accepted=True, reason="Đã đối chiếu ảnh")
        line = PurchaseReceiptLine.objects.select_related("lot").get(lot_id=self.lot_a)
        self.assertEqual(line.original_expires_on, original)
        self.assertEqual(line.lot.expires_on, new_expiry)
        self.assertEqual(line.lot.supplier_lot_code, "VERIFIED-A")
        self.assertTrue(AuditEntry.objects.filter(action="inventory.qc.lot_verification.decided").exists())
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Chưa kiểm tra lại")
        save_check(actor=self.checker, part_id=part.pk, criterion="LOT_CODE", result="PASS", note="Đã đối chiếu lại")
        save_check(actor=self.checker, part_id=part.pk, criterion="EXPIRY", result="PASS", note="Đã đối chiếu lại")
        decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="Đã kiểm tra lại")

    def test_received_quantity_discrepancy_blocks_only_its_lot(self):
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone="Asia/Ho_Chi_Minh")
        result = post_purchase_receipt(
            actor=self.receiver, code="QC-PN-2", po_code="QC-PO", supplier_code="QC-SUP",
            supplier_document_number="QC-DN-2", supplier_document_date=timezone.localdate().isoformat(),
            lines=[{"sku": "QC-SKU", "document_quantity": "2", "received_quantity": "1",
                    "supplier_lot_code": "LOT-C", "expires_on": (timezone.localdate() + timedelta(days=100)).isoformat()}],
        )
        lot_c = result["lines"][0]["lot_id"]
        discrepancy = QCDiscrepancy.objects.get(lot_id=lot_c)
        self.assertEqual(discrepancy.kind, "SHORTAGE")
        held = create_part(actor=self.inspector, lot_id=lot_c, quantity="1")
        self.checks(held)
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=held.pk, outcome="RELEASE", reason="Chưa đối soát")
        free = create_part(actor=self.inspector, lot_id=self.lot_b, quantity="2")
        self.checks(free)
        decide_part(actor=self.inspector, part_id=free.pk, outcome="RELEASE", reason="Lô khác hợp lệ")
        resolve_discrepancy(actor=self.manager, discrepancy_id=discrepancy.pk, resolution="NCC sẽ giao bù")
        decide_part(actor=self.inspector, part_id=held.pk, outcome="RELEASE", reason="Đã xử lý")
        self.assertEqual(StockPosition.objects.get(location=self.central, lot_id=lot_c).available, Decimal("1"))

    def test_no_expiry_requires_explicit_policy_and_na_reason(self):
        self.policy(expiry_mode="NOT_APPLICABLE", min_remaining_days=None,
                    na_allowed=["EXPIRY"])
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone="Asia/Ho_Chi_Minh")
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity="1")
        with self.assertRaises(ValidationError):
            save_check(actor=self.checker, part_id=part.pk, criterion="SKU", result="NA", note="Không rõ")
        with self.assertRaises(ValidationError):
            save_check(actor=self.checker, part_id=part.pk, criterion="EXPIRY", result="NA", note="")
        self.checks(part, na_expiry=True)
        decide_part(actor=self.inspector, part_id=part.pk, outcome="RELEASE", reason="SKU không hạn dùng")
        self.assertEqual(StockPosition.objects.get(location=self.central, lot_id=self.lot_a).available, Decimal("1"))

    def test_api_permissions_and_invalid_evidence(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get("/api/inventory/qc/").status_code, 403)
        self.assertEqual(self.client.post("/api/inventory/qc/", json.dumps({"action": "create_part", "lot_id": self.lot_a,
                                                                            "quantity": "1"}), content_type="application/json").status_code, 403)
        configure_evidence(actor=self.manager, max_file_bytes=10, retention_days=2, business_timezone="Asia/Ho_Chi_Minh")
        self.client.force_login(self.inspector)
        response = self.client.post("/api/inventory/qc/evidence/", {
            "receipt_id": PurchaseReceiptLine.objects.get(lot_id=self.lot_a).receipt_id,
            "lot_id": self.lot_a, "purpose": "LOT_VERIFICATION",
            "file": SimpleUploadedFile("bad.pdf", b"not a pdf", content_type="application/pdf"),
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(QCEvidence.objects.count(), 0)

    def test_qc_search_uses_persisted_lot_and_product_fields(self):
        endpoint = '/api/inventory/qc/'
        self.client.force_login(self.inspector)
        lot = StockLot.objects.get(pk=self.lot_a)
        lot.supplier_lot_code = 'QC-JZ9-LOT'
        lot.save(update_fields=['supplier_lot_code'])
        result = self.client.get(endpoint, {'q': 'z'}).json()
        self.assertEqual(result['matching_lots'], 1)
        self.assertEqual([item['lot_id'] for item in result['lots']], [self.lot_a])
        named = self.client.get(endpoint, {'q': lot.product.name.swapcase()}).json()
        self.assertEqual({item['lot_id'] for item in named['lots']}, {self.lot_a, self.lot_b})
        self.assertEqual(self.client.get(endpoint, {'q': 'no-match-zz'}).json()['matching_lots'], 0)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(endpoint, {'q': 'JZ9'}).status_code, 403)

    def test_private_evidence_retention_keeps_metadata_and_audit(self):
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10,
                           business_timezone="Asia/Ho_Chi_Minh")
        discrepancy = record_discrepancy(
            actor=self.receiver, po_code=self.order.code, kind="WRONG_SKU",
            observed_sku="UNKNOWN", quantity="1", quantity_unit="cái", holding_location="Kệ riêng",
            description="Không thuộc PO",
        )
        evidence = upload_evidence(
            actor=self.receiver, discrepancy_id=discrepancy.pk, purpose="DISCREPANCY",
            file=SimpleUploadedFile("label.png", b"\x89PNG\r\n\x1a\nproof", content_type="image/png"),
        )
        name = evidence.file.name
        self.assertTrue(evidence.file.storage.exists(name))
        resolve_discrepancy(actor=self.manager, discrepancy_id=discrepancy.pk,
                            resolution="Đã trả NCC")
        QCEvidence.objects.filter(pk=evidence.pk).update(uploaded_at=timezone.now() - timedelta(days=11))
        output = StringIO()
        call_command("purge_qc_evidence", stdout=output)
        self.assertIn("0 tệp", output.getvalue())
        self.assertTrue(evidence.file.storage.exists(name))
        QCDiscrepancy.objects.filter(pk=discrepancy.pk).update(resolved_at=timezone.now() - timedelta(days=11))
        output = StringIO()
        call_command('purge_qc_evidence', stdout=output)
        self.assertIn('1 tệp', output.getvalue())
        with self.assertRaises(CommandError):
            call_command("purge_qc_evidence", "--apply", stdout=StringIO())
        evidence.refresh_from_db()
        self.assertTrue(evidence.file.storage.exists(name))
        self.assertEqual(evidence.file.name, name)
        self.assertFalse(AuditEntry.objects.filter(action="inventory.qc.evidence.file_purged").exists())

    def test_delivery_attachment_required_even_with_document_number_and_complete_checks(self):
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=365, business_timezone='Asia/Ho_Chi_Minh')
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='1')
        self.checks(part, with_delivery=False)
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Chưa đính kèm chứng từ')
        self.evidence(lot_id=self.lot_a, purpose='DOCUMENT:DELIVERY_NOTE')
        self.assertEqual(decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Đã đối chiếu chứng từ').outcome, 'RELEASE')

    def test_file_limit_is_configured_and_accepts_exactly_ten_mib(self):
        limit = 10 * 1024 * 1024
        configure_evidence(actor=self.manager, max_file_bytes=limit, retention_days=365, business_timezone='Asia/Ho_Chi_Minh')
        content = b'\x89PNG\r\n\x1a\n' + b'0' * (limit - 8)
        evidence = upload_evidence(actor=self.inspector, receipt_id=PurchaseReceiptLine.objects.get(lot_id=self.lot_a).receipt_id,
                                   file=SimpleUploadedFile('limit.png', content, content_type='image/png'), purpose='DOCUMENT:DELIVERY_NOTE')
        self.assertEqual(evidence.size_bytes, limit)
        with self.assertRaises(ValidationError):
            upload_evidence(actor=self.inspector, receipt_id=evidence.receipt_id,
                            file=SimpleUploadedFile('too-large.png', content + b'0', content_type='image/png'), purpose='DOCUMENT:DELIVERY_NOTE')

    def test_retention_hold_longer_request_and_separate_document_duration(self):
        from .evidence_retention import preview_eligible
        from .qc import set_evidence_retention
        rule = configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=365,
                                   business_timezone='Asia/Ho_Chi_Minh', document_retention_days={'DELIVERY_NOTE': 365})
        discrepancy = record_discrepancy(actor=self.receiver, po_code=self.order.code, kind='WRONG_SKU',
                                        observed_sku='UNKNOWN', quantity='1', quantity_unit='cái', holding_location='Kệ giữ', description='Chờ xác minh')
        evidence = upload_evidence(actor=self.receiver, discrepancy_id=discrepancy.pk, purpose='DISCREPANCY',
                                   file=SimpleUploadedFile('label.png', b'\x89PNG\r\n\x1a\nproof', content_type='image/png'))
        now = timezone.now()
        evidence.uploaded_at = now - timedelta(days=400)
        evidence.save(update_fields=['uploaded_at'])
        self.assertFalse(preview_eligible(evidence, rule, now))
        resolve_discrepancy(actor=self.manager, discrepancy_id=discrepancy.pk, resolution='Đã xử lý')
        QCDiscrepancy.objects.filter(pk=discrepancy.pk).update(resolved_at=now - timedelta(days=400))
        evidence.refresh_from_db()
        self.assertTrue(preview_eligible(evidence, rule, now))
        with self.assertRaises(PermissionError):
            set_evidence_retention(actor=self.inspector, evidence_id=evidence.pk, hold=True, reason='Tranh chấp')
        evidence = set_evidence_retention(actor=self.manager, evidence_id=evidence.pk, hold=True, reason='Tranh chấp cần giữ')
        self.assertFalse(preview_eligible(evidence, rule, now))
        evidence = set_evidence_retention(actor=self.manager, evidence_id=evidence.pk, hold=False, reason='Yêu cầu giữ dài hơn', retain_until=(now + timedelta(days=90)).isoformat())
        self.assertFalse(preview_eligible(evidence, rule, now))
        evidence.retain_until = None
        evidence.purpose = 'DOCUMENT:INVOICE'
        self.assertFalse(preview_eligible(evidence, rule, now))
        rule.document_retention_days['INVOICE'] = 730
        self.assertFalse(preview_eligible(evidence, rule, now))
        self.assertTrue(preview_eligible(evidence, rule, now + timedelta(days=331)))
        self.assertTrue(AuditEntry.objects.filter(action='inventory.qc.evidence.retention_changed').exists())

    def test_receipt_evidence_stays_retained_until_all_received_lots_are_decided(self):
        from .evidence_retention import preview_eligible
        self.policy()
        rule = configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=365,
                                   business_timezone='Asia/Ho_Chi_Minh', document_retention_days={'DELIVERY_NOTE': 365})
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='4')
        self.checks(part)
        decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Kiem thu lo A')
        evidence = QCEvidence.objects.get(purpose='DOCUMENT:DELIVERY_NOTE', lot__isnull=True)
        old = timezone.now() - timedelta(days=400)
        QCEvidence.objects.filter(pk=evidence.pk).update(uploaded_at=old)
        QCDecision.objects.all().update(decided_at=old)
        evidence.refresh_from_db()
        self.assertFalse(preview_eligible(evidence, rule, timezone.now()))
        held = create_part(actor=self.inspector, lot_id=self.lot_b, quantity='2')
        self.assertFalse(preview_eligible(evidence, rule, timezone.now()))
        self.checks(held)
        decide_part(actor=self.inspector, part_id=held.pk, outcome='RELEASE', reason='Kiem thu lo B')
        self.assertFalse(preview_eligible(evidence, rule, timezone.now()))
        QCDecision.objects.all().update(decided_at=old)
        self.assertTrue(preview_eligible(evidence, rule, timezone.now()))

    def test_group_policy_waits_for_sales_group_and_scope_is_enforced(self):
        self.grant(self.outsider, StaffProfile.MANAGEMENT, [CONFIGURE], self.other)
        with self.assertRaises(PermissionError):
            configure_evidence(actor=self.outsider, max_file_bytes=1000, retention_days=10,
                               business_timezone="Asia/Ho_Chi_Minh")
        with self.assertRaises(ValidationError):
            self.policy(sku=None, group_code="NO-SALES-GROUP")


    def test_expired_exception_cannot_be_requested_approved_or_released(self):
        self.policy(min_days=200)
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone='Asia/Ho_Chi_Minh')
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='4')
        self.checks(part)
        proof = self.evidence(lot_id=self.lot_a, part_id=part.pk, purpose='EXCEPTION')
        expiry = part.lot.expires_on
        request = request_expiry_exception(actor=self.inspector, part_id=part.pk, evidence_id=proof.pk, reason='Còn hạn dưới ngưỡng')
        with patch('inventory.qc.qc_today', return_value=expiry + timedelta(days=1)):
            with self.assertRaises(ValidationError):
                request_expiry_exception(actor=self.inspector, part_id=part.pk, evidence_id=proof.pk, reason='Đã quá hạn')
            with self.assertRaises(ValidationError):
                decide_expiry_exception(actor=self.manager, exception_id=request.pk, approved=True, reason='Không được vượt chặn')
        request.refresh_from_db()
        self.assertIsNone(request.approved)
        decide_expiry_exception(actor=self.manager, exception_id=request.pk, approved=True, reason='Còn hạn')
        ledger_count = StockLedgerEntry.objects.count()
        with patch('inventory.qc.qc_today', return_value=expiry + timedelta(days=1)):
            with self.assertRaises(ValidationError):
                decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Ngoại lệ cũ không vượt chặn')
        self.assertEqual(StockLedgerEntry.objects.count(), ledger_count)
        self.assertFalse(QCDecision.objects.exists())
        self.assertEqual(StockPosition.objects.get(lot_id=self.lot_a).quarantined, Decimal('4'))
        with patch('inventory.qc.qc_today', return_value=expiry):
            decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Ngày cuối còn hợp lệ và ngoại lệ đã duyệt')

    def test_policy_replacement_preserves_history_and_snapshot(self):
        from .qc import effective_policy
        old = self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone='Asia/Ho_Chi_Minh')
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='1')
        self.checks(part)
        decision = decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Theo bản cũ')
        snapshot = decision.policy_snapshot.copy()
        start = old.effective_from + timedelta(days=1)
        new = self.policy(min_days=90, effective_from=start.isoformat(), replaces_policy_id=old.pk, reason='Đổi ngưỡng từ ngày mai')
        old.refresh_from_db()
        self.assertEqual(old.effective_until, start - timedelta(days=1))
        self.assertEqual(effective_policy(part.lot.product, on_date=start).pk, new.pk)
        self.assertEqual(effective_policy(part.lot.product, on_date=start - timedelta(days=1)).pk, old.pk)
        decision.refresh_from_db()
        self.assertEqual(decision.policy_snapshot, snapshot)
        self.assertTrue(AuditEntry.objects.filter(action='inventory.qc.policy.superseded', target_id=str(old.pk), after_state__replacement_policy_id=new.pk).exists())
        with self.assertRaises(ValidationError):
            self.policy(effective_from=(start + timedelta(days=1)).isoformat(), replaces_policy_id=old.pk, reason='Yêu cầu cũ')

    def test_policy_replacement_rejects_retroactive_wrong_scope_and_unauthorized(self):
        old = self.policy()
        tomorrow = (old.effective_from + timedelta(days=1)).isoformat()
        for overrides in [dict(effective_from=old.effective_from.isoformat()), dict(reason=''), dict(replaces_policy_id=999999), dict(actor=self.inspector)]:
            args = dict(effective_from=tomorrow, replaces_policy_id=old.pk, reason='Thay chính sách') | overrides
            with self.assertRaises((ValidationError, PermissionError)):
                self.policy(**args)
        old.refresh_from_db()
        self.assertIsNone(old.effective_until)
        self.client.force_login(self.manager)
        response = self.client.post('/api/inventory/qc/', data=json.dumps(dict(action='create_policy', sku='QC-SKU', effective_from=tomorrow, expiry_mode='REQUIRED', min_remaining_days=60, na_allowed=[], required_document_types=['DELIVERY_NOTE'], replaces_policy_id=old.pk, reason='API thay chính sách')), content_type='application/json')
        self.assertEqual(response.status_code, 201)

    def test_scoped_quality_discrepancy_blocks_only_affected_part(self):
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone='Asia/Ho_Chi_Minh')
        good = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='3')
        affected = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='1')
        self.checks(good)
        self.checks(affected)
        item = record_discrepancy(actor=self.receiver, receipt_id=PurchaseReceiptLine.objects.get(lot_id=self.lot_a).receipt_id, lot_id=self.lot_a, part_id=affected.pk,
            kind='QUALITY', observed_sku='QC-SKU', quantity='1', quantity_unit=affected.lot.product.base_unit.code, holding_location='Cách ly', description='Bao bì hư ở phần xác định')
        decide_part(actor=self.inspector, part_id=good.pk, outcome='RELEASE', reason='Phần không liên quan đủ điều kiện')
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=affected.pk, outcome='RELEASE', reason='Còn sai lệch')
        with self.assertRaises(PermissionError):
            resolve_discrepancy(actor=self.receiver, discrepancy_id=item.pk, resolution='Tự xác nhận')
        with self.assertRaises(ValidationError):
            resolve_discrepancy(actor=self.manager, discrepancy_id=item.pk, resolution='Chưa có bằng chứng')
        self.evidence(lot_id=self.lot_a, part_id=affected.pk, purpose='DEFECT')
        resolve_discrepancy(actor=self.manager, discrepancy_id=item.pk, resolution='Đã đối chiếu và xác nhận xử lý')
        decide_part(actor=self.inspector, part_id=affected.pk, outcome='RELEASE', reason='Đủ toàn bộ điều kiện')
        self.assertEqual(StockPosition.objects.get(lot_id=self.lot_a).available, Decimal('4'))

    def test_shared_discrepancy_cannot_be_scoped_and_blocks_receipt(self):
        self.policy()
        configure_evidence(actor=self.manager, max_file_bytes=1000, retention_days=10, business_timezone='Asia/Ho_Chi_Minh')
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='4')
        self.checks(part)
        payload = dict(actor=self.receiver, receipt_id=PurchaseReceiptLine.objects.get(lot_id=self.lot_a).receipt_id, lot_id=self.lot_a, part_id=part.pk,
            kind='DOCUMENT', observed_sku='', quantity=None, holding_location='Trung tâm', description='Chứng từ chung thiếu xác nhận')
        with self.assertRaises(ValidationError):
            record_discrepancy(**payload)
        payload.update(part_id=None, lot_id=None)
        item = record_discrepancy(**payload)
        with self.assertRaises(ValidationError):
            decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Chứng từ chung chưa xong')
        self.client.force_login(self.inspector)
        row = next(row for row in self.client.get('/api/inventory/qc/').json()['discrepancies'] if row['id'] == item.pk)
        self.assertIsNone(row['part_id'])
        resolve_discrepancy(actor=self.manager, discrepancy_id=item.pk, resolution='Đã bổ sung xác nhận')
        decide_part(actor=self.inspector, part_id=part.pk, outcome='RELEASE', reason='Hồ sơ đầy đủ')

    def test_quality_part_must_match_lot_quantity_unit_and_pending_state(self):
        part = create_part(actor=self.inspector, lot_id=self.lot_a, quantity='1')
        args = dict(actor=self.receiver, receipt_id=PurchaseReceiptLine.objects.get(lot_id=self.lot_a).receipt_id, lot_id=self.lot_a, part_id=part.pk,
            kind='QUALITY', observed_sku='QC-SKU', quantity='1', quantity_unit=part.lot.product.base_unit.code,
            holding_location='Kệ cách ly', description='Phạm vi lỗi')
        for overrides in [dict(lot_id=self.lot_b), dict(quantity='2'), dict(quantity_unit='WRONG'), dict(kind='SHORTAGE'), dict(actor=self.outsider)]:
            with self.assertRaises((ValidationError, PermissionError)):
                record_discrepancy(**(args | overrides))
        self.assertFalse(QCDiscrepancy.objects.exists())

    def test_replacement_rolls_back_if_future_policy_conflicts(self):
        from .models import QCPolicyVersion
        old = self.policy()
        future = old.effective_from + timedelta(days=10)
        QCPolicyVersion.objects.create(product=self.product, version=2, effective_from=future,
            expiry_mode='REQUIRED', min_remaining_days=60, na_allowed=[], required_document_types=['DELIVERY_NOTE'], created_by=self.manager)
        with self.assertRaises(ValidationError):
            self.policy(effective_from=(future + timedelta(days=1)).isoformat(), replaces_policy_id=old.pk, reason='Không được thay sai phiên bản')
        old.refresh_from_db()
        self.assertIsNone(old.effective_until)
        other = Product.objects.create(sku='QC-SKU-OTHER', name='Khác', base_unit=self.product.base_unit, quantity_step=Decimal('1'))
        with self.assertRaises(ValidationError):
            self.policy(sku=other.sku, effective_from=(future + timedelta(days=1)).isoformat(), replaces_policy_id=old.pk, reason='Không được thay sai SKU')
