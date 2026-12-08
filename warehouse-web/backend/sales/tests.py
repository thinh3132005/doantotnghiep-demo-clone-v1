from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from .models import Product, UnitOfMeasure
from .quantities import validate_sku_quantity


class SharedCatalogContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.unit = UnitOfMeasure.objects.create(code="  piece  ", name="  Cái  ")

    def test_product_uses_canonical_sku_and_base_unit_code(self):
        product = Product.objects.create(
            sku="  SkU-001  ", name="  Sản phẩm A  ", base_unit=self.unit
        )

        self.assertEqual(product.sku, "SkU-001")
        self.assertEqual(product.name, "Sản phẩm A")
        self.assertEqual(product.base_unit.code, "piece")
        self.assertEqual(self.unit.name, "Cái")

    def test_sku_is_unique_ignoring_case(self):
        Product.objects.create(sku="SKU-001", name="Sản phẩm A", base_unit=self.unit)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(sku=" sku-001 ", name="Sản phẩm B", base_unit=self.unit)

        self.assertEqual(Product.objects.count(), 1)

    def test_blank_or_whitespace_only_fields_are_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(sku="  ", name="Sản phẩm A", base_unit=self.unit)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(sku="SKU-002", name="  ", base_unit=self.unit)

        with self.assertRaises(IntegrityError), transaction.atomic():
            UnitOfMeasure.objects.create(code="  ", name="Đơn vị")

        with self.assertRaises(IntegrityError), transaction.atomic():
            UnitOfMeasure.objects.bulk_create(
                [UnitOfMeasure(code="box", name="  ")]
            )

    def test_bulk_import_cannot_bypass_sku_edge_whitespace_rule(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.bulk_create(
                [Product(sku="  SKU-004", name="Sản phẩm A", base_unit=self.unit)]
            )

    def test_unit_code_is_unique_ignoring_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            UnitOfMeasure.objects.create(code="PIECE", name="Đơn vị khác")

    def test_referenced_base_unit_cannot_be_deleted(self):
        Product.objects.create(sku="SKU-003", name="Sản phẩm A", base_unit=self.unit)

        with self.assertRaises(ProtectedError):
            self.unit.delete()

    def test_unconfigured_sku_has_no_default_step_and_cannot_accept_quantity(self):
        product = Product.objects.create(
            sku="SKU-005", name="Sản phẩm A", base_unit=self.unit
        )

        self.assertIsNone(product.quantity_step)
        with self.assertRaises(ValidationError):
            validate_sku_quantity(product, Decimal("1"))

    def test_sku_quantity_must_be_an_exact_multiple_of_its_step(self):
        product = Product.objects.create(
            sku="SKU-006",
            name="Sản phẩm A",
            base_unit=self.unit,
            quantity_step=Decimal("0.25"),
        )
        product.refresh_from_db()
        self.assertEqual(product.quantity_step, Decimal("0.25"))

        self.assertEqual(
            validate_sku_quantity(product, Decimal("1.25")), Decimal("1.25")
        )
        with self.assertRaises(ValidationError):
            validate_sku_quantity(product, Decimal("1.20"))
        with self.assertRaises(ValidationError):
            validate_sku_quantity(product, Decimal("0"))

    def test_orm_rejects_step_that_would_be_rounded_or_exceed_precision(self):
        for invalid_step in (
            Decimal("1.0000001"),
            Decimal("1000000000000"),
            Decimal("0"),
            Decimal("-1"),
            Decimal("NaN"),
            1.0,
        ):
            with self.subTest(invalid_step=invalid_step):
                with self.assertRaises(ValidationError), transaction.atomic():
                    Product.objects.create(
                        sku="SKU-007",
                        name="Sản phẩm A",
                        base_unit=self.unit,
                        quantity_step=invalid_step,
                    )
        self.assertFalse(Product.objects.filter(sku="SKU-007").exists())

    def test_queryset_update_cannot_silently_round_step(self):
        product = Product.objects.create(
            sku="SKU-008", name="Sản phẩm A", base_unit=self.unit
        )

        with self.assertRaises(ValidationError), transaction.atomic():
            Product.objects.filter(pk=product.pk).update(
                quantity_step=Decimal("1.0000001")
            )
        product.refresh_from_db()
        self.assertIsNone(product.quantity_step)

    def test_bulk_create_cannot_silently_round_step(self):
        with self.assertRaises(ValidationError), transaction.atomic():
            Product.objects.bulk_create(
                [
                    Product(
                        sku="SKU-010",
                        name="Sản phẩm A",
                        base_unit=self.unit,
                        quantity_step=Decimal("1.0000001"),
                    )
                ]
            )
        self.assertFalse(Product.objects.filter(sku="SKU-010").exists())

    def test_quantity_validator_rejects_overprecision_without_rounding(self):
        product = Product.objects.create(
            sku="SKU-009",
            name="Sản phẩm A",
            base_unit=self.unit,
            quantity_step=Decimal("0.000001"),
        )

        self.assertEqual(
            validate_sku_quantity(product, Decimal("0.000001")),
            Decimal("0.000001"),
        )
        for invalid_quantity in (Decimal("1.0000001"), Decimal("1.0000000")):
            with self.subTest(invalid_quantity=invalid_quantity):
                with self.assertRaises(ValidationError):
                    validate_sku_quantity(product, invalid_quantity)
