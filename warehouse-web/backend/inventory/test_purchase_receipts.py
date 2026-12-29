import json
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from sales.models import Product, UnitOfMeasure

from .models import (
    PurchaseOrder, PurchaseOrderLine, PurchaseReceipt, StockLedgerEntry, StockLot,
    StockLocation, StockPosition, Supplier, SupplierPriceVersion,
)
from .permissions import CREATE_PO_ACTION, VIEW_STOCK_ACTION
from .receiving import RECEIVE_ACTION, post_purchase_receipt


class PurchaseReceiptTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.central = StockLocation.objects.create(code="CENTRAL", name="Kho trung tâm", is_central=True)
        cls.store = StockLocation.objects.create(code="STORE", name="Cửa hàng")
        cls.supplier = Supplier.objects.create(code="SUP-1", name="Nhà cung cấp")
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        cls.product = Product.objects.create(sku="SKU-1", name="Sản phẩm", base_unit=unit, quantity_step=Decimal("1"))
        user = get_user_model()
        cls.buyer = user.objects.create_user(username="buyer")
        cls.manager = user.objects.create_user(username="manager")
        cls.receiver = user.objects.create_user(username="receiver")
        cls.outsider = user.objects.create_user(username="outsider")
        now = timezone.now()
        cls.price = SupplierPriceVersion.objects.create(
            supplier=cls.supplier, product=cls.product, version="V1",
            unit_price=Decimal("12.500000"), valid_from=now.date(),
            status=SupplierPriceVersion.Status.APPROVED,
            created_by=cls.buyer, submitted_by=cls.buyer, submitted_at=now,
            approved_by=cls.manager, approved_at=now,
        )
        cls.order = PurchaseOrder.objects.create(
            code="PO-1", supplier=cls.supplier, destination=cls.central,
            created_by=cls.buyer,
        )
        cls.order_line = PurchaseOrderLine.objects.create(
            order=cls.order, product=cls.product, quantity=Decimal("10"),
            price_version=cls.price, unit_price=cls.price.unit_price,
        )
        cls.order.status = PurchaseOrder.Status.APPROVED
        cls.order.approved_by = cls.manager
        cls.order.approved_at = now
        cls.order.save(update_fields=["status", "approved_by", "approved_at"])

    def grant(self, user, *, location=None, action=RECEIVE_ACTION, profile=StaffProfile.POINT_OPERATIONS):
        assignment, _ = StaffProfileGrant.objects.get_or_create(user=user, profile=profile)
        StaffActionGrant.objects.get_or_create(profile_grant=assignment, action_code=action)
        if location:
            StaffLocationGrant.objects.get_or_create(user=user, location=location)

    def payload(self, **overrides):
        data = {
            "code": "PN-1", "po_code": "PO-1", "supplier_code": "SUP-1",
            "supplier_document_number": "DN-1", "supplier_document_date": "2026-11-17",
            "lines": [{"sku": "SKU-1", "document_quantity": "4", "received_quantity": "3",
                       "supplier_lot_code": "L-1", "expires_on": "2027-11-17"}],
        }
        data.update(overrides)
        return data

    def post(self, user, **overrides):
        self.client.force_login(user)
        return self.client.post(
            "/api/inventory/purchase-receipts/", json.dumps(self.payload(**overrides)),
            content_type="application/json",
        )

    def test_auto_manual_collision_and_request_replay(self):
        self.grant(self.receiver, location=self.central)
        self.assertEqual(self.post(self.receiver, code="pn-1-001").status_code, 201)
        args = dict(code=None, request_id=str(uuid4()), supplier_document_number="DN-2")
        first = self.post(self.receiver, **args)
        self.assertEqual(first.json()["code"], "PN-1-002")
        self.assertEqual(self.post(self.receiver, **args).json(), first.json())
        args["supplier_document_number"] = "changed"
        self.assertEqual(self.post(self.receiver, **args).status_code, 400)
        self.assertEqual(StockLedgerEntry.objects.count(), 2)

    def test_auto_guards(self):
        self.grant(self.receiver, location=self.central)
        key = str(uuid4())
        for kwargs in [dict(code=None), dict(code=None, request_id="bad"),
                       dict(code="PN-X", request_id=key),
                       dict(code=None, request_id=key, po_code="missing")]:
            self.assertEqual(self.post(self.receiver, **kwargs).status_code, 400)
        self.assertEqual(self.post(self.outsider, code=None, request_id=key).status_code, 403)
        self.assertFalse(PurchaseReceipt.objects.exists())

    def test_partial_receipts_update_quarantine_and_remaining_without_changing_po(self):
        self.grant(self.receiver, location=self.central)
        first = self.post(self.receiver)
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(first.json()["lines"][0]["discrepancy"], "-1.000000")
        lot = first.json()["lines"][0]["lot_id"]
        position = StockPosition.objects.get(location=self.central, lot_id=lot)
        self.assertEqual((position.physical, position.quarantined, position.available),
                         (Decimal("3"), Decimal("3"), Decimal("0")))
        self.assertEqual(StockLedgerEntry.objects.count(), 1)
        self.assertEqual(AuditEntry.objects.filter(action="inventory.purchase_receipt.posted").count(), 1)
        self.assertEqual(self.order_line.unit_price, Decimal("12.500000"))

        second = self.post(self.receiver, code="PN-2", supplier_document_number="DN-2",
                           lines=[{"sku": "SKU-1", "document_quantity": "7", "received_quantity": "7",
                                   "supplier_lot_code": "L-1", "expires_on": "2027-11-17"}])
        self.assertEqual(second.status_code, 201, second.content)
        self.assertNotEqual(lot, second.json()["lines"][0]["lot_id"])
        self.client.force_login(self.receiver)
        result = self.client.get("/api/inventory/purchase-receipts/?po=PO-1")
        self.assertEqual(result.status_code, 200)
        line = result.json()["orders"][0]["lines"][0]
        self.assertEqual((line["received_quantity"], line["remaining_quantity"]),
                         ("10.000000", "0.000000"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, PurchaseOrder.Status.APPROVED)

    def test_one_delivery_can_record_two_lots_of_the_same_sku(self):
        self.grant(self.receiver, location=self.central)
        result = self.post(self.receiver, lines=[
            {"sku": "SKU-1", "document_quantity": "3", "received_quantity": "2",
             "supplier_lot_code": "LOT-A", "expires_on": "2027-11-17"},
            {"sku": "SKU-1", "document_quantity": "4", "received_quantity": "3",
             "supplier_lot_code": "LOT-B", "expires_on": "2028-11-17"},
        ])
        self.assertEqual(result.status_code, 201, result.content)
        rows = result.json()["lines"]
        self.assertEqual(len(rows), 2)
        self.assertEqual([row["discrepancy"] for row in rows], ["-1.000000", "-1.000000"])
        self.assertEqual([row["supplier_lot_code"] for row in rows], ["LOT-A", "LOT-B"])
        self.assertNotEqual(rows[0]["lot_id"], rows[1]["lot_id"])
        self.assertEqual(StockLot.objects.filter(pk__in=[row["lot_id"] for row in rows])
                         .values_list("receipt_line_ref", flat=True).distinct().count(), 2)
        self.assertEqual(list(StockPosition.objects.order_by("lot_id").values_list(
            "physical", "quarantined")), [(Decimal("2"), Decimal("2")),
                                              (Decimal("3"), Decimal("3"))])
        self.assertEqual(StockLedgerEntry.objects.count(), 2)
        summary = self.client.get("/api/inventory/purchase-receipts/?po=PO-1").json()["orders"][0]["lines"][0]
        self.assertEqual((summary["received_quantity"], summary["remaining_quantity"]),
                         ("5.000000", "5.000000"))

    def test_stock_api_shows_approved_incoming_separately_from_quarantine(self):
        self.grant(self.receiver, location=self.central)
        self.grant(self.receiver, location=self.central, action=VIEW_STOCK_ACTION)
        stock_url = "/api/inventory/stock/?location=CENTRAL&sku=SKU-1"
        self.client.force_login(self.receiver)
        before = self.client.get(stock_url).json()
        self.assertEqual((before["incoming"], before["physical"]),
                         ("10.000000", "0.000000"))
        self.assertEqual(self.post(self.receiver).status_code, 201)
        after = self.client.get(stock_url).json()
        self.assertEqual((after["incoming"], after["physical"], after["quarantined"], after["available"]),
                         ("7.000000", "3.000000", "3.000000", "0.000000"))
        self.grant(self.receiver, location=self.store, action=VIEW_STOCK_ACTION)
        store = self.client.get("/api/inventory/stock/?location=STORE&sku=SKU-1").json()
        self.assertEqual(store["incoming"], "0.000000")

    def test_receive_requires_profile_action_and_central_location(self):
        self.assertEqual(self.post(self.outsider).status_code, 403)
        self.grant(self.buyer, action=CREATE_PO_ACTION, profile=StaffProfile.PURCHASING,
                   location=self.central)
        self.assertEqual(self.post(self.buyer).status_code, 403)
        self.grant(self.receiver, location=self.store)
        self.assertEqual(self.post(self.receiver).status_code, 403)
        self.assertEqual(PurchaseReceipt.objects.count(), 0)
        self.client.force_login(self.receiver)
        self.assertEqual(self.client.get("/api/inventory/purchase-receipts/").status_code, 403)
        StaffLocationGrant.objects.create(user=self.receiver, location=self.central)
        session = self.client.get("/api/admin/session/").json()
        self.assertIn("warehouse", session["areas"])
        self.assertTrue(session["receiving_access"])
        self.assertTrue(session["receipt_access"])

    def test_central_stock_reader_can_view_but_cannot_post_receipt(self):
        self.grant(self.manager, location=self.central, action=VIEW_STOCK_ACTION,
                   profile=StaffProfile.MANAGEMENT)
        self.client.force_login(self.manager)
        result = self.client.get("/api/inventory/purchase-receipts/")
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["can_receive"])
        self.assertEqual(self.post(self.manager).status_code, 403)
        session = self.client.get("/api/admin/session/")
        self.assertTrue(session.json()["receipt_access"])
        self.assertFalse(session.json()["receiving_access"])

    def test_rejects_unapproved_po_wrong_supplier_and_duplicate_code(self):
        self.grant(self.receiver, location=self.central)
        self.assertEqual(self.post(self.receiver, supplier_code="OTHER").status_code, 400)
        PurchaseOrder.objects.filter(pk=self.order.pk).update(
            status=PurchaseOrder.Status.DRAFT, approved_by=None, approved_at=None,
        )
        self.assertEqual(self.post(self.receiver).status_code, 400)
        PurchaseOrder.objects.filter(pk=self.order.pk).update(
            status=PurchaseOrder.Status.APPROVED, approved_by=self.manager,
            approved_at=timezone.now(),
        )
        self.assertEqual(self.post(self.receiver).status_code, 201)
        self.assertEqual(self.post(self.receiver, code="pn-1").status_code, 400)
        self.assertEqual(PurchaseReceipt.objects.count(), 1)
        self.assertEqual(StockLedgerEntry.objects.count(), 1)

    def test_rejects_invalid_document_quantities_sku_and_over_receipt_atomically(self):
        self.grant(self.receiver, location=self.central)
        invalid = [
            {"supplier_document_number": " "},
            {"supplier_document_date": "2026-99-99"},
            {"lines": [{"sku": "OTHER", "document_quantity": "1", "received_quantity": "1"}]},
            {"lines": [{"sku": "SKU-1", "document_quantity": "1.5", "received_quantity": "1"}]},
            {"lines": [{"sku": "SKU-1", "document_quantity": "0.0000001", "received_quantity": "0"}]},
            {"lines": [{"sku": "SKU-1", "document_quantity": "2", "received_quantity": "0",
                        "supplier_lot_code": "NOT-RECEIVED"}]},
            {"lines": [{"sku": "SKU-1", "document_quantity": "12", "received_quantity": "11"}]},
            {"lines": [
                {"sku": "SKU-1", "document_quantity": "6", "received_quantity": "6"},
                {"sku": "SKU-1", "document_quantity": "5", "received_quantity": "5"},
            ]},
        ]
        for data in invalid:
            with self.subTest(data=data):
                self.assertEqual(self.post(self.receiver, **data).status_code, 400)
        self.assertFalse(PurchaseReceipt.objects.exists())
        self.assertFalse(StockLedgerEntry.objects.exists())
        self.assertEqual(self.post(self.receiver).status_code, 201)
        self.assertEqual(self.post(self.receiver, code="PN-2", supplier_document_number="DN-2",
                                   lines=[{"sku": "SKU-1", "document_quantity": "8", "received_quantity": "8"}]).status_code, 400)
        self.assertEqual(PurchaseReceipt.objects.count(), 1)

    def test_zero_received_line_records_discrepancy_without_lot_or_stock(self):
        self.grant(self.receiver, location=self.central)
        result = self.post(self.receiver, lines=[{
            "sku": "SKU-1", "document_quantity": "2", "received_quantity": "0",
        }])
        self.assertEqual(result.status_code, 201, result.content)
        self.assertIsNone(result.json()["lines"][0]["lot_id"])
        self.assertEqual(result.json()["lines"][0]["discrepancy"], "-2.000000")
        self.assertFalse(StockPosition.objects.exists())
        self.assertFalse(StockLedgerEntry.objects.exists())


