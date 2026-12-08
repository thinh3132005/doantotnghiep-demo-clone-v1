import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from access_audit.models import (
    AuditEntry,
    StaffActionGrant,
    StaffLocationGrant,
    StaffProfile,
    StaffProfileGrant,
)
from sales.models import Product, UnitOfMeasure

from .models import (
    PurchaseOrder,
    PurchaseOrderLine,
    StockLocation,
    Supplier,
    SupplierPriceVersion,
)
from .permissions import (
    APPROVE_PO_ACTION,
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
)
from .supplier_prices import (
    approve_supplier_price,
    reject_supplier_price,
    withdraw_supplier_price_submission,
)


class SupplierPriceWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = get_user_model()
        cls.buyer = user.objects.create_user(username="price-buyer", password="pass")
        cls.approver = user.objects.create_user(username="price-approver", password="pass")
        cls.po_only_manager = user.objects.create_user(username="po-only-manager", password="pass")
        cls.price_only_manager = user.objects.create_user(username="price-only-manager", password="pass")
        cls.price_only_buyer = user.objects.create_user(username="price-only-buyer", password="pass")
        cls.self_approver = user.objects.create_user(username="price-self", password="pass")
        cls.outsider = user.objects.create_user(username="price-outsider", password="pass")
        cls.central = StockLocation.objects.create(
            code="PRICE-CENTRAL", name="Kho trung tâm", is_central=True
        )
        cls.supplier = Supplier.objects.create(code="NCC001", name="Nhà cung cấp một")
        cls.other_supplier = Supplier.objects.create(code="NCC002", name="Nhà cung cấp hai")
        unit = UnitOfMeasure.objects.create(code="PRICE-EA", name="Cái")
        cls.product = Product.objects.create(
            sku="SKU001", name="Sản phẩm một", base_unit=unit,
            quantity_step=Decimal("1"),
        )
        cls._grant(cls.buyer, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION)
        cls._grant(cls.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        cls._grant(cls.approver, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION)
        cls._grant(cls.approver, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION)
        cls._grant(cls.po_only_manager, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION)
        cls._grant(cls.price_only_manager, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION)
        cls._grant(cls.price_only_buyer, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION)
        cls._grant(cls.self_approver, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION)
        cls._grant(cls.self_approver, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION)
        StaffLocationGrant.objects.create(user=cls.po_only_manager, location=cls.central)

    @staticmethod
    def _grant(user, profile, action):
        profile_grant, _ = StaffProfileGrant.objects.get_or_create(user=user, profile=profile)
        StaffActionGrant.objects.get_or_create(profile_grant=profile_grant, action_code=action)

    def price_data(self, **overrides):
        today = timezone.now().date()
        data = {
            "supplier_code": "NCC001",
            "sku": "SKU001",
            "version": "V-2026-01",
            "unit_price": "8000.000000",
            "valid_from": today.isoformat(),
            "valid_to": (today + timedelta(days=14)).isoformat(),
            "reason": "Bảng giá theo thỏa thuận nhà cung cấp",
        }
        data.update(overrides)
        return data

    def post_json(self, user, url, payload):
        self.client.force_login(user)
        return self.client.post(url, json.dumps(payload), content_type="application/json")

    def put_json(self, user, url, payload):
        self.client.force_login(user)
        return self.client.put(url, json.dumps(payload), content_type="application/json")

    def make_approved_price(self, *, supplier=None, start=None, end=None, version="APPROVED", amount="8000"):
        now = timezone.now()
        supplier = supplier or self.supplier
        start = start or now.date()
        return SupplierPriceVersion.objects.create(
            supplier=supplier,
            product=self.product,
            version=version,
            unit_price=Decimal(amount),
            valid_from=start,
            valid_to=end,
            status=SupplierPriceVersion.Status.APPROVED,
            created_by=self.buyer,
            submitted_by=self.buyer,
            submitted_at=now,
            approved_by=self.approver,
            approved_at=now,
        )

    def create_and_submit(self, *, user=None, data=None):
        user = user or self.buyer
        response = self.post_json(
            user, "/api/inventory/supplier-price-versions/", data or self.price_data()
        )
        self.assertEqual(response.status_code, 201, response.content)
        price = response.json()
        submitted = self.post_json(
            user,
            f"/api/inventory/supplier-price-versions/{price['id']}/submit/",
            {"reason": "Đã kiểm tra nội dung và gửi duyệt"},
        )
        self.assertEqual(submitted.status_code, 200, submitted.content)
        return price["id"]

    def test_price_actions_are_independent_and_server_enforced(self):
        self.assertEqual(
            self.post_json(
                self.outsider,
                "/api/inventory/supplier-price-versions/",
                self.price_data(),
            ).status_code,
            403,
        )
        created = self.post_json(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            self.price_data(),
        )
        self.assertEqual(created.status_code, 201, created.content)
        price_id = created.json()["id"]
        self.assertEqual(
            self.post_json(
                self.po_only_manager,
                f"/api/inventory/supplier-price-versions/{price_id}/approve/",
                {"reason": "Không có quyền duyệt bảng giá"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/inventory/supplier-price-versions/").status_code,
            403,
        )

    def test_price_only_grants_do_not_include_po_or_supplier_mutation(self):
        self.client.force_login(self.price_only_buyer)
        session = self.client.get("/api/admin/session/").json()
        self.assertIn("warehouse", session["areas"])
        self.assertIn(CREATE_SUPPLIER_PRICE_ACTION, session["purchase_actions"])
        self.assertNotIn(CREATE_PO_ACTION, session["purchase_actions"])
        self.assertEqual(self.client.get("/api/inventory/suppliers/").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/inventory/suppliers/",
                json.dumps({"code": "NCC003", "name": "Không được tạo", "reason": "Thiếu quyền"}),
                content_type="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/inventory/purchase-orders/",
                json.dumps({}), content_type="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/inventory/purchase-orders/").status_code, 200)

        self.client.force_login(self.price_only_manager)
        self.assertIn(
            APPROVE_SUPPLIER_PRICE_ACTION,
            self.client.get("/api/admin/session/").json()["purchase_actions"],
        )
        self.assertEqual(
            self.client.post(
                "/api/inventory/purchase-orders/PO-X/approve/",
                json.dumps({"reason": "Không được duyệt PO"}),
                content_type="application/json",
            ).status_code,
            403,
        )
        self.client.force_login(self.po_only_manager)
        self.assertEqual(
            self.client.get("/api/inventory/supplier-price-versions/").status_code,
            403,
        )

    def test_admin_can_grant_only_the_matching_chain_profile(self):
        administrator = get_user_model().objects.create_user(username="price-access-admin", password="pass")
        StaffProfileGrant.objects.create(user=administrator, profile=StaffProfile.ADMINISTRATION)
        subject = get_user_model().objects.create_user(username="new-price-manager", password="pass")
        StaffProfileGrant.objects.create(user=subject, profile=StaffProfile.MANAGEMENT)
        self.client.force_login(administrator)
        grant = {
            "username": subject.username,
            "operation": "grant",
            "kind": "action",
            "profile": StaffProfile.MANAGEMENT,
            "action_code": APPROVE_SUPPLIER_PRICE_ACTION,
            "reason": "Phân công duyệt bảng giá cấp chuỗi",
        }
        response = self.client.post(
            "/api/admin/access/", json.dumps(grant), content_type="application/json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(
            StaffActionGrant.objects.filter(
                profile_grant__user=subject, action_code=APPROVE_SUPPLIER_PRICE_ACTION
            ).exists()
        )
        grant["profile"] = StaffProfile.PURCHASING
        self.assertEqual(
            self.client.post(
                "/api/admin/access/", json.dumps(grant), content_type="application/json"
            ).status_code,
            400,
        )

    def test_create_edit_submit_approve_and_audit_actor_timestamps(self):
        created = self.post_json(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            self.price_data(),
        )
        self.assertEqual(created.status_code, 201, created.content)
        price_id = created.json()["id"]
        self.assertEqual(created.json()["status"], SupplierPriceVersion.Status.DRAFT)
        self.assertEqual(created.json()["created_by"], self.buyer.username)
        self.assertIsNone(created.json()["approved_by"])

        revised = self.put_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/",
            self.price_data(unit_price="8100.000000", reason="Điều chỉnh theo báo giá mới"),
        )
        self.assertEqual(revised.status_code, 200, revised.content)
        self.assertEqual(revised.json()["unit_price"], "8100.000000")
        update_audit = AuditEntry.objects.get(
            action="inventory.supplier_price.updated", target_id=str(price_id)
        )
        self.assertEqual(update_audit.actor, self.buyer)
        self.assertEqual(update_audit.before_state["unit_price"], "8000.000000")
        self.assertEqual(update_audit.after_state["unit_price"], "8100.000000")

        submitted = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/submit/",
            {"reason": "Hoàn tất rà soát và gửi duyệt"},
        )
        self.assertEqual(submitted.status_code, 200, submitted.content)
        self.assertEqual(submitted.json()["status"], SupplierPriceVersion.Status.SUBMITTED)
        self.assertEqual(submitted.json()["submitted_by"], self.buyer.username)
        self.assertIsNotNone(submitted.json()["submitted_at"])

        approved = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{price_id}/approve/",
            {"reason": "Đã đối chiếu báo giá và thời hạn"},
        )
        self.assertEqual(approved.status_code, 200, approved.content)
        self.assertEqual(approved.json()["status"], SupplierPriceVersion.Status.APPROVED)
        self.assertEqual(approved.json()["approved_by"], self.approver.username)
        self.assertIsNotNone(approved.json()["approved_at"])
        self.assertEqual(
            AuditEntry.objects.filter(
                action__in=(
                    "inventory.supplier_price.created",
                    "inventory.supplier_price.updated",
                    "inventory.supplier_price.submitted",
                    "inventory.supplier_price.approved",
                ),
                target_id=str(price_id),
            ).count(),
            4,
        )
        approval_audit = AuditEntry.objects.get(
            action="inventory.supplier_price.approved", target_id=str(price_id)
        )
        self.assertEqual(approval_audit.requester, self.buyer)
        self.assertEqual(approval_audit.decision_maker, self.approver)

        self.assertEqual(
            self.put_json(
                self.buyer,
                f"/api/inventory/supplier-price-versions/{price_id}/",
                self.price_data(reason="Không được sửa sau gửi duyệt"),
            ).status_code,
            400,
        )

    def test_creator_cannot_self_approve_even_with_both_price_actions(self):
        price_id = self.create_and_submit(user=self.self_approver)
        response = self.post_json(
            self.self_approver,
            f"/api/inventory/supplier-price-versions/{price_id}/approve/",
            {"reason": "Tự duyệt"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            SupplierPriceVersion.objects.get(pk=price_id).status,
            SupplierPriceVersion.Status.SUBMITTED,
        )

    def test_creator_cannot_self_reject_even_with_both_price_actions(self):
        price_id = self.create_and_submit(user=self.self_approver)
        response = self.post_json(
            self.self_approver,
            f"/api/inventory/supplier-price-versions/{price_id}/reject/",
            {"reason": "Tự từ chối"},
        )
        self.assertEqual(response.status_code, 403)
        price = SupplierPriceVersion.objects.get(pk=price_id)
        self.assertEqual(price.status, SupplierPriceVersion.Status.SUBMITTED)
        self.assertIsNone(price.rejected_by_id)
        self.assertIsNone(price.rejected_at)
        self.assertEqual(price.rejection_reason, "")
        self.assertFalse(
            AuditEntry.objects.filter(
                target_kind="supplier_price_version",
                target_id=str(price_id),
                action="inventory.supplier_price.rejected",
            ).exists()
        )

    def test_creator_can_withdraw_pending_price_then_edit_and_resubmit(self):
        price_id = self.create_and_submit()
        withdrawn = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/withdraw/",
            {},
        )
        self.assertEqual(withdrawn.status_code, 200, withdrawn.content)
        self.assertEqual(withdrawn.json()["status"], SupplierPriceVersion.Status.DRAFT)
        self.assertIsNone(withdrawn.json()["submitted_by"])
        self.assertIsNone(withdrawn.json()["submitted_at"])

        audit = AuditEntry.objects.get(
            action="inventory.supplier_price.withdrawn", target_id=str(price_id)
        )
        self.assertEqual(audit.actor, self.buyer)
        self.assertEqual(audit.requester, self.buyer)
        self.assertIsNone(audit.decision_maker)
        self.assertIsNotNone(audit.occurred_at)
        self.assertEqual(audit.before_state["status"], SupplierPriceVersion.Status.SUBMITTED)
        self.assertEqual(audit.after_state["status"], SupplierPriceVersion.Status.DRAFT)

        edited = self.put_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/",
            self.price_data(unit_price="8200", reason="Điều chỉnh sau khi rút duyệt"),
        )
        self.assertEqual(edited.status_code, 200, edited.content)
        resent = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/submit/",
            {"reason": "Gửi duyệt lại sau chỉnh sửa"},
        )
        self.assertEqual(resent.status_code, 200, resent.content)
        self.assertEqual(resent.json()["status"], SupplierPriceVersion.Status.SUBMITTED)
        self.assertEqual(resent.json()["submitted_by"], self.buyer.username)

    def test_another_price_creator_cannot_withdraw_pending_price(self):
        price_id = self.create_and_submit()
        response = self.post_json(
            self.price_only_buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/withdraw/",
            {},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            SupplierPriceVersion.objects.get(pk=price_id).status,
            SupplierPriceVersion.Status.SUBMITTED,
        )

    def test_manager_can_reject_with_reason_and_audit_keeps_record(self):
        price_id = self.create_and_submit()
        missing_reason = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{price_id}/reject/",
            {"reason": "  "},
        )
        self.assertEqual(missing_reason.status_code, 400)

        response = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{price_id}/reject/",
            {"reason": "Đề nghị cập nhật thời hạn hiệu lực"},
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], SupplierPriceVersion.Status.REJECTED)
        self.assertEqual(response.json()["rejected_by"], self.approver.username)
        self.assertIsNotNone(response.json()["rejected_at"])
        self.assertEqual(response.json()["rejection_reason"], "Đề nghị cập nhật thời hạn hiệu lực")

        price = SupplierPriceVersion.objects.get(pk=price_id)
        self.assertEqual(price.status, SupplierPriceVersion.Status.REJECTED)
        self.assertEqual(price.rejected_by, self.approver)
        self.assertEqual(price.rejection_reason, "Đề nghị cập nhật thời hạn hiệu lực")
        audit = AuditEntry.objects.get(
            action="inventory.supplier_price.rejected", target_id=str(price_id)
        )
        self.assertEqual(audit.actor, self.approver)
        self.assertEqual(audit.requester, self.buyer)
        self.assertEqual(audit.decision_maker, self.approver)
        self.assertEqual(audit.reason, price.rejection_reason)
        self.assertIsNotNone(audit.occurred_at)
        detail = self.client.get(f"/api/inventory/supplier-price-versions/{price_id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["rejection_reason"], price.rejection_reason)

    def test_rejection_requires_price_approval_permission(self):
        price_id = self.create_and_submit()
        response = self.post_json(
            self.po_only_manager,
            f"/api/inventory/supplier-price-versions/{price_id}/reject/",
            {"reason": "Không có quyền duyệt bảng giá"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            SupplierPriceVersion.objects.get(pk=price_id).status,
            SupplierPriceVersion.Status.SUBMITTED,
        )

    def test_approved_price_cannot_be_withdrawn_or_rejected(self):
        price_id = self.create_and_submit()
        approved = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{price_id}/approve/",
            {"reason": "Đã xác nhận phiên bản"},
        )
        self.assertEqual(approved.status_code, 200, approved.content)
        withdrawn = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/withdraw/",
            {},
        )
        rejected = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{price_id}/reject/",
            {"reason": "Không được thay đổi bản đã duyệt"},
        )
        self.assertEqual(withdrawn.status_code, 400)
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            SupplierPriceVersion.objects.get(pk=price_id).status,
            SupplierPriceVersion.Status.APPROVED,
        )
        self.assertFalse(AuditEntry.objects.filter(
            target_id=str(price_id),
            action__in=("inventory.supplier_price.withdrawn", "inventory.supplier_price.rejected"),
        ).exists())

    def test_creator_can_create_new_draft_from_rejected_version(self):
        price_id = self.create_and_submit()
        self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{price_id}/reject/",
            {"reason": "Cần cập nhật giá"},
        )
        new_version = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/draft-from-rejected/",
            self.price_data(version="V-2026-01-REV1", unit_price="8050"),
        )
        self.assertEqual(new_version.status_code, 201, new_version.content)
        draft = SupplierPriceVersion.objects.get(pk=new_version.json()["id"])
        self.assertEqual(draft.status, SupplierPriceVersion.Status.DRAFT)
        self.assertEqual(draft.created_by, self.buyer)
        self.assertEqual(draft.version, "V-2026-01-REV1")
        self.assertEqual(draft.unit_price, Decimal("8050"))
        self.assertEqual(
            SupplierPriceVersion.objects.get(pk=price_id).status,
            SupplierPriceVersion.Status.REJECTED,
        )
        audit = AuditEntry.objects.get(
            action="inventory.supplier_price.copied_from_rejected",
            target_id=str(draft.pk),
        )
        self.assertEqual(audit.after_state["source_rejected_version_id"], price_id)

    def test_only_rejected_price_creator_can_copy_and_only_rejected_can_be_copied(self):
        price_id = self.create_and_submit()
        wrong_state = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/draft-from-rejected/",
            self.price_data(version="WRONG-STATE"),
        )
        self.assertEqual(wrong_state.status_code, 400)
        self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{price_id}/reject/",
            {"reason": "Cần sửa"},
        )
        other_creator = self.post_json(
            self.price_only_buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/draft-from-rejected/",
            self.price_data(version="OTHER-COPY"),
        )
        self.assertEqual(other_creator.status_code, 403)

    def test_bad_price_sku_dates_and_missing_reason_are_rejected(self):
        invalid = (
            self.price_data(unit_price="0"),
            self.price_data(unit_price="12.1234567"),
            self.price_data(sku="SKU-UNKNOWN"),
            self.price_data(valid_from="2026-02-30"),
            self.price_data(valid_to="2026-01-01"),
        )
        for payload in invalid:
            with self.subTest(payload=payload):
                response = self.post_json(
                    self.buyer, "/api/inventory/supplier-price-versions/", payload
                )
                self.assertEqual(response.status_code, 400)
        no_reason = self.post_json(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            self.price_data(reason=""),
        )
        self.assertEqual(no_reason.status_code, 400)
        self.assertFalse(SupplierPriceVersion.objects.exists())

    def test_inclusive_date_overlap_is_blocked_but_adjacent_ranges_are_allowed(self):
        today = timezone.now().date()
        self.make_approved_price(
            start=today, end=today + timedelta(days=14), version="A", amount="8000"
        )
        adjacent = self.post_json(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            self.price_data(
                version="B", unit_price="8500", valid_from=(today + timedelta(days=15)).isoformat(),
                valid_to=(today + timedelta(days=30)).isoformat(),
            ),
        )
        self.assertEqual(adjacent.status_code, 201, adjacent.content)
        submitted = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{adjacent.json()['id']}/submit/",
            {"reason": "Bắt đầu vào ngày kế tiếp"},
        )
        self.assertEqual(submitted.status_code, 200, submitted.content)

        overlapping = self.post_json(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            self.price_data(
                version="C", unit_price="8600", valid_from=(today + timedelta(days=10)).isoformat(),
                valid_to=(today + timedelta(days=20)).isoformat(),
            ),
        )
        self.assertEqual(overlapping.status_code, 201, overlapping.content)
        response = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{overlapping.json()['id']}/submit/",
            {"reason": "Gửi phiên bản bị chồng lấn"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("chồng lấn", response.json()["detail"])
        self.assertEqual(
            SupplierPriceVersion.objects.get(pk=overlapping.json()["id"]).status,
            SupplierPriceVersion.Status.DRAFT,
        )

    def test_same_sku_can_have_overlapping_dates_at_different_suppliers(self):
        today = timezone.now().date()
        self.make_approved_price(start=today, end=today + timedelta(days=5), version="NCC1")
        created = self.post_json(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            self.price_data(supplier_code="NCC002", version="NCC2"),
        )
        self.assertEqual(created.status_code, 201, created.content)
        submitted = self.post_json(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{created.json()['id']}/submit/",
            {"reason": "Nguồn giá của nhà cung cấp khác"},
        )
        self.assertEqual(submitted.status_code, 200, submitted.content)

    def test_approval_rechecks_overlap_created_after_submission(self):
        first_id = self.create_and_submit(data=self.price_data(version="RACE-A"))
        second_id = self.create_and_submit(data=self.price_data(version="RACE-B"))
        first = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{first_id}/approve/",
            {"reason": "Duyệt trước"},
        )
        self.assertEqual(first.status_code, 200, first.content)
        second = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{second_id}/approve/",
            {"reason": "Phải bị chặn khi duyệt lại xung đột"},
        )
        self.assertEqual(second.status_code, 400)
        self.assertEqual(
            SupplierPriceVersion.objects.get(pk=second_id).status,
            SupplierPriceVersion.Status.SUBMITTED,
        )

    def test_expired_and_unapproved_price_cannot_create_po(self):
        today = timezone.now().date()
        expired = self.make_approved_price(
            start=today - timedelta(days=10), end=today - timedelta(days=1),
            version="EXPIRED", amount="7900",
        )
        self.client.force_login(self.buyer)
        expired_create = self.client.post(
            "/api/inventory/purchase-orders/",
            json.dumps({
                "code": "PO-EXPIRED", "supplier_code": "NCC001", "reason": "Giá hết hạn",
                "lines": [{"sku": "SKU001", "quantity": "1", "price_version_id": expired.pk}],
            }),
            content_type="application/json",
        )
        self.assertEqual(expired_create.status_code, 400)

        draft = self.post_json(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            self.price_data(version="UNAPPROVED"),
        )
        unapproved_create = self.client.post(
            "/api/inventory/purchase-orders/",
            json.dumps({
                "code": "PO-UNAPPROVED", "supplier_code": "NCC001", "reason": "Giá nháp",
                "lines": [{"sku": "SKU001", "quantity": "1", "price_version_id": draft.json()["id"]}],
            }),
            content_type="application/json",
        )
        self.assertEqual(unapproved_create.status_code, 400)
        self.assertFalse(PurchaseOrder.objects.exists())

    def test_po_created_at_valid_price_keeps_snapshot_after_next_version_is_approved(self):
        today = timezone.now().date()
        first_price = self.make_approved_price(
            start=today, end=today, version="ONE-DAY", amount="8000"
        )
        self.client.force_login(self.buyer)
        created = self.client.post(
            "/api/inventory/purchase-orders/",
            json.dumps({
                "code": "PO-SNAPSHOT", "supplier_code": "NCC001", "reason": "Lập theo giá ngày hiện tại",
                "lines": [{"sku": "SKU001", "quantity": "2", "price_version_id": first_price.pk}],
            }),
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        line = PurchaseOrderLine.objects.get(order__code="PO-SNAPSHOT")
        self.assertEqual(line.unit_price, Decimal("8000"))

        next_start = today + timedelta(days=1)
        next_id = self.create_and_submit(data=self.price_data(
            version="NEXT", unit_price="8500", valid_from=next_start.isoformat(),
            valid_to=(next_start + timedelta(days=10)).isoformat(),
        ))
        approved = self.post_json(
            self.approver,
            f"/api/inventory/supplier-price-versions/{next_id}/approve/",
            {"reason": "Bảng giá giai đoạn tiếp theo không chồng lấn"},
        )
        self.assertEqual(approved.status_code, 200, approved.content)

        next_day = timezone.now() + timedelta(days=1)
        with patch("inventory.purchasing.timezone.now", return_value=next_day):
            po_approved = self.post_json(
                self.approver,
                "/api/inventory/purchase-orders/PO-SNAPSHOT/approve/",
                {"reason": "Duyệt PO đã lập theo phiên bản cũ"},
            )
        self.assertEqual(po_approved.status_code, 200, po_approved.content)
        line.refresh_from_db()
        self.assertEqual(line.unit_price, Decimal("8000"))
        self.assertEqual(line.price_version_id, first_price.pk)


class ConcurrentSupplierPriceApprovalTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        user = get_user_model()
        self.buyer = user.objects.create_user(username="concurrent-buyer", password="pass")
        self.approver_one = user.objects.create_user(username="approver-one", password="pass")
        self.approver_two = user.objects.create_user(username="approver-two", password="pass")
        profile = StaffProfileGrant.objects.create(
            user=self.buyer, profile=StaffProfile.PURCHASING
        )
        StaffActionGrant.objects.create(
            profile_grant=profile, action_code=CREATE_SUPPLIER_PRICE_ACTION
        )
        for approver in (self.approver_one, self.approver_two):
            profile = StaffProfileGrant.objects.create(
                user=approver, profile=StaffProfile.MANAGEMENT
            )
            StaffActionGrant.objects.create(
                profile_grant=profile, action_code=APPROVE_SUPPLIER_PRICE_ACTION
            )
        self.supplier = Supplier.objects.create(code="CONCURRENT", name="Nhà cung cấp đồng thời")
        unit = UnitOfMeasure.objects.create(code="CONCURRENT-EA", name="Cái")
        self.product = Product.objects.create(
            sku="CONCURRENT-SKU", name="Sản phẩm kiểm thử", base_unit=unit,
            quantity_step=Decimal("1"),
        )
        today = timezone.now().date()
        self.price_ids = []
        for version in ("CONCURRENT-A", "CONCURRENT-B"):
            created = self.client_for(self.buyer).post(
                "/api/inventory/supplier-price-versions/",
                json.dumps({
                    "supplier_code": self.supplier.code,
                    "sku": self.product.sku,
                    "version": version,
                    "unit_price": "100.000000",
                    "valid_from": today.isoformat(),
                    "valid_to": (today + timedelta(days=7)).isoformat(),
                    "reason": "Tạo bản nháp kiểm thử đồng thời",
                }),
                content_type="application/json",
            )
            self.assertEqual(created.status_code, 201, created.content)
            price_id = created.json()["id"]
            submitted = self.client_for(self.buyer).post(
                f"/api/inventory/supplier-price-versions/{price_id}/submit/",
                json.dumps({"reason": "Gửi kiểm thử đồng thời"}),
                content_type="application/json",
            )
            self.assertEqual(submitted.status_code, 200, submitted.content)
            self.price_ids.append(price_id)

    @staticmethod
    def client_for(user):
        from django.test import Client

        client = Client()
        client.force_login(user)
        return client

    def test_only_one_simultaneous_overlapping_approval_succeeds(self):
        barrier = threading.Barrier(2)
        approver_ids = [self.approver_one.pk, self.approver_two.pk]

        def approve(index):
            close_old_connections()
            try:
                approver = get_user_model().objects.get(pk=approver_ids[index])
                barrier.wait(timeout=10)
                try:
                    approve_supplier_price(
                        actor=approver,
                        price_id=self.price_ids[index],
                        reason="Phê duyệt đồng thời",
                    )
                    return "approved"
                except ValidationError as error:
                    return ("blocked", error.messages[0])
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(approve, (0, 1)))
        self.assertEqual(results.count("approved"), 1, results)
        blocked = [result for result in results if isinstance(result, tuple)]
        self.assertEqual(len(blocked), 1, results)
        self.assertIn("chồng lấn", blocked[0][1])
        self.assertEqual(
            SupplierPriceVersion.objects.filter(status=SupplierPriceVersion.Status.APPROVED).count(),
            1,
        )
        self.assertEqual(
            SupplierPriceVersion.objects.filter(status=SupplierPriceVersion.Status.SUBMITTED).count(),
            1,
        )

    def test_withdraw_reject_and_approve_race_has_one_consistent_transition(self):
        price_id = self.price_ids[0]
        operations = (
            ("withdraw", self.buyer),
            ("reject", self.approver_one),
            ("approve", self.approver_two),
        )
        barrier = threading.Barrier(len(operations))

        def decide(operation, user_id):
            close_old_connections()
            try:
                actor = get_user_model().objects.get(pk=user_id)
                barrier.wait(timeout=10)
                try:
                    if operation == "withdraw":
                        withdraw_supplier_price_submission(actor=actor, price_id=price_id)
                    elif operation == "reject":
                        reject_supplier_price(
                            actor=actor, price_id=price_id, reason="Không đạt rà soát đồng thời"
                        )
                    else:
                        approve_supplier_price(
                            actor=actor, price_id=price_id, reason="Đạt rà soát đồng thời"
                        )
                    return operation
                except (ValidationError, PermissionError):
                    return "blocked"
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=len(operations)) as executor:
            results = list(executor.map(lambda item: decide(item[0], item[1].pk), operations))

        winners = [result for result in results if result != "blocked"]
        self.assertEqual(len(winners), 1, results)
        winner = winners[0]
        expected = {
            "withdraw": SupplierPriceVersion.Status.DRAFT,
            "reject": SupplierPriceVersion.Status.REJECTED,
            "approve": SupplierPriceVersion.Status.APPROVED,
        }[winner]
        price = SupplierPriceVersion.objects.get(pk=price_id)
        self.assertEqual(price.status, expected)
        transition_actions = {
            "withdraw": "inventory.supplier_price.withdrawn",
            "reject": "inventory.supplier_price.rejected",
            "approve": "inventory.supplier_price.approved",
        }
        events = AuditEntry.objects.filter(
            target_id=str(price_id), action__in=tuple(transition_actions.values())
        )
        self.assertEqual(events.count(), 1)
        event = events.get()
        self.assertEqual(event.action, transition_actions[winner])
        if winner == "withdraw":
            self.assertIsNone(price.submitted_by_id)
            self.assertIsNone(price.submitted_at)
            self.assertIsNone(event.decision_maker_id)
        elif winner == "reject":
            self.assertIsNotNone(price.rejected_by_id)
            self.assertIsNotNone(price.rejected_at)
            self.assertTrue(price.rejection_reason)
            self.assertEqual(event.decision_maker_id, price.rejected_by_id)
        else:
            self.assertIsNotNone(price.approved_by_id)
            self.assertIsNotNone(price.approved_at)
            self.assertEqual(event.decision_maker_id, price.approved_by_id)
