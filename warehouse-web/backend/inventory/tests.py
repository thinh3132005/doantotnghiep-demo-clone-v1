import json
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from sales.models import Product, UnitOfMeasure
from access_audit.models import (
    AuditEntry,
    StaffActionGrant,
    StaffLocationGrant,
    StaffProfile,
    StaffProfileGrant,
)

from .ledger import apply_stock_change, read_stock_snapshot
from .models import StockLedgerEntry, StockLocation, StockLot, StockPosition, Store
from .permissions import VIEW_STOCK_ACTION


class StockLocationContractTests(TestCase):
    def test_central_warehouse_must_be_configured_and_is_unique(self):
        ordinary = StockLocation.objects.create(code="POINT-A", name="Điểm A")
        self.assertFalse(ordinary.is_central)
        central = StockLocation.objects.create(
            code="CENTRAL-01", name="Kho trung tâm", is_central=True
        )
        self.assertTrue(central.is_central)
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockLocation.objects.bulk_create(
                [StockLocation(code="CENTRAL-02", name="Kho trung tâm khác", is_central=True)]
            )

    def test_code_is_canonical_and_unique_ignoring_case(self):
        location = StockLocation.objects.create(code="  CENTRAL-01  ", name="  Kho trung tâm  ")

        self.assertEqual(location.code, "CENTRAL-01")
        self.assertEqual(location.name, "Kho trung tâm")

        with self.assertRaises(IntegrityError), transaction.atomic():
            StockLocation.objects.create(code="central-01", name="Điểm khác")

    def test_blank_values_are_rejected_by_database(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockLocation.objects.create(code="  ", name="Điểm tồn")

        with self.assertRaises(IntegrityError), transaction.atomic():
            StockLocation.objects.create(code="STORE-01", name="  ")

    def test_bulk_import_cannot_bypass_code_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockLocation.objects.bulk_create(
                [StockLocation(code=" STORE-01", name="Cửa hàng")]
            )


class StoreLocationMappingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.central = StockLocation.objects.create(
            code="CENTRAL-01", name="Kho trung tâm", is_central=True
        )
        cls.first_location = StockLocation.objects.create(
            code="POINT-A", name="Điểm tồn cửa hàng A"
        )
        cls.second_location = StockLocation.objects.create(
            code="POINT-B", name="Điểm tồn cửa hàng B"
        )

    def test_store_code_resolves_to_exactly_one_canonical_stock_location(self):
        store = Store.objects.create(
            code="  STORE-A  ", stock_location=self.first_location
        )

        self.assertEqual(store.code, "STORE-A")
        self.assertEqual(
            Store.objects.select_related("stock_location")
            .get(code="STORE-A")
            .stock_location.code,
            "POINT-A",
        )
        self.assertEqual(self.first_location.store, store)
        self.assertFalse(Store.objects.filter(stock_location=self.central).exists())

    def test_store_and_location_codes_are_separate_and_unique(self):
        Store.objects.create(code="STORE-A", stock_location=self.first_location)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Store.objects.create(code="store-a", stock_location=self.second_location)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Store.objects.create(code="STORE-B", stock_location=self.first_location)

    def test_central_warehouse_and_store_location_cannot_overlap(self):
        with self.assertRaises(ValidationError):
            Store.objects.create(code="STORE-CENTRAL", stock_location=self.central)
        Store.objects.create(code="STORE-A", stock_location=self.first_location)
        self.first_location.is_central = True
        with self.assertRaises(ValidationError):
            self.first_location.save(update_fields=["is_central"])
        self.first_location.refresh_from_db()
        self.assertFalse(self.first_location.is_central)

    def test_store_requires_a_valid_code_and_location(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Store.objects.create(code="  ", stock_location=self.first_location)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Store.objects.create(code="STORE-A", stock_location=None)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Store.objects.bulk_create(
                [Store(code=" STORE-A", stock_location=self.first_location)]
            )

    def test_mapped_location_cannot_be_deleted(self):
        Store.objects.create(code="STORE-A", stock_location=self.first_location)

        with self.assertRaises(ProtectedError):
            self.first_location.delete()


class StockLotIdentityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        cls.product = Product.objects.create(sku="SKU-A", name="Sản phẩm A", base_unit=unit)

    def test_repeat_supplier_code_does_not_merge_separate_receipts(self):
        first = StockLot.objects.create(
            product=self.product,
            receipt_line_ref="  RECEIPT-1-LINE-1  ",
            supplier_lot_code="  SUPPLIER-LOT-A  ",
        )
        second = StockLot.objects.create(
            product=self.product,
            receipt_line_ref="RECEIPT-2-LINE-1",
            supplier_lot_code="SUPPLIER-LOT-A",
        )

        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(first.receipt_line_ref, "RECEIPT-1-LINE-1")
        self.assertEqual(first.supplier_lot_code, "SUPPLIER-LOT-A")
        self.assertEqual(second.supplier_lot_code, first.supplier_lot_code)

    def test_missing_supplier_code_or_expiry_is_not_fabricated(self):
        lot = StockLot.objects.create(
            product=self.product, receipt_line_ref="RECEIPT-1-LINE-1"
        )

        self.assertEqual(lot.supplier_lot_code, "")
        self.assertIsNone(lot.expires_on)

    def test_receipt_reference_is_required_even_for_bulk_insert(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockLot.objects.create(product=self.product, receipt_line_ref="  ")
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockLot.objects.bulk_create(
                [StockLot(product=self.product, receipt_line_ref=" RECEIPT-1")]
            )

    def test_product_with_recorded_lot_cannot_be_deleted(self):
        StockLot.objects.create(product=self.product, receipt_line_ref="RECEIPT-1-LINE-1")

        with self.assertRaises(ProtectedError):
            self.product.delete()


class StockLedgerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.location = StockLocation.objects.create(code="POINT-A", name="Điểm A")
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        cls.product = Product.objects.create(
            sku="SKU-A", name="Sản phẩm A", base_unit=unit, quantity_step=Decimal("1")
        )
        cls.lot = StockLot.objects.create(
            product=cls.product, receipt_line_ref="RECEIPT-1-LINE-1"
        )

    def change(self, **kwargs):
        return apply_stock_change(
            location=self.location,
            lot=self.lot,
            system_actor="inventory.test",
            reason="Kiểm tra sổ tồn",
            reference="TEST-REF-1",
            **kwargs,
        )

    def test_position_ledger_and_audit_change_together(self):
        position = self.change(
            physical_delta=Decimal("5"), quarantined_delta=Decimal("5")
        )
        self.assertEqual(position.available, Decimal("0"))
        position = self.change(quarantined_delta=Decimal("-3"))
        self.assertEqual(position.available, Decimal("3"))

        snapshot = read_stock_snapshot(location=self.location, sku="sku-a")
        self.assertEqual(snapshot["physical"], Decimal("5"))
        self.assertEqual(snapshot["quarantined"], Decimal("2"))
        self.assertEqual(snapshot["reserved"], Decimal("0"))
        self.assertEqual(snapshot["available"], Decimal("3"))
        self.assertEqual(snapshot["lots"][0]["lot_id"], self.lot.pk)
        self.assertEqual(snapshot["lots"][0]["supplier_lot_code"], "")
        self.assertIsNone(snapshot["lots"][0]["expires_on"])
        self.assertEqual(StockLedgerEntry.objects.count(), 2)
        self.assertEqual(AuditEntry.objects.filter(action="inventory.stock_change").count(), 2)
        self.assertEqual(
            sum(StockLedgerEntry.objects.values_list("physical_delta", flat=True)),
            position.physical,
        )

    def test_invalid_step_or_overallocation_rolls_back_all_records(self):
        with self.assertRaises(ValidationError):
            self.change(physical_delta=Decimal("0.5"))
        with self.assertRaises(ValidationError):
            self.change(reserved_delta=Decimal("1"))
        self.assertFalse(StockPosition.objects.exists())
        self.assertFalse(StockLedgerEntry.objects.exists())
        self.assertFalse(AuditEntry.objects.filter(action="inventory.stock_change").exists())

    def test_audit_failure_rolls_back_position_and_ledger(self):
        with patch("inventory.ledger.AuditEntry.objects.create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.change(physical_delta=Decimal("1"))
        self.assertFalse(StockPosition.objects.exists())
        self.assertFalse(StockLedgerEntry.objects.exists())

    def test_unconfigured_sku_step_cannot_change_stock(self):
        self.product.quantity_step = None
        self.product.save(update_fields=["quantity_step"])
        with self.assertRaises(ValidationError):
            self.change(physical_delta=Decimal("1"))
        self.assertFalse(StockPosition.objects.exists())

    def test_invalid_actor_reason_or_quantity_is_rejected(self):
        for kwargs in (
            {"system_actor": ""},
            {"reason": " "},
            {"physical_delta": Decimal("NaN")},
            {"physical_delta": 1},
        ):
            arguments = dict(
                location=self.location,
                lot=self.lot,
                system_actor="inventory.test",
                reason="Kiểm tra",
                reference="TEST-REF-1",
                physical_delta=Decimal("1"),
            )
            arguments.update(kwargs)
            with self.assertRaises(ValidationError):
                apply_stock_change(**arguments)
        self.assertFalse(StockLedgerEntry.objects.exists())

    def test_ledger_entries_cannot_be_edited_or_deleted_through_orm(self):
        self.change(physical_delta=Decimal("1"))
        entry = StockLedgerEntry.objects.get()
        entry.reason = "Đã sửa"
        with self.assertRaises(TypeError):
            entry.save()
        with self.assertRaises(TypeError):
            StockLedgerEntry.objects.update(reason="Đã sửa")
        with self.assertRaises(TypeError):
            StockLedgerEntry.objects.all().delete()
        with self.assertRaises(TypeError):
            entry.delete()

    def test_database_rejects_position_without_enough_physical_stock(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockPosition.objects.create(
                location=self.location,
                lot=self.lot,
                physical=Decimal("1"),
                reserved=Decimal("1"),
                quarantined=Decimal("1"),
            )

    def test_orm_write_cannot_round_a_stock_quantity(self):
        with self.assertRaises(ValidationError), transaction.atomic():
            StockPosition.objects.create(
                location=self.location,
                lot=self.lot,
                physical=Decimal("1.0000001"),
            )
        self.assertFalse(StockPosition.objects.exists())


class StockSnapshotApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.location = StockLocation.objects.create(code="POINT-A", name="Điểm A")
        cls.other_location = StockLocation.objects.create(code="POINT-B", name="Điểm B")
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        cls.product = Product.objects.create(
            sku="SKU-A", name="Sản phẩm A", base_unit=unit, quantity_step=Decimal("1")
        )
        cls.lot = StockLot.objects.create(
            product=cls.product,
            receipt_line_ref="RECEIPT-1-LINE-1",
            supplier_lot_code="LOT-A",
            expires_on=date(2027, 12, 31),
        )
        cls.user = get_user_model().objects.create_user(
            username="warehouse-user", password="test-password-123"
        )
        cls.profile = StaffProfileGrant.objects.create(
            user=cls.user, profile=StaffProfile.POINT_OPERATIONS
        )
        apply_stock_change(
            location=cls.location,
            lot=cls.lot,
            physical_delta=Decimal("5"),
            quarantined_delta=Decimal("2"),
            system_actor="inventory.test",
            reason="Kiểm tra API",
            reference="TEST-RECEIPT-1",
        )

    def test_session_login_requires_csrf_and_internal_profile(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        session = client.get("/api/admin/session/")
        self.assertFalse(session.json()["authenticated"])
        self.assertEqual(session.json()["areas"], [])
        credentials = json.dumps(
            {"username": "warehouse-user", "password": "test-password-123"}
        )
        self.assertEqual(
            client.post("/api/admin/login/", credentials, content_type="application/json").status_code,
            403,
        )
        logged_in = client.post(
            "/api/admin/login/",
            credentials,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=session.json()["csrf_token"],
        )
        self.assertEqual(logged_in.status_code, 200)
        self.assertTrue(logged_in.json()["authenticated"])
        self.assertEqual(logged_in.json()["areas"], [])
        self.assertEqual(client.get("/api/admin/session/").json()["username"], "warehouse-user")
        logged_out = client.post(
            "/api/admin/logout/", HTTP_X_CSRFTOKEN=logged_in.json()["csrf_token"]
        )
        self.assertEqual(logged_out.status_code, 200)
        self.assertFalse(client.get("/api/admin/session/").json()["authenticated"])
        self.assertEqual(logged_out.json()["areas"], [])

    def test_session_areas_follow_action_and_location_grants(self):
        self.client.force_login(self.user)
        session_url = "/api/admin/session/"
        self.assertEqual(self.client.get(session_url).json()["areas"], [])

        action = StaffActionGrant.objects.create(
            profile_grant=self.profile, action_code=VIEW_STOCK_ACTION
        )
        self.assertEqual(self.client.get(session_url).json()["areas"], [])

        StaffLocationGrant.objects.create(user=self.user, location=self.location)
        self.assertEqual(self.client.get(session_url).json()["areas"], ["warehouse"])

        action.delete()
        self.assertEqual(self.client.get(session_url).json()["areas"], [])

    def test_admin_overview_does_not_imply_stock_access(self):
        administrator = get_user_model().objects.create_user(
            username="access-admin", password="test-password-123"
        )
        StaffProfileGrant.objects.create(
            user=administrator, profile=StaffProfile.ADMINISTRATION
        )
        self.client.force_login(administrator)
        self.assertEqual(
            self.client.get("/api/admin/session/").json()["areas"], ["admin"]
        )

    def test_view_requires_profile_action_and_exact_location_scope(self):
        from django.test import Client

        client = Client()
        url = "/api/inventory/stock/?location=POINT-A&sku=SKU-A"
        self.assertEqual(client.get(url).status_code, 403)
        client.force_login(self.user)
        self.assertEqual(client.get(url).status_code, 403)
        StaffLocationGrant.objects.create(user=self.user, location=self.location)
        self.assertEqual(client.get(url).status_code, 403)
        StaffActionGrant.objects.create(
            profile_grant=self.profile, action_code=VIEW_STOCK_ACTION
        )
        response = client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["physical"], "5.000000")
        self.assertEqual(response.json()["quarantined"], "2.000000")
        self.assertEqual(response.json()["available"], "3.000000")
        self.assertEqual(response.json()["incoming"], "0.000000")
        self.assertEqual(response.json()["lots"][0]["lot_id"], self.lot.pk)
        self.assertEqual(response.json()["lots"][0]["supplier_lot_code"], "LOT-A")
        self.assertEqual(response.json()["lots"][0]["expires_on"], "2027-12-31")
        self.assertEqual(
            client.get("/api/inventory/stock/?location=POINT-B&sku=SKU-A").status_code,
            403,
        )

    def test_superuser_flag_does_not_bypass_explicit_grants(self):
        admin = get_user_model().objects.create_superuser(
            username="django-admin", password="test-password-123", email="admin@example.test"
        )
        self.client.force_login(admin)
        response = self.client.get("/api/inventory/stock/?location=POINT-A&sku=SKU-A")
        self.assertEqual(response.status_code, 403)

    def test_customer_account_cannot_sign_in_to_admin_panel(self):
        from django.test import Client

        get_user_model().objects.create_user(
            username="customer", password="test-password-123"
        )
        client = Client(enforce_csrf_checks=True)
        token = client.get("/api/admin/session/").json()["csrf_token"]
        response = client.post(
            "/api/admin/login/",
            json.dumps({"username": "customer", "password": "test-password-123"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(client.get("/api/admin/session/").json()["authenticated"])
