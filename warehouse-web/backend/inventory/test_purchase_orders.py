import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant, WarehouseAccess
from sales.models import Product, UnitOfMeasure

from .models import PurchaseOrder, PurchaseOrderLine, StockLedgerEntry, StockLocation, StockPosition, Supplier, SupplierPriceVersion
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION
from .warehouse_access import DEFAULT_ACTIONS, MANAGER


class PurchaseOrderPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.central = StockLocation.objects.create(code="CENTRAL", name="Kho trung tâm", is_central=True)
        cls.supplier = Supplier.objects.create(code="SUP-1", name="Nhà cung cấp")
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        cls.product = Product.objects.create(sku="SKU-1", name="Sản phẩm", base_unit=unit, quantity_step=Decimal("1"))
        user = get_user_model()
        cls.buyer = user.objects.create_user(username="buyer", password="pass")
        cls.manager = user.objects.create_user(username="manager", password="pass")
        cls.outsider = user.objects.create_user(username="outsider", password="pass")
        approved_at = timezone.now()
        cls.price = SupplierPriceVersion.objects.create(
            supplier=cls.supplier, product=cls.product, version="V1",
            unit_price=Decimal("12.500000"), valid_from=timezone.now().date() - timedelta(days=1),
            valid_to=timezone.now().date() + timedelta(days=1),
            status=SupplierPriceVersion.Status.APPROVED,
            created_by=cls.manager, submitted_by=cls.manager, submitted_at=approved_at,
            approved_by=cls.manager, approved_at=approved_at,
        )

    def grant(self, user, profile, action):
        profile_grant = StaffProfileGrant.objects.create(user=user, profile=profile)
        StaffActionGrant.objects.create(profile_grant=profile_grant, action_code=action)

    def data(self, **overrides):
        payload = {
            "code": "PO-1", "supplier_code": "SUP-1", "reason": "Bổ sung hàng",
            "lines": [{"sku": "SKU-1", "quantity": "3", "price_version_id": self.price.pk}],
        }
        payload.update(overrides)
        return json.dumps(payload)

    def create(self, user, **overrides):
        self.client.force_login(user)
        return self.client.post(
            "/api/inventory/purchase-orders/", self.data(**overrides),
            content_type="application/json",
        )

    def approve(self, user, code="PO-1"):
        self.client.force_login(user)
        return self.client.post(
            f"/api/inventory/purchase-orders/{code}/approve/",
            json.dumps({"reason": "Đã kiểm tra giá và nhu cầu"}), content_type="application/json",
        )

    def test_create_requires_chain_grant_not_central_location_or_superuser(self):
        self.assertEqual(self.client.post("/api/inventory/purchase-orders/", self.data(), content_type="application/json").status_code, 403)
        self.assertEqual(self.create(self.outsider).status_code, 403)
        StaffLocationGrant.objects.create(user=self.outsider, location=self.central)
        self.assertEqual(self.create(self.outsider).status_code, 403)
        self.grant(self.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        result = self.create(self.buyer)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["lines"][0]["unit_price"], "12.500000")
        self.assertEqual(PurchaseOrder.objects.count(), 1)
        self.assertEqual((StockPosition.objects.count(), StockLedgerEntry.objects.count()), (0, 0))

    def test_approve_requires_separate_chain_grant_and_different_person(self):
        self.grant(self.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        self.assertEqual(self.create(self.buyer).status_code, 201)
        self.assertEqual(self.approve(self.outsider).status_code, 403)
        self.grant(self.manager, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION)
        self.assertEqual(self.approve(self.manager).status_code, 200)
        order = PurchaseOrder.objects.get(code="PO-1")
        self.assertEqual(order.status, PurchaseOrder.Status.APPROVED)
        self.assertEqual(order.approved_by, self.manager)
        self.assertEqual(self.approve(self.manager).status_code, 400)
        self.assertEqual(AuditEntry.objects.filter(action="inventory.po.approved").count(), 1)
        self.assertEqual((StockPosition.objects.count(), StockLedgerEntry.objects.count()), (0, 0))
        with self.assertRaises(ValidationError):
            order.save()

    def test_creator_cannot_approve_even_with_both_roles_and_chain_actions(self):
        self.grant(self.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        manager_grant = StaffProfileGrant.objects.create(user=self.buyer, profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=manager_grant, action_code=APPROVE_PO_ACTION)
        self.assertEqual(self.create(self.buyer).status_code, 201)
        self.assertEqual(self.approve(self.buyer).status_code, 403)
        self.assertEqual(PurchaseOrder.objects.get(code="PO-1").status, PurchaseOrder.Status.DRAFT)

    def test_single_warehouse_manager_role_needs_a_second_manager_to_approve(self):
        for user in (self.buyer, self.manager):
            WarehouseAccess.objects.create(user=user, role=MANAGER,
                                           actions=sorted(DEFAULT_ACTIONS[MANAGER]))
        self.assertEqual(self.create(self.buyer).status_code, 201)
        self.assertEqual(self.approve(self.buyer).status_code, 403)
        self.assertEqual(self.approve(self.manager).status_code, 200)
        self.assertEqual(PurchaseOrder.objects.get(code="PO-1").approved_by, self.manager)

    def test_central_manager_does_not_inherit_chain_approval(self):
        self.grant(self.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        StaffProfileGrant.objects.create(user=self.manager, profile=StaffProfile.MANAGEMENT)
        StaffLocationGrant.objects.create(user=self.manager, location=self.central)
        self.assertEqual(self.create(self.buyer).status_code, 201)
        self.assertEqual(self.approve(self.manager).status_code, 403)

    def test_bad_price_or_quantity_does_not_create_order(self):
        self.grant(self.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        self.assertEqual(self.create(self.buyer, lines=[{"sku": "SKU-1", "quantity": "0.5", "price_version_id": self.price.pk}]).status_code, 400)
        self.assertEqual(self.create(self.buyer, lines=[{"sku": "SKU-1", "quantity": "2", "price_version_id": self.price.pk + 999}]).status_code, 400)
        self.assertFalse(PurchaseOrder.objects.exists())

    def test_chain_reader_cannot_see_orders_without_grant(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get("/api/inventory/purchase-orders/").status_code, 403)
        self.grant(self.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        self.assertEqual(self.create(self.buyer).status_code, 201)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get("/api/inventory/purchase-orders/").status_code, 403)

    def test_administrator_grants_chain_action_without_location(self):
        administrator = get_user_model().objects.create_user(username="access-admin", password="pass")
        StaffProfileGrant.objects.create(user=administrator, profile=StaffProfile.ADMINISTRATION)
        StaffProfileGrant.objects.create(user=self.buyer, profile=StaffProfile.PURCHASING)
        self.client.force_login(administrator)
        grant = {
            "username": self.buyer.username, "operation": "grant", "kind": "action",
            "profile": StaffProfile.PURCHASING, "action_code": CREATE_PO_ACTION,
            "reason": "Phân công mua hàng cấp chuỗi",
        }
        response = self.client.post("/api/admin/access/", json.dumps(grant), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(StaffLocationGrant.objects.filter(user=self.buyer).exists())
        self.assertTrue(StaffActionGrant.objects.filter(profile_grant__user=self.buyer, action_code=CREATE_PO_ACTION).exists())
        self.client.force_login(self.buyer)
        self.assertIn("warehouse", self.client.get("/api/admin/session/").json()["areas"])
        self.assertEqual(self.client.get("/api/inventory/purchase-orders/").status_code, 200)

        self.client.force_login(administrator)
        grant["profile"] = StaffProfile.ADMINISTRATION
        self.assertEqual(self.client.post("/api/admin/access/", json.dumps(grant), content_type="application/json").status_code, 400)
