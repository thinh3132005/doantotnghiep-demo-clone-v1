"""Inventory-owned transfer documents. No Sales models are changed."""
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower
from .fields import SignedBaseQuantityField


class TransferSourcePlan(models.Model):
    source = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT)
    product = models.ForeignKey('sales.Product', on_delete=models.PROTECT)
    planned_demand = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    safety_stock = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    effective_from = models.DateField()
    effective_until = models.DateField(null=True, blank=True)
    reason = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(planned_demand__gte=0, safety_stock__gte=0), name='transfer_plan_nonnegative'), models.CheckConstraint(condition=Q(effective_until__isnull=True) | Q(effective_until__gte=F('effective_from')), name='transfer_plan_dates')]


class StockTransfer(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Chờ duyệt'
        APPROVED = 'APPROVED', 'Đã duyệt và giữ hàng'
        IN_TRANSIT = 'IN_TRANSIT', 'Đang vận chuyển'
        PARTIAL = 'PARTIAL', 'Nhận một phần'
        REVIEW = 'REVIEW', 'Chờ đối soát'
        COMPLETED = 'COMPLETED', 'Đã nhận đủ'
        CLOSED = 'CLOSED', 'Đã kết thúc có sai lệch'
        CANCELLED = 'CANCELLED', 'Đã hủy trước xuất'
        REJECTED = 'REJECTED', 'Đã từ chối'

    code = models.CharField(max_length=128)
    source = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT, related_name='outgoing_transfers')
    destination = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT, related_name='incoming_transfers')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    reason = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='transfers_created')
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='transfers_approved')
    approved_at = models.DateTimeField(null=True)
    dispatched_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='transfers_dispatched')
    dispatched_at = models.DateTimeField(null=True)
    protection_snapshot = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(Lower('code'), name='transfer_code_ci_unique'), models.CheckConstraint(condition=~Q(source=F('destination')), name='transfer_distinct_locations'), models.CheckConstraint(condition=Q(status__in=['DRAFT','APPROVED','IN_TRANSIT','PARTIAL','REVIEW','COMPLETED','CLOSED','CANCELLED','REJECTED']), name='transfer_known_status')]


class TransferLine(models.Model):
    transfer = models.ForeignKey(StockTransfer, on_delete=models.PROTECT, related_name='lines')
    product = models.ForeignKey('sales.Product', on_delete=models.PROTECT)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['transfer','product'], name='transfer_sku_unique'), models.CheckConstraint(condition=Q(quantity__gt=0), name='transfer_line_positive')]


class TransferAllocation(models.Model):
    line = models.ForeignKey(TransferLine, on_delete=models.PROTECT, related_name='allocations')
    lot = models.ForeignKey('inventory.StockLot', on_delete=models.PROTECT)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    received = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal('0'))
    closed_shortage = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal('0'))

    class Meta:
        constraints = [models.UniqueConstraint(fields=['line','lot'], name='transfer_allocation_unique'), models.CheckConstraint(condition=Q(quantity__gt=0, received__gte=0, closed_shortage__gte=0) & Q(quantity__gte=F('received') + F('closed_shortage')), name='transfer_allocation_balance')]


class TransferReceipt(models.Model):
    code = models.CharField(max_length=128)
    transfer = models.ForeignKey(StockTransfer, on_delete=models.PROTECT, related_name='receipts')
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    received_at = models.DateTimeField(auto_now_add=True)
    reason = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(Lower('code'), name='transfer_receipt_code_unique')]


class TransferReceiptLine(models.Model):
    receipt = models.ForeignKey(TransferReceipt, on_delete=models.PROTECT, related_name='lines')
    allocation = models.ForeignKey(TransferAllocation, on_delete=models.PROTECT)
    good = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    damaged = SignedBaseQuantityField(max_digits=18, decimal_places=6)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['receipt','allocation'], name='transfer_receipt_allocation_unique'), models.CheckConstraint(condition=Q(good__gte=0, damaged__gte=0) & (Q(good__gt=0) | Q(damaged__gt=0)), name='transfer_receipt_positive')]


class TransferIssue(models.Model):
    class Kind(models.TextChoices):
        SHORTAGE = 'SHORTAGE', 'Thiếu chưa nhận'
        DAMAGE = 'DAMAGE', 'Hỏng / quá hạn cách ly'
        EXCESS = 'EXCESS', 'Thừa giữ ngoài sổ'
        WRONG_SKU = 'WRONG_SKU', 'Sai SKU giữ ngoài sổ'

    transfer = models.ForeignKey(StockTransfer, on_delete=models.PROTECT, related_name='issues')
    allocation = models.ForeignKey(TransferAllocation, null=True, blank=True, on_delete=models.PROTECT)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    observed_sku = models.CharField(max_length=128)
    quantity_unit = models.CharField(max_length=64)
    holding_location = models.CharField(max_length=255)
    description = models.TextField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='transfer_issues_recorded')
    recorded_at = models.DateTimeField(auto_now_add=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='transfer_issues_resolved')
    resolved_at = models.DateTimeField(null=True)
    resolution = models.TextField(blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name='transfer_issue_positive'), models.CheckConstraint(condition=(Q(kind__in=['SHORTAGE','DAMAGE'], allocation__isnull=False) | Q(kind__in=['EXCESS','WRONG_SKU'], allocation__isnull=True)), name='transfer_issue_scope')]
