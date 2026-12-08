from django.conf import settings
from django.db import models
from django.db.models import Q, F
from django.db.models.functions import Lower
from .fields import SignedBaseQuantityField


class Stocktake(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Đang kiểm đếm'
        SUBMITTED = 'SUBMITTED', 'Chờ duyệt'
        APPROVED = 'APPROVED', 'Đã duyệt và đối soát'
        REJECTED = 'REJECTED', 'Đã từ chối'
        CANCELLED = 'CANCELLED', 'Đã hủy'
    code = models.CharField(max_length=128)
    location = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    reason = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='stocktakes_created')
    created_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='stocktakes_decided')
    decided_at = models.DateTimeField(null=True)
    decision_reason = models.TextField(blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(Lower('code'), name='stocktake_code_unique'), models.CheckConstraint(condition=Q(status__in=['DRAFT','SUBMITTED','APPROVED','REJECTED','CANCELLED']), name='stocktake_known_status')]


class StocktakeLine(models.Model):
    stocktake = models.ForeignKey(Stocktake, on_delete=models.PROTECT, related_name='lines')
    lot = models.ForeignKey('inventory.StockLot', on_delete=models.PROTECT)
    snapshot_physical = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    snapshot_reserved = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    snapshot_quarantined = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    snapshot_ledger_id = models.PositiveBigIntegerField(default=0)
    snapshot_at = models.DateTimeField()
    counted = SignedBaseQuantityField(max_digits=18, decimal_places=6, null=True)
    counted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    counted_at = models.DateTimeField(null=True)
    count_reason = models.TextField(blank=True)
    surplus_verified = models.BooleanField(default=False)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['stocktake','lot'], name='stocktake_lot_unique'), models.CheckConstraint(condition=Q(snapshot_physical__gte=0, snapshot_reserved__gte=0, snapshot_quarantined__gte=0) & Q(snapshot_physical__gte=F('snapshot_reserved') + F('snapshot_quarantined')), name='stocktake_snapshot_balance'), models.CheckConstraint(condition=Q(counted__isnull=True) | Q(counted__gte=0), name='stocktake_count_nonnegative')]


class StocktakeObservation(models.Model):
    stocktake = models.ForeignKey(Stocktake, on_delete=models.PROTECT, related_name='observations')
    observed_sku = models.CharField(max_length=128)
    observed_lot = models.CharField(max_length=128, blank=True)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    unit = models.CharField(max_length=64)
    holding_location = models.CharField(max_length=255)
    reason = models.TextField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name='stocktake_observation_positive')]
