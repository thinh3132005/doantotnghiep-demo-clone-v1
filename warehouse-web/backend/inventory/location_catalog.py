"""Inventory-owned directory rules for stock locations and store mappings."""

from hashlib import sha256
from decimal import Decimal
import json

from django.core.exceptions import ValidationError
from django.db.models import F, Q, Sum

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile


from .business_time import business_date
from .counter_returns import RETURN_SOURCE, SALE_SOURCE, ReturnBalance
from .models import (
    DeliveryReturnDiscrepancy, DeliveryReturnLine, InventoryCommandResult, ReplenishmentProposal, StockLocation,
    StockPosition, StockReservation, Stocktake, StockTransfer, Store, StoreProfile,
)
from .purchase_replenishment import purchase_allocation_lines, purchase_allocation_quantities, purchase_basis_expired


VIEW = "inventory.location_catalog.view"
CREATE = "inventory.location_catalog.create"
EDIT = "inventory.location_catalog.edit"
STATUS = "inventory.location_catalog.status"
MAP = "inventory.location_catalog.map"
ACTIONS = (VIEW, CREATE, EDIT, STATUS, MAP)
PROFILES = (StaffProfile.ADMINISTRATION, StaffProfile.MANAGEMENT)


class CatalogConflict(ValidationError):
    pass


def grants(user):
    return set(StaffActionGrant.objects.filter(
        profile_grant__user=user, profile_grant__profile__in=PROFILES, action_code__in=ACTIONS,
    ).values_list("action_code", flat=True)) if user.is_active else set()


def assigned_points(user):
    return StaffLocationGrant.objects.filter(user=user).values("location_id")


def require(user, action, *points):
    if action not in grants(user) or any(
        not StaffLocationGrant.objects.filter(user=user, location=point).exists() for point in points
    ):
        raise PermissionError("Không có quyền thao tác danh mục tại điểm tồn yêu cầu.")


def managed_points(user):
    return StockLocation.objects.filter(pk__in=assigned_points(user))


def read_text(data, field, maximum, *, optional=False):
    raw = data.get(field, "" if optional else None)
    if not isinstance(raw, str) or "\x00" in raw or len(raw.strip()) > maximum or (not optional and not raw.strip()):
        raise ValidationError(f"Trường {field} không hợp lệ.")
    return raw.strip()


def has_history(item):
    """Check durable references and the counter-sale/return result records."""
    for relation in item._meta.related_objects:
        if relation.related_model in (AuditEntry, StaffLocationGrant, Store, StoreProfile) or relation.many_to_many:
            continue
        if relation.related_model._base_manager.filter(**{relation.field.attname: item.pk}).exists():
            return True
    result_field = "result__store_id" if isinstance(item, Store) else "result__location_id"
    return InventoryCommandResult.objects.filter(**{result_field: item.pk}).exists()


def location_data(point):
    return {
        "id": point.pk, "code": point.code, "name": point.name, "address": point.address,
        "is_central": point.is_central, "is_active": point.is_active,
        "store_code": point.store.code if hasattr(point, "store") else None,
    }


def location_detail_data(point):
    return {
        **location_data(point),
        "contact_name": point.contact_name,
        "contact_phone": point.contact_phone,
        "area_sqm": format(point.area_sqm, ".2f") if point.area_sqm is not None else None,
    }


def store_data(store):
    point = store.stock_location
    return {
        "id": store.pk, "code": store.code, "name": point.name,
        "location": {"id": point.pk, "code": point.code, "name": point.name, "is_active": point.is_active},
        "is_active": point.is_active,
    }


PROFILE_FIELDS = {"name": 255, "address": 4000, "contact_name": 255, "contact_phone": 64}


def profile_values(raw, previous):
    if not isinstance(raw, dict) or not raw or raw.keys() - PROFILE_FIELDS.keys():
        raise ValidationError("Cần nhập hồ sơ cửa hàng hợp lệ.")
    values = {**(previous or {}), **raw}
    if not isinstance(values.get("name"), str) or not values["name"].strip():
        raise ValidationError("Cần nhập tên cửa hàng.")
    values = {key: read_text(values, key, size, optional=key != "name") for key, size in PROFILE_FIELDS.items()}
    phone = values["contact_phone"]
    if phone and (not any(c.isdecimal() for c in phone) or any(
        not c.isdecimal() and c not in "+().- " for c in phone
    )):
        raise ValidationError("Số điện thoại cửa hàng không hợp lệ.")
    return values


def store_summary(store):
    profile = getattr(store, "profile", None)
    return {**store_data(store), "store_name": profile.name if profile else "", "has_profile": profile is not None}