class PurchaseReceiptConcurrencyTests(TransactionTestCase):
    def test_two_deliveries_cannot_exceed_remaining_po_quantity(self):
        central = StockLocation.objects.create(code="CENTRAL", name="Kho trung tâm", is_central=True)
        supplier = Supplier.objects.create(code="SUP-1", name="Nhà cung cấp")
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        product = Product.objects.create(sku="SKU-1", name="Sản phẩm", base_unit=unit, quantity_step=Decimal("1"))
        users = get_user_model()
        buyer = users.objects.create_user(username="buyer")
        manager = users.objects.create_user(username="manager")
        receiver = users.objects.create_user(username="receiver")
        profile = StaffProfileGrant.objects.create(user=receiver, profile=StaffProfile.POINT_OPERATIONS)
        StaffActionGrant.objects.create(profile_grant=profile, action_code=RECEIVE_ACTION)
        StaffLocationGrant.objects.create(user=receiver, location=central)
        now = timezone.now()
        price = SupplierPriceVersion.objects.create(
            supplier=supplier, product=product, version="V1", unit_price=Decimal("12.5"),
            valid_from=now.date(), status=SupplierPriceVersion.Status.APPROVED,
            created_by=buyer, submitted_by=buyer, submitted_at=now,
            approved_by=manager, approved_at=now,
        )
        order = PurchaseOrder.objects.create(code="PO-1", supplier=supplier, destination=central, created_by=buyer)
        PurchaseOrderLine.objects.create(
            order=order, product=product, quantity=Decimal("10"), price_version=price,
            unit_price=price.unit_price,
        )
        order.status = PurchaseOrder.Status.APPROVED
        order.approved_by = manager
        order.approved_at = now
        order.save(update_fields=["status", "approved_by", "approved_at"])
        ready = Barrier(2)

        def receive(index):
            close_old_connections()
            try:
                ready.wait(timeout=5)
                post_purchase_receipt(
                    actor=receiver, code=f"PN-{index}", po_code="PO-1", supplier_code="SUP-1",
                    supplier_document_number=f"DN-{index}", supplier_document_date="2026-11-17",
                    lines=[{"sku": "SKU-1", "document_quantity": "7", "received_quantity": "7"}],
                )
                return "posted"
            except ValidationError:
                return "blocked"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(receive, (1, 2)))
        self.assertCountEqual(results, ["posted", "blocked"])
        self.assertEqual(PurchaseReceipt.objects.count(), 1)
        self.assertEqual(StockLedgerEntry.objects.count(), 1)
        self.assertEqual(StockPosition.objects.get().quarantined, Decimal("7"))

    def test_two_automatic_receipts_and_concurrent_retry(self):
        fixture = PurchaseReceiptTests
        fixture.setUpTestData()
        fixture.grant(self, fixture.receiver, location=fixture.central)
        for replay in (False, True):
            keys = [str(uuid4()), str(uuid4())]
            barrier = Barrier(2)

            def receive(index):
                close_old_connections()
                try:
                    barrier.wait(timeout=5)
                    data = fixture.payload(self, code=None, request_id=keys[index],
                                           supplier_document_number=keys[index])
                    return post_purchase_receipt(actor=fixture.receiver, **data)["code"]
                finally:
                    close_old_connections()

            with ThreadPoolExecutor(max_workers=2) as pool:
                numbers = list(pool.map(receive, [0, 0] if replay else [0, 1]))
            expected = ["PN-1-003"] * 2 if replay else ["PN-1-001", "PN-1-002"]
            self.assertCountEqual(numbers, expected)
        self.assertEqual(StockLedgerEntry.objects.count(), 3)
