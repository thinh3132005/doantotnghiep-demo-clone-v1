from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from .fields import PositiveBaseQuantityField


class UnitOfMeasure(models.Model):
    """Sales-owned code used as a product's base unit (FR-01, D-07, D-17)."""

    code = models.CharField(max_length=64)
    name = models.CharField(max_length=255)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=r"^[^[:space:]](.*[^[:space:]])?$"),
                name="sales_unit_code_trimmed_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(name__regex=r"[^[:space:]]"), name="sales_unit_name_nonempty"
            ),
            models.UniqueConstraint(Lower("code"), name="sales_unit_code_ci_unique"),
        ]

    def save(self, *args, **kwargs):
        self.code = self.code.strip()
        self.name = self.name.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} - {self.name}"


class Product(models.Model):
    """Canonical SKU owned by Sales and referenced by the other domains."""

    sku = models.CharField(max_length=128)
    name = models.CharField(max_length=255)
    base_unit = models.ForeignKey(
        UnitOfMeasure, on_delete=models.PROTECT, related_name="products"
    )
    # Unconfigured SKUs cannot be used in quantity-bearing transactions.
    quantity_step = PositiveBaseQuantityField(
        max_digits=18, decimal_places=6, null=True, blank=True
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(sku__regex=r"^[^[:space:]](.*[^[:space:]])?$"),
                name="sales_product_sku_trimmed_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(name__regex=r"[^[:space:]]"), name="sales_product_name_nonempty"
            ),
            models.UniqueConstraint(Lower("sku"), name="sales_product_sku_ci_unique"),
            models.CheckConstraint(
                condition=Q(quantity_step__gt=0), name="sales_product_step_positive"
            ),
        ]

    def save(self, *args, **kwargs):
        self.sku = self.sku.strip()
        self.name = self.name.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.sku} - {self.name}"
