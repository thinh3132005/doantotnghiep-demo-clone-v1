from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from reportlab import rl_config

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant

from .models import PurchaseOrder, PurchaseOrderClosedLine, PurchaseReceiptLine, StockLedgerEntry
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION, VIEW_STOCK_ACTION
from .purchase_replenishment import _incoming_po, purchase_allocation_lines, purchase_allocation_quantities
from .receiving import RECEIVE_ACTION, read_incoming_quantity
from .test_purchase_delivery import PDF_SETTINGS
from .test_purchase_replenishment import PurchaseScenario


PO = "/api/inventory/purchase-orders/"
CLOSURE = PO + "PO-CLOSE/closure/"
RECEIPT = "/api/inventory/purchase-receipts/"


class ClosureScenario:
    def setUp(self):
        super().setUp()
        self.case = PurchaseScenario()
        self.product = self.case.product()
        self.a, self.b, self.outside = [self.manager(name, point) for name, point in (
            ("close-a", self.case.central), ("close-b", self.case.central), ("close-outside", self.case.stores[0].stock_location),
        )]
        for actor in (self.a, self.b):
            for store in self.case.stores:
                StaffLocationGrant.objects.create(user=actor, location=store.stock_location)
        self.proposal = self.case.accepted_proposal(self.product, 10)
        self.price = self.case.price(self.product, self.a)
        self.assertEqual(self.post(self.a, PO, self.order_body("PO-CLOSE", 10)).status_code, 201)
        self.assertEqual(self.post(self.a, PO + "PO-CLOSE/approve/", {"reason": "Không tự duyệt"}).status_code, 403)
        self.assertEqual(self.post(self.b, PO + "PO-CLOSE/approve/", {"reason": "Đã kiểm tra"}).status_code, 200)
        self.order = PurchaseOrder.objects.get(code="PO-CLOSE")
        self.order.supplier_responses.create(recorded_by=self.a, response_text="Giao trong kỳ", expected_delivery_date=self.case.today)
        self.assertEqual(self.post(self.b, RECEIPT, self.receipt_body("PN-6", 6)).status_code, 201)

    @staticmethod
    def manager(name, point):
        user = get_user_model().objects.create_user(username=name)
        for profile, actions in (
            (StaffProfile.MANAGEMENT, [APPROVE_PO_ACTION, VIEW_STOCK_ACTION]),
            (StaffProfile.PURCHASING, [CREATE_PO_ACTION]),
            (StaffProfile.POINT_OPERATIONS, [RECEIVE_ACTION]),
        ):
            grant = StaffProfileGrant.objects.create(user=user, profile=profile)
            for action in actions:
                StaffActionGrant.objects.create(profile_grant=grant, action_code=action)
        StaffLocationGrant.objects.create(user=user, location=point)
        return user

    @staticmethod
    def post(actor, path, data):
        client = Client()
        client.force_login(actor)
        return client.post(path, data, content_type="application/json")

    def order_body(self, code, quantity):
        return {"code": code, "reason": "Đặt theo đề xuất", "supplier_code": self.case.supplier.code,
                "lines": [{"sku": self.product.sku, "price_version_id": self.price.pk,
                           "purchase_proposal_id": self.proposal.pk, "quantity": str(quantity)}]}

    def receipt_body(self, code, quantity):
        return {"code": code, "po_code": "PO-CLOSE", "supplier_code": self.case.supplier.code,
                "supplier_document_number": code, "supplier_document_date": self.case.today.isoformat(),
                "lines": [{"sku": self.product.sku, "document_quantity": str(quantity), "received_quantity": str(quantity),
                           "expires_on": (self.case.today + timedelta(days=60)).isoformat()}]}

    def request_body(self, event="request-1"):
        return {"action": "request", "event_id": event, "evidence_reference": "NCC-XN-42", "reason": "NCC xác nhận ngừng giao"}

    def request_id(self):
        response = self.post(self.a, CLOSURE, self.request_body())
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["id"]

    def allocation(self):
        return purchase_allocation_quantities(self.proposal, list(purchase_allocation_lines().filter(purchase_proposal=self.proposal)))


