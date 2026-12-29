"""Shared effective-price criteria for PO validation and warehouse lookups."""

from django.db.models import Q
from django.utils import timezone

from zoneinfo import ZoneInfo
from .business_time import BUSINESS_TIMEZONE
from .models import SupplierPriceVersion


def effective_approved_prices():
    now = timezone.now()
    today = now.astimezone(ZoneInfo(BUSINESS_TIMEZONE)).date()
    return SupplierPriceVersion.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=today),
        valid_from__lte=today, approved_at__lte=now,
        status=SupplierPriceVersion.Status.APPROVED, supplier__is_active=True,
    )
