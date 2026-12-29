"""Conservative eligibility for a retention preview; never deletes files."""

from django.db.models import Sum

from .qc import effective_received
from .models import QCDecision, QCDiscrepancy, QCExpiryException, QCLotVerification, QCPart, PurchaseReceiptLine


def closed_at(evidence):
    """Receipt evidence is retained until every related lot and discrepancy is decided."""
    timestamps = []
    if evidence.receipt_id:
        lines = PurchaseReceiptLine.objects.filter(receipt_id=evidence.receipt_id, lot__isnull=False)
        lot_ids = list(lines.values_list('lot_id', flat=True))
        for line in lines:
            parts = QCPart.objects.filter(lot_id=line.lot_id).exclude(revisions__approved=True)
            # Rejected goods still need a disposition workflow; retaining them is conservative.
            if parts.exclude(status='RELEASED').exists():
                return None
            if (parts.aggregate(total=Sum('quantity'))['total'] or 0) != effective_received(line):
                return None
            decisions = QCDecision.objects.filter(part__lot_id=line.lot_id)
            if decisions.count() != parts.count():
                return None
            timestamps.extend(decisions.values_list('decided_at', flat=True))
        discrepancies = QCDiscrepancy.objects.filter(receipt_id=evidence.receipt_id)
        verifications = QCLotVerification.objects.filter(lot_id__in=lot_ids)
        exceptions = QCExpiryException.objects.filter(part__lot_id__in=lot_ids)
        if discrepancies.filter(resolved_at__isnull=True).exists() or verifications.filter(accepted__isnull=True).exists() or exceptions.filter(approved__isnull=True).exists():
            return None
        timestamps.extend(discrepancies.values_list('resolved_at', flat=True))
        timestamps.extend(verifications.values_list('verified_at', flat=True))
        timestamps.extend(exceptions.values_list('decided_at', flat=True))
    elif evidence.discrepancy_id:
        if evidence.discrepancy.resolved_at is None:
            return None
        timestamps.append(evidence.discrepancy.resolved_at)
    else:
        return None
    return max(timestamps) if timestamps and all(timestamps) else None


def preview_eligible(evidence, rule, now):
    if evidence.retention_hold or (evidence.retain_until and evidence.retain_until > now):
        return False
    closed = closed_at(evidence)
    if closed is None:
        return False
    days = rule.retention_days
    if evidence.purpose.startswith('DOCUMENT:'):
        specific = rule.document_retention_days.get(evidence.purpose[9:])
        if type(specific) is not int or specific <= 0:
            return False
        days = max(days, specific)
    return (now - max(closed, evidence.uploaded_at)).days >= days
