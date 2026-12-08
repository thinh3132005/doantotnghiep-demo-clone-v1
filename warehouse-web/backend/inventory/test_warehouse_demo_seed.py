from io import StringIO
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfileGrant
from inventory.models import StockLocation, Store, Supplier, SupplierPriceVersion
from inventory.permissions import SEND_PO_ACTION
from inventory.receiving import RECEIVE_ACTION
from sales.models import Product, UnitOfMeasure


class WarehouseDemoSeedTests(TestCase):
    @override_settings(DEBUG=True)
    def test_seed_is_repeatable_and_does_not_overwrite_demo_records_or_passwords(self):
        first_output = StringIO()
        call_command("seed_warehouse_demo", stdout=first_output)

        buyer = get_user_model().objects.get(username="demo-preview")
        approver = get_user_model().objects.get(username="demo-kho")
        receiver = get_user_model().objects.get(username="demo-nhan-kho")
        buyer_password_hash = buyer.password
        approver_password_hash = approver.password
        receiver_password_hash = receiver.password
        buyer_password = re.search(r"Mật khẩu mới của demo-preview \(chỉ hiện lần này\): (\S+)", first_output.getvalue())
        approver_password = re.search(r"Mật khẩu mới của demo-kho \(chỉ hiện lần này\): (\S+)", first_output.getvalue())
        receiver_password = re.search(r"Mật khẩu mới của demo-nhan-kho \(chỉ hiện lần này\): (\S+)", first_output.getvalue())
        self.assertIsNotNone(buyer_password)
        self.assertIsNotNone(approver_password)
        self.assertIsNotNone(receiver_password)
        self.assertTrue(buyer.check_password(buyer_password.group(1)))
        self.assertTrue(approver.check_password(approver_password.group(1)))
        self.assertTrue(receiver.check_password(receiver_password.group(1)))

        central_count = StockLocation.objects.filter(is_central=True).count()
        central = StockLocation.objects.get(is_central=True)
        self.assertTrue(central.address.startswith("Địa chỉ demo:"))
        self.assertTrue(StaffActionGrant.objects.filter(
            profile_grant__user=buyer, action_code=SEND_PO_ACTION
        ).exists())
        self.assertTrue(StaffActionGrant.objects.filter(
            profile_grant__user=receiver, action_code=RECEIVE_ACTION
        ).exists())
        location_count = StockLocation.objects.count()
        store_count = Store.objects.count()
        product_count = Product.objects.count()
        unit_count = UnitOfMeasure.objects.count()
        supplier_count = Supplier.objects.count()
        price_count = SupplierPriceVersion.objects.count()
        grant_counts = (
            StaffProfileGrant.objects.count(),
            StaffActionGrant.objects.count(),
            StaffLocationGrant.objects.count(),
        )
        audit_count = AuditEntry.objects.filter(system_actor="seed_warehouse_demo").count()

        supplier = Supplier.objects.get(code="NCC-DEMO-01")
        supplier.name = "Thông tin đã được người dùng chỉnh sửa"
        supplier.save(update_fields=["name"])
        price = SupplierPriceVersion.objects.get(version="DEMO-PRICE-01")
        price.unit_price = "12345.000000"
        price.save(update_fields=["unit_price"])

        second_output = StringIO()
        call_command("seed_warehouse_demo", stdout=second_output)

        buyer.refresh_from_db()
        approver.refresh_from_db()
        receiver.refresh_from_db()
        supplier.refresh_from_db()
        price.refresh_from_db()
        self.assertEqual(buyer.password, buyer_password_hash)
        self.assertEqual(approver.password, approver_password_hash)
        self.assertEqual(receiver.password, receiver_password_hash)
        self.assertNotIn("Mật khẩu mới", second_output.getvalue())
        self.assertEqual(supplier.name, "Thông tin đã được người dùng chỉnh sửa")
        self.assertEqual(str(price.unit_price), "12345.000000")
        self.assertEqual(StockLocation.objects.filter(is_central=True).count(), central_count)
        self.assertEqual(StockLocation.objects.count(), location_count)
        self.assertEqual(Store.objects.count(), store_count)
        self.assertEqual(Product.objects.count(), product_count)
        self.assertEqual(UnitOfMeasure.objects.count(), unit_count)
        self.assertEqual(Supplier.objects.count(), supplier_count)
        self.assertEqual(SupplierPriceVersion.objects.count(), price_count)
        self.assertEqual(
            (
                StaffProfileGrant.objects.count(),
                StaffActionGrant.objects.count(),
                StaffLocationGrant.objects.count(),
            ),
            grant_counts,
        )
        self.assertEqual(AuditEntry.objects.filter(system_actor="seed_warehouse_demo").count(), audit_count)

    def test_seed_refuses_non_debug_or_non_local_database(self):
        with override_settings(DEBUG=False):
            with self.assertRaises(CommandError):
                call_command("seed_warehouse_demo", stdout=StringIO())
        database = dict(settings.DATABASES["default"])
        database["HOST"] = "db.example.invalid"
        with override_settings(DEBUG=True, DATABASES={"default": database}):
            with self.assertRaises(CommandError):
                call_command("seed_warehouse_demo", stdout=StringIO())
