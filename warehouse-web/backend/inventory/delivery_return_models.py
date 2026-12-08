from decimal import Decimal

from django.db import models
from django.db.models import F, Q

from .fields import SignedBaseQuantityField


class DeliveryReturn(models.Model):
    """Expected return from a failed delivery, with no stock effect."""

    reference = models.CharField(max_length=128, unique=True)
    command = models.OneToOneField('inventory.InventoryCommandResult', on_delete=models.PROTECT)
    handover = models.ForeignKey('inventory.InventoryCommandResult', on_delete=models.PROTECT,
                                related_name='expected_delivery_returns')
    reservation = models.ForeignKey('inventory.StockReservation', on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class DeliveryReturnLine(models.Model):
    delivery_return = models.ForeignKey(DeliveryReturn, on_delete=models.PROTECT, related_name='lines')
    shipped_line = models.ForeignKey('inventory.StockReservationLine', on_delete=models.PROTECT)
    expected = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    closed_shortage = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal('0'))

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['delivery_return', 'shipped_line'], name='delivery_return_line_unique'),
            models.CheckConstraint(condition=Q(expected__gt=0), name='delivery_return_expected_positive'),
            models.CheckConstraint(condition=Q(closed_shortage__gte=0, closed_shortage__lte=F('expected')),
                                   name='delivery_return_closed_shortage_bounds'),
        ]


class DeliveryReturnReceiptLine(models.Model):
    """One inspected portion of a shipped lot in an accepted receipt command."""

    command = models.ForeignKey('inventory.InventoryCommandResult', on_delete=models.PROTECT)
    return_line = models.ForeignKey(DeliveryReturnLine, on_delete=models.PROTECT)
    allocation = models.ForeignKey('inventory.StockReservationAllocation', on_delete=models.PROTECT)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    quarantined = models.BooleanField()
    checks = models.JSONField()

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name='delivery_return_receipt_positive')]


class DeliveryReturnDiscrepancy(models.Model):
    """Observed goods held outside stock until a separate decision is made."""

    class Kind(models.TextChoices):
        WRONG_SKU = 'WRONG_SKU', 'Sai SKU'
        UNKNOWN_LOT = 'UNKNOWN_LOT', 'Chưa rõ lô'
        EXCESS = 'EXCESS', 'Thừa so với hồ sơ hoặc lượng đã xuất'

    delivery_return = models.ForeignKey(DeliveryReturn, on_delete=models.PROTECT, related_name='discrepancies')
    command = models.OneToOneField('inventory.InventoryCommandResult', on_delete=models.PROTECT)
    decision = models.OneToOneField('inventory.InventoryCommandResult', on_delete=models.PROTECT,
                                    null=True, related_name='delivery_return_discrepancy_decision')
    kind = models.CharField(max_length=16, choices=Kind.choices)
    observed_sku = models.CharField(max_length=128)
    observed_lot = models.CharField(max_length=128, blank=True)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    unit = models.CharField(max_length=64)
    holding_location = models.CharField(max_length=255)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name='delivery_return_discrepancy_positive')]
