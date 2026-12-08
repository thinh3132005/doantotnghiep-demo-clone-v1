import json
import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.mail.backends.base import BaseEmailBackend
from django.test import TestCase, override_settings
from django.utils import timezone

from access_audit.models import AuditEntry, StaffActionGrant, StaffProfile, StaffProfileGrant
from sales.models import Product, UnitOfMeasure

from .models import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderSendAttempt,
    StockLedgerEntry,
    StockLocation,
    StockPosition,
    Supplier,
    SupplierPriceVersion,
)
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION, SEND_PO_ACTION
from .purchase_delivery import create_send_attempt


FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
PDF_SETTINGS = {
    "PO_BUYER_NAME": "Đơn vị thử nghiệm",
    "PO_BUYER_ADDRESS": "12 Đường Kiểm thử, Thành phố Hồ Chí Minh",
    "PO_BUYER_PHONE": "0900000000",
    "PO_BUYER_EMAIL": "purchasing@example.invalid",
    "PO_BUYER_TAX_CODE": "TEST-123",
    "DEFAULT_FROM_EMAIL": "purchasing@example.invalid",
    "PO_DESTINATION_ADDRESS": "25 Đường Kho, TP. HCM",
    "PO_PDF_FONT_PATH": str(FONT_DIR / "DejaVuSans.ttf"),
    "PO_PDF_FONT_BOLD_PATH": str(FONT_DIR / "DejaVuSans-Bold.ttf"),
}


class RelayFailureBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise RuntimeError("test relay rejected message")


class UncertainRelayBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise ConnectionResetError("test connection closed after write")


