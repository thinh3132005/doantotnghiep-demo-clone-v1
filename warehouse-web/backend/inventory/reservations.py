"""Internal all-or-nothing online cart reservation for Sales."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from sales.models import Product
from sales.quantities import validate_positive_base_quantity, validate_sku_quantity
from access_audit.models import AuditEntry

from .location_activity import require_active_locations
from .ledger import apply_stock_change
from .business_time import business_date
from .models import (
    InventoryCommandResult,
    StockPosition,
    StockReservation,
    StockReservationAllocation,
    StockReservationLine,
    Store,
)


@dataclass(frozen=True)
class CartLine:
    order_line_ref: str
    sku: str
    quantity_base: Decimal


@dataclass(frozen=True)
class AvailabilityLine:
    sku: str
    quantity_base: Decimal


def _code(value, label, limit=128):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValidationError(f"Invalid {label}.")
    return value.strip()


def _lines(lines):
    if not isinstance(lines, Sequence) or isinstance(lines, (str, bytes)) or not lines:
        raise ValidationError("Cart must contain at least one line.")
    prepared = []
    seen = set()
    for line in lines:
        if not isinstance(line, CartLine):
            raise ValidationError("Invalid cart line.")
        line_ref = _code(line.order_line_ref, "order line reference")
        if line_ref in seen:
            raise ValidationError("Duplicate order line reference.")
        seen.add(line_ref)
        sku = _code(line.sku, "SKU")
        validate_positive_base_quantity(line.quantity_base)
        prepared.append(CartLine(line_ref, sku, line.quantity_base))
    return tuple(sorted(prepared, key=lambda line: line.order_line_ref))


def _digest(order_ref, store_code, stock_location_code, lines):
    payload = {
        "operation": "reserve_cart",
        "order_ref": order_ref,
        "store_code": store_code.casefold(),
        "stock_location_code": stock_location_code.casefold(),
        "lines": [
            {
                "order_line_ref": line.order_line_ref,
                "sku": line.sku.casefold(),
                "quantity_base": f"{line.quantity_base:.6f}",
            }
            for line in lines
        ],
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _result_time(value):
    return value.isoformat().replace("+00:00", "Z")


def check_availability(*, store_code: str, lines: Sequence[AvailabilityLine]) -> dict:
    """Read a non-locking cart snapshot at one store; reserve_cart decides the final hold."""

    store_code = _code(store_code, "store code")
    if not isinstance(lines, Sequence) or isinstance(lines, (str, bytes)) or not lines:
        raise ValidationError("Cart must contain at least one line.")
    store = Store.objects.select_related("stock_location").filter(code__iexact=store_code).first()
    if store is None or not store.stock_location.is_active:
        raise ValidationError("Unknown store or inactive stock location.")

    products = {}
    requested = {}
    for line in lines:
        if not isinstance(line, AvailabilityLine):
            raise ValidationError("Invalid availability line.")
        sku = _code(line.sku, "SKU")
        key = sku.casefold()
        if key not in products:
            product = Product.objects.filter(sku__iexact=sku).first()
            if product is None:
                raise ValidationError("Unknown SKU.")
            products[key] = product
            requested[product.pk] = Decimal("0")
        product = products[key]
        validate_sku_quantity(product, line.quantity_base)
        requested[product.pk] += line.quantity_base
        validate_positive_base_quantity(requested[product.pk])

    today = business_date()
    positions = StockPosition.objects.filter(
        location=store.stock_location,
        lot__product_id__in=requested,
    ).filter(Q(lot__expires_on__isnull=True) | Q(lot__expires_on__gte=today))
    available = {product_id: Decimal("0") for product_id in requested}
    for position in positions.select_related("lot"):
        available[position.lot.product_id] += position.available

    result_lines = []
    for product in sorted(products.values(), key=lambda product: product.sku.casefold()):
        result_lines.append(
            {
                "sku": product.sku,
                "requested_quantity_base": f"{requested[product.pk]:.6f}",
                "available_quantity_base": f"{available[product.pk]:.6f}",
                "sufficient": available[product.pk] >= requested[product.pk],
            }
        )
    return {
        "store_code": store.code,
        "stock_location_code": store.stock_location.code,
        "can_fulfill": all(line["sufficient"] for line in result_lines),
        "lines": result_lines,
    }


def get_command_result(*, source: str, event_id: str) -> dict | None:
    """Read a saved Sales command outcome when the original response is unknown."""

    if source != "sales":
        raise ValidationError("Only Sales may look up an online cart command.")
    event_id = _code(event_id, "event ID")
    return InventoryCommandResult.objects.filter(source=source, event_id=event_id).values(
        "operation", "result"
    ).first()


@transaction.atomic
def reserve_cart(
    *,
    source: str,
    event_id: str,
    order_ref: str,
    store_code: str,
    stock_location_code: str,
    lines: Sequence[CartLine],
) -> dict:
    """Hold every line at one mapped store or none; repeated events return saved results."""

    if source != "sales":
        raise ValidationError("Only Sales may reserve an online cart.")
    event_id = _code(event_id, "event ID")
    order_ref = _code(order_ref, "order reference")
    store_code = _code(store_code, "store code")
    stock_location_code = _code(stock_location_code, "stock location code")
    lines = _lines(lines)
    payload_hash = _digest(order_ref, store_code, stock_location_code, lines)

    command, created = InventoryCommandResult.objects.get_or_create(
        source=source,
        event_id=event_id,
        defaults={"operation": "reserve_cart", "payload_hash": payload_hash},
    )
    if not created:
        if command.operation != "reserve_cart" or command.payload_hash != payload_hash:
            raise ValidationError("Event key conflicts with a different request.")
        return command.result

    store = Store.objects.select_for_update(of=("self",)).select_related("stock_location").filter(code__iexact=store_code).first()
    if store is None or store.stock_location.code.casefold() != stock_location_code.casefold():
        raise ValidationError("Store and stock location do not match.")
    location = store.stock_location
    require_active_locations([location.pk])

    products = {}
    for line in lines:
        key = line.sku.casefold()
        if key not in products:
            product = Product.objects.filter(sku__iexact=line.sku).first()
            if product is None:
                raise ValidationError("Unknown SKU.")
            products[key] = product
        validate_sku_quantity(products[key], line.quantity_base)

    if StockReservation.objects.filter(order_ref=order_ref).exists():
        command.result = {"status": "ORDER_CONFLICT", "order_ref": order_ref}
        command.save(update_fields=["result"])
        return command.result

    today = business_date()
    candidate_ids = list(
        StockPosition.objects.filter(
            location=location, lot__product_id__in=[p.pk for p in products.values()]
        )
        .filter(Q(lot__expires_on__isnull=True) | Q(lot__expires_on__gte=today))
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    positions = [
        StockPosition.objects.select_related("lot__product")
        .select_for_update(of=("self",))
        .get(pk=pk)
        for pk in candidate_ids
    ]
    available = {position.pk: position.available for position in positions}
    needed = {}
    for line in lines:
        product = products[line.sku.casefold()]
        needed[product.pk] = needed.get(product.pk, Decimal("0")) + line.quantity_base
        validate_positive_base_quantity(needed[product.pk])
    insufficient = [
        product.sku
        for product in products.values()
        if sum(
            (available[position.pk] for position in positions if position.lot.product_id == product.pk),
            Decimal("0"),
        ) < needed[product.pk]
    ]
    if insufficient:
        command.result = {"status": "INSUFFICIENT_STOCK", "skus": sorted(insufficient)}
        command.save(update_fields=["result"])
        return command.result

    held_at = timezone.now()
    reservation, created = StockReservation.objects.get_or_create(
        order_ref=order_ref,
        defaults={
            "request": command,
            "store": store,
            "location": location,
            "held_at": held_at,
            "expires_at": held_at + timedelta(minutes=10),
        },
    )
    if not created:
        command.result = {"status": "ORDER_CONFLICT", "order_ref": order_ref}
        command.save(update_fields=["result"])
        return command.result

    by_product = {}
    for position in positions:
        by_product.setdefault(position.lot.product_id, []).append(position)
    for product_positions in by_product.values():
        product_positions.sort(
            key=lambda position: (
                position.lot.expires_on is None,
                position.lot.expires_on or date.max,
                position.lot_id,
            )
        )

    result_lines = []
    for item in lines:
        product = products[item.sku.casefold()]
        reserved_line = StockReservationLine.objects.create(
            reservation=reservation,
            order_line_ref=item.order_line_ref,
            product=product,
            quantity=item.quantity_base,
        )
        remaining = item.quantity_base
        for position in by_product.get(product.pk, ()):
            take = min(remaining, available[position.pk])
            if take <= 0:
                continue
            apply_stock_change(
                location=location,
                lot=position.lot,
                reserved_delta=take,
                system_actor="sales.checkout",
                reason="Giữ hàng cho đơn online chờ thanh toán",
                reference=order_ref,
            )
            StockReservationAllocation.objects.create(
                line=reserved_line, lot=position.lot, quantity=take
            )
            available[position.pk] -= take
            remaining -= take
            if remaining == 0:
                break
        if remaining != 0:
            raise RuntimeError("Reserved stock changed after availability was locked.")
        result_lines.append(
            {
                "order_line_ref": item.order_line_ref,
                "sku": product.sku,
                "quantity_base": f"{item.quantity_base:.6f}",
            }
        )

    held_at = timezone.now()
    reservation.held_at = held_at
    reservation.expires_at = held_at + timedelta(minutes=10)
    reservation.save(update_fields=["held_at", "expires_at"])
    command.result = {
        "status": "HELD",
        "order_ref": order_ref,
        "reservation_ref": str(reservation.pk),
        "store_code": store.code,
        "stock_location_code": location.code,
        "held_at": _result_time(held_at),
        "expires_at": _result_time(reservation.expires_at),
        "lines": result_lines,
    }
    command.save(update_fields=["result"])
    return command.result


@transaction.atomic
def release_reservation(
    *,
    source: str,
    event_id: str,
    order_ref: str,
    reservation_ref: str,
    reason: str,
    approval_ref: str = "",
    approved_by=None,
) -> dict:
    """Release a held cart once after Sales has confirmed expiry or approved cancellation."""

    if source != "sales":
        raise ValidationError("Only Sales may release an online cart.")
    event_id = _code(event_id, "event ID")
    order_ref = _code(order_ref, "order reference")
    reservation_ref = _code(reservation_ref, "reservation reference")
    if not reservation_ref.isascii() or not reservation_ref.isdecimal() or int(reservation_ref) <= 0:
        raise ValidationError("Invalid reservation reference.")
    if reason not in ("PAYMENT_EXPIRED", "CANCEL_APPROVED"):
        raise ValidationError("Unknown release reason.")
    if reason == "CANCEL_APPROVED":
        approval_ref = _code(approval_ref, "approval reference")
        if (
            not isinstance(approved_by, get_user_model())
            or approved_by.pk is None
        ):
            raise ValidationError("A saved approving account is required.")
    elif approval_ref or approved_by is not None:
        raise ValidationError("Expiry release cannot carry an approval.")

    payload = {
        "operation": "release_reservation",
        "order_ref": order_ref,
        "reservation_ref": str(int(reservation_ref)),
        "reason": reason,
        "approval_ref": approval_ref,
        "approved_by_id": approved_by.pk if approved_by is not None else None,
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    command, created = InventoryCommandResult.objects.get_or_create(
        source=source,
        event_id=event_id,
        defaults={"operation": "release_reservation", "payload_hash": payload_hash},
    )
    if not created:
        if command.operation != "release_reservation" or command.payload_hash != payload_hash:
            raise ValidationError("Event key conflicts with a different request.")
        return command.result
    if reason == "CANCEL_APPROVED" and not approved_by.is_active:
        raise ValidationError("An active approving account is required.")

    reservation = StockReservation.objects.select_for_update().filter(
        pk=int(reservation_ref), order_ref=order_ref
    ).first()
    if reservation is None:
        command.result = {"status": "NOT_FOUND", "order_ref": order_ref}
    elif reservation.status == StockReservation.Status.RELEASED:
        command.result = {"status": "ALREADY_RELEASED", "reservation_ref": str(reservation.pk)}
    elif reservation.status != StockReservation.Status.ACTIVE:
        command.result = {"status": "STATE_CONFLICT", "reservation_ref": str(reservation.pk)}
    else:
        if reason == "PAYMENT_EXPIRED" and timezone.now() < reservation.expires_at:
            raise ValidationError("The payment hold has not expired.")
        allocations = {
            item["lot_id"]: item["quantity"]
            for item in StockReservationAllocation.objects.filter(
                line__reservation=reservation
            )
            .values("lot_id")
            .annotate(quantity=Sum("quantity"))
        }
        if not allocations:
            raise RuntimeError("Active reservation has no lot allocations.")
        position_ids = list(
            StockPosition.objects.filter(
                location=reservation.location, lot_id__in=allocations
            )
            .order_by("pk")
            .values_list("pk", flat=True)
        )
        if len(position_ids) != len(allocations):
            raise RuntimeError("Reserved stock position is missing.")
        audit_reason = (
            "Giải phóng giữ chỗ do hết hạn thanh toán"
            if reason == "PAYMENT_EXPIRED"
            else f"Giải phóng giữ chỗ theo quyết định hủy {approval_ref}"
        )
        for position_id in position_ids:
            position = (
                StockPosition.objects.select_related("lot")
                .select_for_update(of=("self",))
                .get(pk=position_id)
            )
            apply_stock_change(
                location=reservation.location,
                lot=position.lot,
                reserved_delta=-allocations[position.lot_id],
                actor=approved_by,
                system_actor="sales.expiry" if approved_by is None else "",
                reason=audit_reason,
                reference=order_ref,
            )
        reservation.status = StockReservation.Status.RELEASED
        reservation.save(update_fields=["status"])
        command.result = {
            "status": "RELEASED",
            "order_ref": order_ref,
            "reservation_ref": str(reservation.pk),
            "reason": reason,
            "approval_ref": approval_ref,
            "released_at": _result_time(timezone.now()),
        }
    command.save(update_fields=["result"])
    return command.result


@transaction.atomic
def handover_reservation(
    *,
    source: str,
    event_id: str,
    order_ref: str,
    reservation_ref: str,
    handover_ref: str,
    actor,
    lines: Sequence[CartLine],
) -> dict:
    """Ship a paid cart once after Sales has verified payment and the handover actor."""

    if source != "sales":
        raise ValidationError("Only Sales may hand over an online cart.")
    event_id = _code(event_id, "event ID")
    order_ref = _code(order_ref, "order reference")
    reservation_ref = _code(reservation_ref, "reservation reference")
    handover_ref = _code(handover_ref, "handover reference")
    if not reservation_ref.isascii() or not reservation_ref.isdecimal() or int(reservation_ref) <= 0:
        raise ValidationError("Invalid reservation reference.")
    if not isinstance(actor, get_user_model()) or actor.pk is None:
        raise ValidationError("A saved handover account is required.")
    lines = _lines(lines)
    normalized_lines = [
        {
            "order_line_ref": line.order_line_ref,
            "sku": line.sku.casefold(),
            "quantity_base": f"{line.quantity_base:.6f}",
        }
        for line in lines
    ]
    payload = {
        "operation": "handover_reservation",
        "order_ref": order_ref,
        "reservation_ref": str(int(reservation_ref)),
        "handover_ref": handover_ref,
        "actor_id": actor.pk,
        "lines": normalized_lines,
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    command, created = InventoryCommandResult.objects.get_or_create(
        source=source,
        event_id=event_id,
        defaults={"operation": "handover_reservation", "payload_hash": payload_hash},
    )
    if not created:
        if command.operation != "handover_reservation" or command.payload_hash != payload_hash:
            raise ValidationError("Event key conflicts with a different request.")
        return command.result
    if not actor.is_active:
        raise ValidationError("An active handover account is required.")

    reservation = StockReservation.objects.select_for_update().filter(
        pk=int(reservation_ref), order_ref=order_ref
    ).first()
    if reservation is None:
        command.result = {"status": "NOT_FOUND", "order_ref": order_ref}
    elif reservation.status == StockReservation.Status.HANDED_OVER:
        command.result = {"status": "ALREADY_HANDED_OVER", "reservation_ref": str(reservation.pk)}
    elif reservation.status != StockReservation.Status.ACTIVE:
        command.result = {"status": "STATE_CONFLICT", "reservation_ref": str(reservation.pk)}
    else:
        saved_lines = sorted(
            (
                {
                    "order_line_ref": line.order_line_ref,
                    "sku": line.product.sku.casefold(),
                    "quantity_base": f"{line.quantity:.6f}",
                }
                for line in StockReservationLine.objects.filter(reservation=reservation)
                .select_related("product")
            ),
            key=lambda line: line["order_line_ref"],
        )
        if normalized_lines != saved_lines:
            command.result = {"status": "LINES_MISMATCH", "reservation_ref": str(reservation.pk)}
        else:
            allocations = {
                item["lot_id"]: item["quantity"]
                for item in StockReservationAllocation.objects.filter(
                    line__reservation=reservation
                )
                .values("lot_id")
                .annotate(quantity=Sum("quantity"))
            }
            if not allocations:
                raise RuntimeError("Active reservation has no lot allocations.")
            position_ids = list(
                StockPosition.objects.filter(
                    location=reservation.location, lot_id__in=allocations
                )
                .order_by("pk")
                .values_list("pk", flat=True)
            )
            if len(position_ids) != len(allocations):
                raise RuntimeError("Reserved stock position is missing.")
            positions = [
                (
                    StockPosition.objects.select_related("lot")
                    .select_for_update(of=("self",))
                    .get(pk=position_id)
                )
                for position_id in position_ids
            ]
            today = business_date()
            expired_lots = sorted(position.lot_id for position in positions
                                  if position.lot.expires_on is not None and position.lot.expires_on < today)
            if expired_lots:
                # Check every allocation before any stock write. Keep the hold for explicit resolution.
                command.result = {
                    "status": "EXPIRED_LOT", "reservation_ref": str(reservation.pk),
                    "order_ref": order_ref, "lot_ids": expired_lots,
                    "business_date": today.isoformat(),
                }
                AuditEntry.objects.create(
                    actor=actor, action="inventory.handover.rejected_expiry",
                    target_kind="StockReservation", target_id=str(reservation.pk),
                    location=reservation.location,
                    before_state={"status": reservation.status},
                    after_state={"status": reservation.status, "result": command.result},
                    reason="Từ chối toàn bộ bàn giao vì lô phân bổ đã hết hạn theo ngày Việt Nam.",
                )
                command.save(update_fields=["result"])
                return command.result
            for position in positions:
                quantity = allocations[position.lot_id]
                apply_stock_change(
                    location=reservation.location,
                    lot=position.lot,
                    physical_delta=-quantity,
                    reserved_delta=-quantity,
                    actor=actor,
                    reason=f"Bàn giao đơn online cho bên giao hàng: {handover_ref}",
                    reference=order_ref,
                )
            reservation.status = StockReservation.Status.HANDED_OVER
            reservation.save(update_fields=["status"])
            command.result = {
                "status": "HANDED_OVER",
                "order_ref": order_ref,
                "reservation_ref": str(reservation.pk),
                "handover_ref": handover_ref,
                "handed_over_at": _result_time(timezone.now()),
            }
    command.save(update_fields=["result"])
    return command.result
