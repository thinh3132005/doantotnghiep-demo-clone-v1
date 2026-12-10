from django.conf import settings
from django.db import models
from django.db.models import Q

from .fields import SignedBaseQuantityField


class StoreReplenishmentPolicy(models.Model):
    store = models.ForeignKey('inventory.Store', on_delete=models.PROTECT)
    product = models.ForeignKey('sales.Product', on_delete=models.PROTECT)
    effective_from = models.DateField()
    lead_time_days = models.PositiveSmallIntegerField()
    safety_stock = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['store', 'product', 'effective_from'], name='replenishment_policy_version_unique'),
            models.CheckConstraint(condition=Q(lead_time_days__range=(1, 30)), name='replenishment_policy_lead_time_bounds'),
            models.CheckConstraint(condition=Q(safety_stock__gte=0), name='replenishment_policy_safety_nonnegative'),
        ]


class PurchaseReplenishmentPolicy(models.Model):
    source = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT)
    product = models.ForeignKey('sales.Product', on_delete=models.PROTECT)
    effective_from = models.DateField()
    lead_time_days = models.PositiveSmallIntegerField()
    minimum_order = SignedBaseQuantityField(max_digits=18, decimal_places=6, null=True, blank=True)
    pack_multiple = SignedBaseQuantityField(max_digits=18, decimal_places=6, null=True, blank=True)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['source', 'product', 'effective_from'],
                                    name='purchase_replenishment_policy_version_unique'),
            models.CheckConstraint(condition=Q(lead_time_days__range=(1, 30)),
                                   name='purchase_replenishment_lead_time_bounds'),
            models.CheckConstraint(condition=Q(minimum_order__gt=0) | Q(minimum_order__isnull=True),
                                   name='purchase_replenishment_positive_moq'),
            models.CheckConstraint(condition=Q(pack_multiple__gt=0) | Q(pack_multiple__isnull=True),
                                   name='purchase_replenishment_positive_pack'),
        ]


class ReplenishmentProposal(models.Model):
    class Kind(models.TextChoices):
        TRANSFER = 'TRANSFER', 'Điều chuyển'
        PURCHASE = 'PURCHASE', 'Mua bổ sung'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Chờ xem xét'
        ACCEPTED = 'ACCEPTED', 'Đã chấp nhận'
        REJECTED = 'REJECTED', 'Đã từ chối'
        SUPERSEDED = 'SUPERSEDED', 'Đã thay phiên bản'

    source = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.TRANSFER)
    product = models.ForeignKey('sales.Product', on_delete=models.PROTECT)
    destinations = models.ManyToManyField(
        'inventory.StockLocation', through='ReplenishmentProposalDestination', related_name='replenishment_proposals',
    )
    previous = models.OneToOneField('self', null=True, blank=True, on_delete=models.PROTECT, related_name='revision')
    snapshot = models.JSONField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    reviewed_at = models.DateTimeField(null=True)
    reason = models.TextField(blank=True)
    accepted = models.JSONField(default=dict)


class ReplenishmentProposalDestination(models.Model):
    proposal = models.ForeignKey(ReplenishmentProposal, on_delete=models.PROTECT)
    location = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['proposal', 'location'], name='replenishment_proposal_destination_unique'),
        ]


class ReplenishmentTransferDraft(models.Model):
    proposal = models.ForeignKey(ReplenishmentProposal, on_delete=models.PROTECT, related_name='drafts')
    destination = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT)
    transfer = models.OneToOneField('inventory.StockTransfer', on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['proposal', 'destination'], name='replenishment_one_draft_per_destination'),
        ]