@override_settings(**PDF_SETTINGS)
class PurchaseClosureTests(ClosureScenario, TestCase):
    def test_full_remainder_closes_once_and_keeps_original_po_pdf_and_receipts(self):
        self.client.force_login(self.b)
        with patch.object(rl_config, "invariant", 1):
            pdf_before = self.client.get(PO + "PO-CLOSE/pdf/")
            self.assertEqual(pdf_before.status_code, 200)
            before = self.client.get(PO + "PO-CLOSE/").json()
            ledger_count = StockLedgerEntry.objects.count()
            request_id = self.request_id()
            self.assertEqual(self.post(self.a, CLOSURE, self.request_body()).json()["id"], request_id)
            self.assertEqual(self.post(self.a, CLOSURE, self.request_body() | {"evidence_reference": "OTHER"}).status_code, 409)
            self.assertEqual(self.allocation()["remaining"], 0)
            self.assertEqual(read_incoming_quantity(location=self.case.central, sku=self.product.sku), 4)
            self.assertEqual(self.post(self.a, PO, self.order_body("TOO-EARLY", 1)).status_code, 400)

            decision = {"action": "approve", "event_id": "approve-1", "request_id": request_id, "reason": "Đã đối chiếu chứng từ"}
            self.assertEqual(self.post(self.a, CLOSURE, decision).status_code, 403)
            self.assertEqual(self.post(self.outside, CLOSURE, decision).status_code, 403)
            approved = self.post(self.b, CLOSURE, decision)
            self.assertEqual(approved.status_code, 200, approved.content)
            self.assertEqual(approved.json()["lines"], [{"sku": self.product.sku, "quantity": "4.000000"}])
            self.assertEqual(self.post(self.b, CLOSURE, decision).json(), approved.json())
            self.assertEqual(self.post(self.b, CLOSURE, decision | {"reason": "Khác"}).status_code, 409)
            self.assertEqual(self.post(self.b, CLOSURE, decision | {"event_id": "new-approval"}).status_code, 409)

            remaining = self.allocation()
            self.assertEqual((remaining["allocated"], remaining["received"], remaining["released"], remaining["remaining"]), (6, 6, 4, 4))
            self.assertEqual(read_incoming_quantity(location=self.case.central, sku=self.product.sku), 0)
            self.assertEqual(_incoming_po(self.case.central, self.product, self.case.today, self.case.today + timedelta(days=2)), [])
            self.assertEqual(self.post(self.b, RECEIPT, self.receipt_body("PN-LATE", 1)).status_code, 400)
            self.assertEqual(StockLedgerEntry.objects.count(), ledger_count)
            self.assertEqual(PurchaseReceiptLine.objects.get(receipt__order=self.order).received_quantity, 6)
            self.assertEqual(AuditEntry.objects.filter(action="inventory.po.closure.approved").count(), 1)
            after = self.client.get(PO + "PO-CLOSE/").json()
            self.assertEqual(after["lines"], before["lines"])
            self.assertEqual(after["status"], before["status"])
            self.assertEqual(self.client.get(PO + "PO-CLOSE/pdf/").content, pdf_before.content)
            self.assertEqual(self.post(self.a, PO, self.order_body("NEW-4", 4)).status_code, 201)
            self.assertEqual(self.post(self.a, PO, self.order_body("NEW-1", 1)).status_code, 400)

    def test_evidence_scope_and_rejection_do_not_release_quantity(self):
        self.assertEqual(self.post(self.outside, CLOSURE, self.request_body()).status_code, 403)
        self.assertEqual(self.post(self.a, CLOSURE, self.request_body() | {"evidence_reference": ""}).status_code, 400)
        request_id = self.request_id()
        reject = {"action": "reject", "event_id": "reject-1", "request_id": request_id, "reason": "Chưa đủ căn cứ"}
        self.assertEqual(self.post(self.b, CLOSURE, reject).json()["status"], "REJECTED")
        self.assertEqual(self.allocation()["remaining"], 0)
        self.assertEqual(read_incoming_quantity(location=self.case.central, sku=self.product.sku), 4)
        self.assertFalse(PurchaseOrderClosedLine.objects.exists())
        self.assertEqual(self.post(self.a, CLOSURE, self.request_body("request-2")).status_code, 200)


class PurchaseClosureRaceTests(ClosureScenario, TransactionTestCase):
    def race(self, tasks):
        barrier = Barrier(len(tasks), timeout=8)

        def run(task):
            close_old_connections()
            try:
                barrier.wait()
                return self.post(*task).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
            return list(pool.map(run, tasks))

    def test_receipt_and_close_serialize_at_the_same_order(self):
        decision = {"action": "approve", "event_id": "race-approve", "request_id": self.request_id(), "reason": "Kiểm tra"}
        approved, receipt = self.race([(self.b, CLOSURE, decision), (self.a, RECEIPT, self.receipt_body("PN-RACE", 2))])
        self.assertEqual(approved, 200)
        self.assertIn(receipt, (201, 400))
        allocation = self.allocation()
        self.assertEqual(allocation["received"], 8 if receipt == 201 else 6)
        self.assertEqual(allocation["received"] + allocation["released"], 10)

    def test_close_and_new_order_serialize_at_the_same_proposal(self):
        decision = {"action": "approve", "event_id": "race-approve", "request_id": self.request_id(), "reason": "Kiểm tra"}
        approved, allocated = self.race([(self.b, CLOSURE, decision), (self.a, PO, self.order_body("RACE-4", 4))])
        self.assertEqual(approved, 200)
        self.assertIn(allocated, (201, 400))
        if allocated == 400:
            self.assertEqual(self.post(self.a, PO, self.order_body("RACE-4", 4)).status_code, 201)
        self.assertEqual(self.allocation()["remaining"], 0)
        self.assertEqual(self.post(self.a, PO, self.order_body("EXCESS-1", 1)).status_code, 400)