@override_settings(**PDF_SETTINGS, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PurchaseOrderDeliveryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.central = StockLocation.objects.create(
            code="DELIVERY-CENTRAL", name="Kho trung tâm giao PO", address="25 Đường Kho, TP. HCM", is_central=True
        )
        cls.supplier = Supplier.objects.create(
            code="DELIVERY-SUPPLIER", name="Nhà cung cấp kiểm thử", email="orders@example.invalid",
            address="Địa chỉ nhà cung cấp", phone="0900000001", contact_name="Người nhận PO",
        )
        unit = UnitOfMeasure.objects.create(code="DELIVERY-EA", name="Cái")
        cls.product = Product.objects.create(
            sku="DELIVERY-SKU", name="Sản phẩm có dấu tiếng Việt", base_unit=unit,
            quantity_step=Decimal("1"),
        )
        user_model = get_user_model()
        cls.buyer = user_model.objects.create_user(username="delivery-buyer")
        cls.manager = user_model.objects.create_user(username="delivery-manager")
        cls.outsider = user_model.objects.create_user(username="delivery-outsider")
        cls._grant(cls.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        cls._grant(cls.buyer, StaffProfile.PURCHASING, SEND_PO_ACTION)
        cls._grant(cls.manager, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION)
        cls.price = SupplierPriceVersion.objects.create(
            supplier=cls.supplier, product=cls.product, version="DELIVERY-PRICE-01",
            unit_price=Decimal("15000.000000"), valid_from=timezone.localdate() - timedelta(days=1),
            valid_to=timezone.localdate() + timedelta(days=30), status=SupplierPriceVersion.Status.APPROVED,
            created_by=cls.buyer, approved_by=cls.manager, approved_at=timezone.now(),
        )

    @staticmethod
    def _grant(user, profile, action):
        profile_grant, _ = StaffProfileGrant.objects.get_or_create(user=user, profile=profile)
        StaffActionGrant.objects.get_or_create(profile_grant=profile_grant, action_code=action)

    def _post(self, user, path, payload=None):
        self.client.force_login(user)
        return self.client.post(
            path, json.dumps(payload or {}), content_type="application/json"
        )

    def _create_po(self, code="DELIVERY-PO-01", approve=True, creator=None):
        creator = creator or self.buyer
        response = self._post(creator, "/api/inventory/purchase-orders/", {
            "code": code, "supplier_code": self.supplier.code, "reason": "Bổ sung hàng kiểm thử",
            "requested_delivery_date": (timezone.localdate() + timedelta(days=10)).isoformat(),
            "notes": "Giao trong giờ hành chính",
            "lines": [{"sku": self.product.sku, "quantity": "2", "price_version_id": self.price.pk}],
        })
        self.assertEqual(response.status_code, 201, response.content)
        if approve:
            response = self._post(
                self.manager,
                f"/api/inventory/purchase-orders/{code}/approve/",
                {"reason": "Đã kiểm tra PO"},
            )
            self.assertEqual(response.status_code, 200, response.content)
        return code

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_approved_po_pdf_and_email_use_price_snapshot_and_do_not_change_stock(self):
        code = self._create_po()
        future_start = timezone.localdate() + timedelta(days=31)
        SupplierPriceVersion.objects.create(
            supplier=self.supplier, product=self.product, version="DELIVERY-PRICE-02",
            unit_price=Decimal("22000.000000"), valid_from=future_start,
            valid_to=future_start + timedelta(days=30), status=SupplierPriceVersion.Status.APPROVED,
            created_by=self.buyer, approved_by=self.manager, approved_at=timezone.now(),
        )
        self.client.force_login(self.buyer)
        pdf = self.client.get(f"/api/inventory/purchase-orders/{code}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF-"))

        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["send_status"], PurchaseOrderSendAttempt.Status.SENT)
        self.assertEqual(response.json()["lines"][0]["unit_price"], "15000.000000")
        self.assertEqual(response.json()["lines"][0]["line_total"], "30000.000000")
        self.assertEqual(len(response.json()["send_attempts"]), 1)
        from django.core import mail
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.supplier.email])
        self.assertEqual(mail.outbox[0].attachments[0][0], f"{code}.pdf")
        self.assertEqual(mail.outbox[0].attachments[0][2], "application/pdf")
        self.assertTrue(mail.outbox[0].attachments[0][1].startswith(b"%PDF-"))
        attempt = PurchaseOrderSendAttempt.objects.get(order__code=code)
        self.assertEqual(len(attempt.pdf_sha256), 64)
        line = PurchaseOrderLine.objects.get(order__code=code)
        self.assertEqual(line.unit_price, Decimal("15000.000000"))
        self.assertEqual((StockPosition.objects.count(), StockLedgerEntry.objects.count()), (0, 0))
        self.assertTrue(AuditEntry.objects.filter(action="inventory.po.email_sent").exists())

    def test_local_file_backend_writes_message_and_pdf_without_smtp(self):
        code = self._create_po()
        with tempfile.TemporaryDirectory() as inbox:
            with self.settings(
                EMAIL_BACKEND="django.core.mail.backends.filebased.EmailBackend",
                EMAIL_FILE_PATH=inbox,
            ):
                response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()["send_status"], PurchaseOrderSendAttempt.Status.SENT)
            mail_files = list(Path(inbox).glob("*.log"))
            self.assertEqual(len(mail_files), 1)
            message = mail_files[0].read_bytes()
            self.assertIn(b"Content-Type: application/pdf", message)
            self.assertIn(f"filename=\"{code}.pdf\"".encode(), message)

    def test_unapproved_po_cannot_be_sent(self):
        code = self._create_po(approve=False)
        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PurchaseOrderSendAttempt.objects.exists())

    def test_missing_or_invalid_supplier_email_is_rejected(self):
        code = self._create_po()
        self.supplier.email = ""
        self.supplier.save(update_fields=["email"])
        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PurchaseOrderSendAttempt.objects.exists())
        self.supplier.email = "not-an-email"
        self.supplier.save(update_fields=["email"])
        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 400)

    def test_missing_send_permission_is_rejected(self):
        code = self._create_po()
        response = self._post(self.outsider, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 403)
        manager_response = self._post(self.manager, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(manager_response.status_code, 403)
        self.assertFalse(PurchaseOrderSendAttempt.objects.exists())

        buyer_without_send = get_user_model().objects.create_user(username="buyer-without-send")
        self._grant(buyer_without_send, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        second_code = self._create_po(code="DELIVERY-PO-NO-SEND", creator=buyer_without_send)
        no_send_response = self._post(buyer_without_send, f"/api/inventory/purchase-orders/{second_code}/send/")
        self.assertEqual(no_send_response.status_code, 403)

    def test_admin_can_grant_send_action_to_chain_purchasing_profile(self):
        administrator = get_user_model().objects.create_user(username="delivery-access-admin")
        StaffProfileGrant.objects.create(user=administrator, profile=StaffProfile.ADMINISTRATION)
        StaffProfileGrant.objects.get_or_create(user=self.outsider, profile=StaffProfile.PURCHASING)
        self.client.force_login(administrator)
        response = self.client.post("/api/admin/access/", json.dumps({
            "username": self.outsider.username,
            "operation": "grant",
            "kind": "action",
            "profile": StaffProfile.PURCHASING,
            "action_code": SEND_PO_ACTION,
            "reason": "Phân công gửi PO cấp chuỗi",
        }), content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(StaffActionGrant.objects.filter(
            profile_grant__user=self.outsider,
            profile_grant__profile=StaffProfile.PURCHASING,
            action_code=SEND_PO_ACTION,
        ).exists())

    def test_duplicate_sent_or_active_send_is_blocked(self):
        code = self._create_po()
        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 200)
        duplicate = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(PurchaseOrderSendAttempt.objects.filter(order__code=code).count(), 1)

        second_code = self._create_po(code="DELIVERY-PO-02")
        create_send_attempt(actor=self.buyer, code=second_code)
        active_duplicate = self._post(self.buyer, f"/api/inventory/purchase-orders/{second_code}/send/")
        self.assertEqual(active_duplicate.status_code, 400)
        self.assertEqual(PurchaseOrderSendAttempt.objects.filter(order__code=second_code).count(), 1)

    @override_settings(EMAIL_BACKEND="inventory.test_purchase_delivery.RelayFailureBackend")
    def test_confirmed_failure_can_be_retried(self):
        code = self._create_po()
        failed = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(failed.status_code, 200)
        self.assertEqual(failed.json()["send_status"], PurchaseOrderSendAttempt.Status.FAILED)
        with self.settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            retried = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(retried.json()["send_status"], PurchaseOrderSendAttempt.Status.SENT)
        self.assertEqual(PurchaseOrderSendAttempt.objects.filter(order__code=code).count(), 2)

    @override_settings(EMAIL_BACKEND="inventory.test_purchase_delivery.UncertainRelayBackend")
    def test_uncertain_delivery_is_not_retried_automatically(self):
        code = self._create_po()
        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["send_status"], PurchaseOrderSendAttempt.Status.UNKNOWN)
        duplicate = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(PurchaseOrderSendAttempt.objects.filter(order__code=code).count(), 1)

    def test_supplier_response_is_append_only_audited_and_does_not_change_approved_po(self):
        code = self._create_po()
        self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        expected_date = (timezone.localdate() + timedelta(days=12)).isoformat()
        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/supplier-responses/", {
            "response_text": "Nhà cung cấp xác nhận đơn và lịch giao.",
            "expected_delivery_date": expected_date,
        })
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["supplier_responses"][0]["expected_delivery_date"], expected_date)
        self.assertTrue(AuditEntry.objects.filter(action="inventory.po.supplier_response_recorded").exists())
        order = PurchaseOrder.objects.get(code=code)
        self.assertEqual(order.status, PurchaseOrder.Status.APPROVED)
        self.assertEqual(PurchaseOrderLine.objects.get(order=order).unit_price, Decimal("15000.000000"))
        self.assertEqual((StockPosition.objects.count(), StockLedgerEntry.objects.count()), (0, 0))

    @override_settings(PO_BUYER_NAME="")
    def test_missing_company_identity_records_failed_send_and_prevents_fake_success(self):
        code = self._create_po()
        response = self._post(self.buyer, f"/api/inventory/purchase-orders/{code}/send/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["send_status"], PurchaseOrderSendAttempt.Status.FAILED)
        self.assertIn("PO_BUYER_NAME", response.json()["send_attempts"][0]["failure_detail"])
        self.assertFalse(AuditEntry.objects.filter(action="inventory.po.email_sent").exists())
