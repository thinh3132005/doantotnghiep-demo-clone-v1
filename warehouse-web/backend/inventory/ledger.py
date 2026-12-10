"""Internal stock ledger primitive; business flows must validate their own prerequisites."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from access_audit.models import AuditEntry
from sales.models import Product
from sales.quantities import validate_positive_base_quantity, validate_sku_quantity

from .location_activity import require_active_locations
from .models import StockLedgerEntry, StockLocation, StockLot, StockPosition


ZERO = Decimal("0")


def _quantity_state(position):
    return {
        "physical": str(position.physical),
        "reserved": str(position.reserved),
        "quarantined": str(position.quarantined),
        "available": str(position.available),
    }


def apply_stock_change(
    *,
    location: StockLocation,
    lot: StockLot,
    physical_delta: Decimal = ZERO,
    reserved_delta: Decimal = ZERO,
    quarantined_delta: Decimal = ZERO,
    actor=None,
    system_actor: str = "",
    reason: str,
    reference: str,
) -> StockPosition:
    """Atomically update one position, ledger entry and audit record.

    This is not a receipt, QC, reservation or handover operation. Those flows must
    check their own approvals and source states before calling this primitive.
    """

    if not isinstance(location, StockLocation) or location.pk is None:
        raise ValidationError("A saved stock location is required.")
    if not isinstance(lot, StockLot) or lot.pk is None:
        raise ValidationError("A saved stock lot is required.")
    if not isinstance(system_actor, str) or len(system_actor.strip()) > 128:
        raise ValidationError("Invalid system actor.")
    system_actor = system_actor.strip()
    valid_user = isinstance(actor, get_user_model()) and actor.pk is not None
    if (actor is not None and not valid_user) or valid_user == bool(system_actor):
        raise ValidationError("Exactly one user or system actor is required.")
    if not isinstance(reason, str) or not reason.strip():
        raise ValidationError("A reason is required.")
    if not isinstance(reference, str) or not reference.strip() or len(reference.strip()) > 128:
        raise ValidationError("A business reference is required.")

    deltas = (physical_delta, reserved_delta, quarantined_delta)
    if any(not isinstance(delta, Decimal) or not delta.is_finite() for delta in deltas):
        raise ValidationError("Quantities must be finite Decimal values.")
    if all(delta == ZERO for delta in deltas):
        raise ValidationError("At least one quantity must change.")
    for delta in deltas:
        if delta != ZERO:
            validate_sku_quantity(lot.product, abs(delta))

    with transaction.atomic():
        require_active_locations([location.pk])
        position, _ = StockPosition.objects.select_for_update().get_or_create(
            location=location, lot=lot
        )
        before = _quantity_state(position)
        next_physical = position.physical + physical_delta
        next_reserved = position.reserved + reserved_delta
        next_quarantined = position.quarantined + quarantined_delta
        if min(next_physical, next_reserved, next_quarantined) < ZERO:
            raise ValidationError("Stock quantities cannot become negative.")
        if next_reserved + next_quarantined > next_physical:
            raise ValidationError("Held and quarantined stock exceeds physical stock.")
        for quantity in (next_physical, next_reserved, next_quarantined):
            if quantity:
                validate_positive_base_quantity(quantity)

        position.physical = next_physical
        position.reserved = next_reserved
        position.quarantined = next_quarantined
        position.save(update_fields=["physical", "reserved", "quarantined"])
        StockLedgerEntry.objects.create(
            location=location,
            lot=lot,
            physical_delta=physical_delta,
            reserved_delta=reserved_delta,
            quarantined_delta=quarantined_delta,
            actor=actor,
            system_actor=system_actor,
            reason=reason.strip(),
            reference=reference.strip(),
        )
        AuditEntry.objects.create(
            actor=actor,
            system_actor=system_actor,
            action="inventory.stock_change",
            target_kind="stock_position",
            target_id=str(position.pk),
            location=location,
            before_state=before,
            after_state=_quantity_state(position),
            reason=reason.strip(),
        )
        return position


def read_stock_snapshot(*, location: StockLocation, sku: str) -> dict:
    """Read current quantities by internal lot; caller enforces its own read scope."""

    if not isinstance(location, StockLocation) or location.pk is None:
        raise ValidationError("A saved stock location is required.")
    if not isinstance(sku, str) or not sku.strip():
        raise ValidationError("A SKU is required.")
    product = Product.objects.filter(sku__iexact=sku.strip()).first()
    if product is None:
        raise ValidationError("Unknown SKU.")
    totals = {key: ZERO for key in ("physical", "reserved", "quarantined", "available")}
    lots = []
    positions = StockPosition.objects.filter(
        location=location, lot__product=product
    ).select_related("lot").order_by("lot_id")
    for position in positions:
        row = {key: getattr(position, key) for key in totals}
        for key, quantity in row.items():
            totals[key] += quantity
        lots.append(
            {
                "lot_id": position.lot_id,
                "supplier_lot_code": position.lot.supplier_lot_code,
                "expires_on": position.lot.expires_on,
                **row,
            }
        )
    return {"location_code": location.code, "sku": product.sku, **totals, "lots": lots}
