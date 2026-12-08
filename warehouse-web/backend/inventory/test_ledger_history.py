from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from access_audit.models import StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from sales.models import Product, UnitOfMeasure

from .ledger import apply_stock_change
from .models import StockLedgerEntry, StockLocation, StockLot, StockPosition
from .permissions import VIEW_STOCK_ACTION


class StockLedgerHistoryApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.location = StockLocation.objects.create(code="POINT-A", name="Điểm A")
        cls.other_location = StockLocation.objects.create(code="POINT-B", name="Điểm B")
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        cls.product = Product.objects.create(
            sku="SKU-A", name="Sản phẩm A", base_unit=unit, quantity_step=Decimal("1")
        )
        cls.lot = StockLot.objects.create(
            product=cls.product, receipt_line_ref="RECEIPT-1", supplier_lot_code="LOT-A"
        )
        cls.second_lot = StockLot.objects.create(
            product=cls.product, receipt_line_ref="RECEIPT-2", supplier_lot_code="LOT-B"
        )
        cls.user = get_user_model().objects.create_user(username="warehouse-reader")
        cls.profile = StaffProfileGrant.objects.create(
            user=cls.user, profile=StaffProfile.POINT_OPERATIONS
        )
        apply_stock_change(
            location=cls.location, lot=cls.lot, physical_delta=Decimal("5"),
            system_actor="inventory.test", reason="Nhận thử", reference="REF-1",
        )
        apply_stock_change(
            location=cls.other_location, lot=cls.lot, physical_delta=Decimal("7"),
            system_actor="inventory.test", reason="Điểm khác", reference="REF-OTHER",
        )

    def allow(self):
        StaffLocationGrant.objects.create(user=self.user, location=self.location)
        StaffActionGrant.objects.create(
            profile_grant=self.profile, action_code=VIEW_STOCK_ACTION
        )
        self.client.force_login(self.user)

    def test_requires_auth_action_and_exact_location_without_writing_stock(self):
        url = "/api/inventory/ledger/?location=POINT-A"
        before = (StockLedgerEntry.objects.count(), StockPosition.objects.count())
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 403)
        StaffLocationGrant.objects.create(user=self.user, location=self.location)
        self.assertEqual(self.client.get(url).status_code, 403)
        StaffActionGrant.objects.create(
            profile_grant=self.profile, action_code=VIEW_STOCK_ACTION
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["results"][0]["reference"], "REF-1")
        self.assertEqual(self.client.get("/api/inventory/ledger/?location=POINT-B").status_code, 403)
        self.assertEqual(before, (StockLedgerEntry.objects.count(), StockPosition.objects.count()))

    def test_filters_lot_sku_movement_and_utc_dates(self):
        self.allow()
        apply_stock_change(
            location=self.location, lot=self.lot, reserved_delta=Decimal("2"),
            system_actor="inventory.test", reason="Giữ thử", reference="REF-2",
        )
        apply_stock_change(
            location=self.location, lot=self.second_lot, physical_delta=Decimal("1"),
            system_actor="inventory.test", reason="Lô thứ hai", reference="REF-3",
        )
        base = "/api/inventory/ledger/?location=point-a"
        response = self.client.get(base + f"&sku=sku-a&lot_id={self.lot.pk}&movement=reserved_in")
        self.assertEqual([row["reference"] for row in response.json()["results"]], ["REF-2"])
        today = timezone.now().date().isoformat()
        self.assertEqual(self.client.get(base + f"&from={today}&to={today}").json()["count"], 3)
        future = (timezone.now().date() + timedelta(days=1)).isoformat()
        self.assertEqual(self.client.get(base + f"&from={future}").json()["count"], 0)
        self.assertEqual(self.client.get(base + "&sku=UNKNOWN").json()["results"], [])

    def test_pagination_and_time_ordering(self):
        self.allow()
        for index in range(21):
            apply_stock_change(
                location=self.location, lot=self.lot, physical_delta=Decimal("1"),
                system_actor="inventory.test", reason="Kiểm tra trang", reference=f"PAGE-{index}",
            )
        base = "/api/inventory/ledger/?location=POINT-A"
        first = self.client.get(base).json()
        second = self.client.get(base + "&page=2").json()
        oldest = self.client.get(base + "&ordering=asc").json()
        self.assertEqual((first["count"], first["pages"], len(first["results"])), (22, 2, 20))
        self.assertEqual(len(second["results"]), 2)
        self.assertEqual(first["results"][0]["reference"], "PAGE-20")
        self.assertEqual(oldest["results"][0]["reference"], "REF-1")

    def test_invalid_filters_and_empty_result(self):
        self.allow()
        base = "/api/inventory/ledger/?location=POINT-A"
        for suffix in ("&lot_id=0", "&movement=receipt", "&from=2026-99-99", "&from=2026-11-15&to=2026-11-14", "&page=0", "&page=2", "&ordering=wrong"):
            self.assertEqual(self.client.get(base + suffix).status_code, 400)
        self.assertEqual(self.client.get("/api/inventory/ledger/").status_code, 400)
        self.assertEqual(self.client.get(base + f"&lot_id={self.second_lot.pk}").json()["count"], 0)
