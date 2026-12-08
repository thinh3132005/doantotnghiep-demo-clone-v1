import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from access_audit.models import AuditEntry, StaffActionGrant, StaffProfile, StaffProfileGrant
from inventory.models import PurchaseOrder, PurchaseOrderLine, StockLedgerEntry, StockLocation, StockPosition
from inventory.permissions import (
    APPROVE_PO_ACTION,
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
)
from sales.models import Product, UnitOfMeasure


class SupplierToApprovedPurchaseOrderWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.central = StockLocation.objects.create(
            code="FLOW-CENTRAL", name="Kho trung tâm kiểm thử", is_central=True
        )
        unit = UnitOfMeasure.objects.create(code="FLOW-EA", name="Cái")
        cls.product = Product.objects.create(
            sku="FLOW-SKU", name="Sản phẩm quy trình", base_unit=unit,
            quantity_step=Decimal("1"),
        )
        user_model = get_user_model()
        cls.buyer = user_model.objects.create_user(username="flow-buyer")
        cls.manager = user_model.objects.create_user(username="flow-manager")
        cls._grant(cls.buyer, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION)
        cls._grant(cls.buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        cls._grant(cls.manager, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION)
        cls._grant(cls.manager, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION)

    @staticmethod
    def _grant(user, profile, action):
        profile_grant, _ = StaffProfileGrant.objects.get_or_create(user=user, profile=profile)
        StaffActionGrant.objects.get_or_create(profile_grant=profile_grant, action_code=action)

    def _post(self, user, path, payload):
        self.client.force_login(user)
        return self.client.post(path, json.dumps(payload), content_type="application/json")

    def test_supplier_price_and_po_lifecycle_completes_with_distinct_actors(self):
        supplier_response = self._post(
            self.buyer,
            "/api/inventory/suppliers/",
            {
                "code": "FLOW-SUPPLIER",
                "name": "Nhà cung cấp luồng kiểm thử",
                "contact_name": "Liên hệ",
                "email": "flow@example.invalid",
                "phone": "0900000001",
                "address": "Địa chỉ kiểm thử",
                "reason": "Tạo nhà cung cấp trong luồng mua hàng.",
            },
        )
        self.assertEqual(supplier_response.status_code, 201, supplier_response.content)

        today = timezone.localdate()
        price_response = self._post(
            self.buyer,
            "/api/inventory/supplier-price-versions/",
            {
                "supplier_code": "FLOW-SUPPLIER",
                "sku": "FLOW-SKU",
                "version": "FLOW-PRICE-01",
                "unit_price": "15000.000000",
                "valid_from": today.isoformat(),
                "valid_to": (today + timedelta(days=14)).isoformat(),
                "reason": "Lập bảng giá kiểm thử.",
            },
        )
        self.assertEqual(price_response.status_code, 201, price_response.content)
        price_id = price_response.json()["id"]
        submit_response = self._post(
            self.buyer,
            f"/api/inventory/supplier-price-versions/{price_id}/submit/",
            {"reason": "Gửi bảng giá kiểm thử đi duyệt."},
        )
        self.assertEqual(submit_response.status_code, 200, submit_response.content)
        approve_price_response = self._post(
            self.manager,
            f"/api/inventory/supplier-price-versions/{price_id}/approve/",
            {"reason": "Đã đối chiếu bảng giá kiểm thử."},
        )
        self.assertEqual(approve_price_response.status_code, 200, approve_price_response.content)
        self.assertEqual(approve_price_response.json()["approved_by"], self.manager.username)

        po_response = self._post(
            self.buyer,
            "/api/inventory/purchase-orders/",
            {
                "code": "FLOW-PO-01",
                "supplier_code": "FLOW-SUPPLIER",
                "reason": "Lập PO kiểm thử theo giá đã duyệt.",
                "lines": [{"sku": "FLOW-SKU", "quantity": "2", "price_version_id": price_id}],
            },
        )
        self.assertEqual(po_response.status_code, 201, po_response.content)
        self.assertEqual(po_response.json()["destination_code"], self.central.code)
        self.assertEqual(po_response.json()["lines"][0]["unit_price"], "15000.000000")
        approve_po_response = self._post(
            self.manager,
            "/api/inventory/purchase-orders/FLOW-PO-01/approve/",
            {"reason": "Duyệt PO kiểm thử."},
        )
        self.assertEqual(approve_po_response.status_code, 200, approve_po_response.content)
        self.assertEqual(approve_po_response.json()["approved_by"], self.manager.username)

        supplier_url = "/api/inventory/suppliers/FLOW-SUPPLIER/"
        price_url = "/api/inventory/purchase-orders/?supplier_code=flow-supplier"
        self.assertEqual(self.client.get(price_url).status_code, 403)
        self.client.force_login(self.buyer)
        self.assertEqual([price["id"] for price in self.client.get(price_url).json()["prices"]], [price_id])
        self.assertTrue(self.client.get(supplier_url).json()["code_locked"])
        supplier_data = {"code": "RENAMED", "name": "Nhà cung cấp đã ngừng", "is_active": False, "reason": "Kiểm thử"}
        renamed = self.client.put(supplier_url, json.dumps(supplier_data), content_type="application/json")
        self.assertEqual(renamed.status_code, 409)
        deactivated = self.client.put(
            supplier_url, json.dumps({**supplier_data, "code": "FLOW-SUPPLIER"}), content_type="application/json"
        )
        self.assertEqual(deactivated.status_code, 200)
        self.assertEqual(self.client.get(price_url).status_code, 404)
        rejected = self._post(self.buyer, "/api/inventory/purchase-orders/", {
            "code": "FLOW-PO-02", "supplier_code": "FLOW-SUPPLIER", "reason": "Kiểm thử",
            "lines": [{"sku": "FLOW-SKU", "quantity": "2", "price_version_id": price_id}],
        })
        self.assertEqual(rejected.status_code, 400)
        old_order = self.client.get("/api/inventory/purchase-orders/FLOW-PO-01/")
        self.assertEqual(old_order.status_code, 200)
        self.assertEqual(old_order.json()["status"], "APPROVED")
        order = PurchaseOrder.objects.get(code="FLOW-PO-01")
        line = PurchaseOrderLine.objects.get(order=order)
        self.assertEqual(order.status, PurchaseOrder.Status.APPROVED)
        self.assertEqual(order.created_by, self.buyer)
        self.assertEqual(order.approved_by, self.manager)
        self.assertEqual(line.price_version_id, price_id)
        self.assertEqual(line.unit_price, Decimal("15000.000000"))
        self.assertEqual(StockPosition.objects.count(), 0)
        self.assertEqual(StockLedgerEntry.objects.count(), 0)
        self.assertEqual(
            set(
                AuditEntry.objects.filter(
                    target_kind="supplier_price_version", target_id=str(price_id)
                ).values_list("action", flat=True)
            ),
            {
                "inventory.supplier_price.created",
                "inventory.supplier_price.submitted",
                "inventory.supplier_price.approved",
            },
        )
        self.assertTrue(AuditEntry.objects.filter(action="inventory.supplier.created").exists())
        self.assertTrue(AuditEntry.objects.filter(action="inventory.po.created").exists())
        self.assertTrue(AuditEntry.objects.filter(action="inventory.po.approved").exists())
