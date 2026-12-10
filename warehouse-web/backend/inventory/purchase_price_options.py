"""Shared effective-price criteria for PO validation and warehouse lookups."""

from django.db.models import Q
from django.utils import timezone

from .models import SupplierPriceVersion


def effective_approved_prices():
    now = timezone.now()
    return SupplierPriceVersion.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=now.date()),
        valid_from__lte=now.date(), approved_at__lte=now,
        status=SupplierPriceVersion.Status.APPROVED, supplier__is_active=True,
    )
