"""Estimated arrivals for planning, never a stock movement."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models import F
from django.utils import timezone

from .business_time import BUSINESS_TIMEZONE
from .models import StockTransfer, TransferAllocation
from .qc import effective_policy
from .transfers import pending


def open_transfer_commitments(location, product, policy, today, window_end):
    statuses = (StockTransfer.Status.APPROVED, StockTransfer.Status.IN_TRANSIT,
                StockTransfer.Status.PARTIAL, StockTransfer.Status.REVIEW)
    rows = TransferAllocation.objects.filter(
        line__product=product, line__transfer__destination=location, line__transfer__status__in=statuses,
        quantity__gt=F('received') + F('closed_shortage'),
    ).select_related('line__transfer', 'lot').order_by('pk')
    expiry_policy = effective_policy(product, on_date=today)
    no_expiry = expiry_policy is not None and expiry_policy.expiry_mode == 'NOT_APPLICABLE'
    result = []
    for row in rows:
        transfer = row.line.transfer
        # The transfer document has no confirmed arrival date.
        dispatch = (timezone.localtime(transfer.dispatched_at, ZoneInfo(BUSINESS_TIMEZONE)).date()
                    if transfer.dispatched_at and transfer.status != StockTransfer.Status.APPROVED else None)
        eta = dispatch + timedelta(days=policy.lead_time_days) if dispatch else None
        sufficient_life = (no_expiry if row.lot.expires_on is None else row.lot.expires_on >= window_end)
        counted = bool(eta and dispatch <= today and today <= eta <= window_end and sufficient_life)
        result.append({'id': row.pk, 'code': transfer.code, 'status': transfer.status,
                       'quantity': str(pending(row)), 'counted': counted,
                       'estimated_arrival': eta.isoformat() if eta else None,
                       'expiry': row.lot.expires_on.isoformat() if row.lot.expires_on else None})
    return result