def store_detail(store):
    data = store_summary(store)
    data["profile"] = {key: getattr(store.profile, key) for key in PROFILE_FIELDS} if data["has_profile"] else None
    return data


def revision(data):
    return '"' + sha256(json.dumps(data, sort_keys=True).encode()).hexdigest() + '"'


def audit(user, kind, item_id, point, before, after, reason):
    AuditEntry.objects.create(
        actor=user, action=f"inventory.location_catalog.{kind}", target_kind=kind,
        target_id=str(item_id), location=point, before_state=before, after_state=after, reason=reason,
    )


def _open_counter_returns(point):
    records = InventoryCommandResult.objects.filter(source=RETURN_SOURCE, result__location_id=point.pk)
    for item in records:
        sale = InventoryCommandResult.objects.filter(source=SALE_SOURCE, event_id=item.result["sale_ref"]).first()
        if sale is None:
            return True
        balance = ReturnBalance(item, sale.result)
        if any(balance.pending(line["line_ref"]) for line in item.result["lines"]):
            return True
        if any(ref not in balance.inspected and balance.decisions.get(ref, {}).get("status") != "RESOLVED_OUTSIDE"
               for ref in balance.observations):
            return True
    return False


def _open_proposals(point):
    proposals = ReplenishmentProposal.objects.filter(Q(source=point) | Q(destinations=point)).distinct()
    if proposals.filter(status=ReplenishmentProposal.Status.PENDING).exists():
        return True
    for proposal in proposals.filter(status=ReplenishmentProposal.Status.ACCEPTED):
        if proposal.kind == ReplenishmentProposal.Kind.PURCHASE:
            quantities = purchase_allocation_quantities(
                proposal, list(purchase_allocation_lines().filter(purchase_proposal=proposal)),
            )
            if quantities["received"] < quantities["allocated"] or (
                quantities["remaining"] > 0 and not purchase_basis_expired(proposal.snapshot, business_date())
            ):
                return True
        else:
            codes = proposal.accepted
            if point.pk != proposal.source_id:
                codes = {code: quantity for code, quantity in codes.items()
                         if hasattr(point, "store") and code == point.store.code}
            closed = set(proposal.drafts.filter(
                transfer__status__in=(StockTransfer.Status.COMPLETED, StockTransfer.Status.CLOSED),
            ).values_list("destination__store__code", flat=True))
            if any(Decimal(quantity) > 0 and code not in closed for code, quantity in codes.items()):
                return True
    return False


def deactivation_reasons(point):
    reasons = []
    if point.is_central:
        reasons.append("Kho trung tâm đang là điểm mặc định của mua hàng, nhận hàng, QC và bổ sung.")
    if StockPosition.objects.filter(location=point).filter(
        Q(physical__gt=0) | Q(reserved__gt=0) | Q(quarantined__gt=0)
    ).exists():
        reasons.append("Điểm tồn còn số dư vật lý, tồn giữ hoặc tồn cách ly.")
    if StockTransfer.objects.filter(Q(source=point) | Q(destination=point), status__in=(
        StockTransfer.Status.DRAFT, StockTransfer.Status.APPROVED, StockTransfer.Status.IN_TRANSIT,
        StockTransfer.Status.PARTIAL, StockTransfer.Status.REVIEW,
    )).exists():
        reasons.append("Điểm tồn còn phiếu điều chuyển đang xử lý.")
    if Stocktake.objects.filter(location=point, status__in=(Stocktake.Status.DRAFT, Stocktake.Status.SUBMITTED)).exists():
        reasons.append("Điểm tồn còn phiếu kiểm kê đang xử lý.")
    if StockReservation.objects.filter(location=point, status=StockReservation.Status.ACTIVE).exists():
        reasons.append("Điểm tồn còn lượt giữ hàng chưa kết thúc.")
    legacy_lines = DeliveryReturnLine.objects.filter(delivery_return__reservation__location=point).annotate(
        received=Sum("deliveryreturnreceiptline__quantity", default=0),
    )
    if (_open_counter_returns(point)
            or legacy_lines.filter(expected__gt=F("closed_shortage") + F("received")).exists()
            or DeliveryReturnDiscrepancy.objects.filter(
                delivery_return__reservation__location=point, decision__isnull=True,
            ).exists()):
        reasons.append("Điểm tồn còn hồ sơ hàng trả cần đối soát.")
    if _open_proposals(point):
        reasons.append("Điểm tồn còn đề xuất bổ sung hoặc cam kết mua/điều chuyển.")
    return reasons
