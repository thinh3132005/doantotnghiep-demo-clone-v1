"""Draft, submission, and approval services for supplier price versions."""

from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from access_audit.models import AuditEntry, StaffProfile
from sales.models import Product

from .models import Supplier, SupplierPriceVersion
from .warehouse_access import is_local_staff
from .permissions import (
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    has_chain_purchase_action,
)


def _required_text(value, label, maximum=128):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValidationError(f"{label} không hợp lệ.")
    return value.strip()


def _parse_date(value, label, optional=False):
    if optional and value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{label} không hợp lệ; dùng định dạng YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValidationError(f"{label} không hợp lệ; dùng định dạng YYYY-MM-DD.") from error
    if parsed.isoformat() != value:
        raise ValidationError(f"{label} không hợp lệ; dùng định dạng YYYY-MM-DD.")
    return parsed


def _parse_price(value):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Đơn giá không hợp lệ.")
    try:
        price = Decimal(value.strip())
    except (InvalidOperation, ValueError) as error:
        raise ValidationError("Đơn giá không hợp lệ.") from error
    if not price.is_finite() or price <= 0:
        raise ValidationError("Đơn giá phải lớn hơn 0.")
    whole_digits = max(price.adjusted() + 1, 0)
    fraction_digits = max(-price.as_tuple().exponent, 0)
    if whole_digits > 12 or fraction_digits > 6:
        raise ValidationError("Đơn giá vượt độ chính xác NUMERIC(18,6).")
    return price


def _read_price_data(data):
    if not isinstance(data, dict):
        raise ValidationError("Dữ liệu phiên bản giá không hợp lệ.")
    supplier_code = _required_text(data.get("supplier_code"), "Mã nhà cung cấp")
    sku = _required_text(data.get("sku"), "SKU")
    version = _required_text(data.get("version"), "Mã phiên bản")
    valid_from = _parse_date(data.get("valid_from"), "Ngày bắt đầu hiệu lực")
    valid_to = _parse_date(data.get("valid_to"), "Ngày kết thúc hiệu lực", optional=True)
    unit_price = _parse_price(data.get("unit_price"))
    if valid_to is not None and valid_to < valid_from:
        raise ValidationError("Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.")
    supplier = Supplier.objects.select_for_update().filter(code__iexact=supplier_code, is_active=True).first()
    if supplier is None:
        raise ValidationError("Không tìm thấy nhà cung cấp đang hoạt động.")
    product = Product.objects.filter(sku__iexact=sku).first()
    if product is None:
        raise ValidationError("SKU không tồn tại trong danh mục dùng chung.")
    return {
        "supplier": supplier,
        "product": product,
        "version": version,
        "unit_price": unit_price,
        "valid_from": valid_from,
        "valid_to": valid_to,
    }


def _reason(value):
    return _required_text(value, "Lý do", maximum=2000)


def _timestamp(value):
    return value.isoformat().replace("+00:00", "Z") if value else None


def supplier_price_payload(price):
    return {
        "id": price.pk,
        "supplier_code": price.supplier.code,
        "supplier_name": price.supplier.name,
        "sku": price.product.sku,
        "version": price.version,
        "unit_price": f"{price.unit_price:.6f}",
        "valid_from": price.valid_from.isoformat(),
        "valid_to": price.valid_to.isoformat() if price.valid_to else None,
        "status": price.status,
        "created_by": price.created_by.get_username() if price.created_by_id else None,
        "created_at": _timestamp(price.created_at),
        "submitted_by": price.submitted_by.get_username() if price.submitted_by_id else None,
        "submitted_at": _timestamp(price.submitted_at),
        "approved_by": price.approved_by.get_username() if price.approved_by_id else None,
        "approved_at": _timestamp(price.approved_at),
        "rejected_by": price.rejected_by.get_username() if price.rejected_by_id else None,
        "rejected_at": _timestamp(price.rejected_at),
        "rejection_reason": price.rejection_reason,
    }


def _price_state(price):
    return supplier_price_payload(price)


def _write_audit(*, actor, price, action, before, after, reason, requester=None, decision_maker=None):
    AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_kind="supplier_price_version",
        target_id=str(price.pk),
        before_state=before,
        after_state=after,
        reason=reason,
        requester=requester,
        decision_maker=decision_maker,
    )


def _can_create(actor):
    return has_chain_purchase_action(
        actor, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION
    )


def _can_approve(actor):
    return has_chain_purchase_action(
        actor, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION
    )


def _lock_supplier_and_product(price):
    # Lock parent rows so concurrent approvals for the same supplier/SKU serialize
    # even when no approved overlapping price row exists yet.
    supplier = Supplier.objects.select_for_update().get(pk=price.supplier_id)
    product = Product.objects.select_for_update().get(pk=price.product_id)
    return supplier, product


def _overlapping_approved_price(price):
    prices = SupplierPriceVersion.objects.filter(
        supplier_id=price.supplier_id,
        product_id=price.product_id,
        status=SupplierPriceVersion.Status.APPROVED,
    ).exclude(pk=price.pk)
    if price.valid_to is not None:
        prices = prices.filter(valid_from__lte=price.valid_to)
    return prices.filter(Q(valid_to__isnull=True) | Q(valid_to__gte=price.valid_from)).order_by(
        "valid_from", "pk"
    ).first()


def _assert_no_approved_overlap(price):
    conflict = _overlapping_approved_price(price)
    if conflict:
        ending = conflict.valid_to.isoformat() if conflict.valid_to else "không giới hạn"
        raise ValidationError(
            f"Khoảng hiệu lực chồng lấn với phiên bản {conflict.version} "
            f"({conflict.valid_from.isoformat()} đến {ending}) của cùng nhà cung cấp và SKU."
        )


@transaction.atomic
def create_supplier_price_draft(*, actor, data, reason):
    if not _can_create(actor):
        raise PermissionError("Không có quyền lập bảng giá cấp chuỗi.")
    values = _read_price_data(data)
    reason = _reason(reason)
    try:
        price = SupplierPriceVersion.objects.create(
            **values,
            created_by=actor,
            status=SupplierPriceVersion.Status.DRAFT,
        )
    except IntegrityError as error:
        raise ValidationError("Mã phiên bản đã tồn tại cho nhà cung cấp và SKU này.") from error
    _write_audit(
        actor=actor, price=price, action="inventory.supplier_price.created",
        before={}, after=_price_state(price), reason=reason, requester=actor,
    )
    return supplier_price_payload(price)


@transaction.atomic
def update_supplier_price_draft(*, actor, price_id, data, reason):
    if not _can_create(actor):
        raise PermissionError("Không có quyền lập bảng giá cấp chuỗi.")
    reason = _reason(reason)
    try:
        price = SupplierPriceVersion.objects.select_for_update(of=("self",)).select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by"
        ).get(pk=price_id)
    except SupplierPriceVersion.DoesNotExist as error:
        raise ValidationError("Không tìm thấy phiên bản giá.") from error
    if is_local_staff(actor) and price.created_by_id != actor.pk:
        raise PermissionError("Nhân viên chỉ được sửa và gửi duyệt bản nháp của mình.")
    if price.status != SupplierPriceVersion.Status.DRAFT:
        raise ValidationError("Chỉ được chỉnh sửa phiên bản giá ở trạng thái bản nháp.")
    values = _read_price_data(data)
    before = _price_state(price)
    for field, value in values.items():
        setattr(price, field, value)
    try:
        price.save()
    except IntegrityError as error:
        raise ValidationError("Mã phiên bản đã tồn tại cho nhà cung cấp và SKU này.") from error
    price.refresh_from_db()
    _write_audit(
        actor=actor, price=price, action="inventory.supplier_price.updated",
        before=before, after=_price_state(price), reason=reason, requester=actor,
    )
    return supplier_price_payload(price)


@transaction.atomic
def submit_supplier_price(*, actor, price_id, reason):
    if not _can_create(actor):
        raise PermissionError("Không có quyền gửi duyệt bảng giá cấp chuỗi.")
    reason = _reason(reason)
    try:
        price = SupplierPriceVersion.objects.select_for_update(of=("self",)).select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by"
        ).get(pk=price_id)
    except SupplierPriceVersion.DoesNotExist as error:
        raise ValidationError("Không tìm thấy phiên bản giá.") from error
    if is_local_staff(actor) and price.created_by_id != actor.pk:
        raise PermissionError("Nhân viên chỉ được sửa và gửi duyệt bản nháp của mình.")
    if price.status != SupplierPriceVersion.Status.DRAFT:
        raise ValidationError("Chỉ có thể gửi duyệt phiên bản giá ở trạng thái bản nháp.")
    supplier, _ = _lock_supplier_and_product(price)
    if not supplier.is_active:
        raise ValidationError("Nhà cung cấp đã ngừng hoạt động.")
    _assert_no_approved_overlap(price)
    before = _price_state(price)
    submitted_at = timezone.now()
    SupplierPriceVersion.objects.filter(pk=price.pk).update(
        status=SupplierPriceVersion.Status.SUBMITTED,
        submitted_by=actor,
        submitted_at=submitted_at,
    )
    price.refresh_from_db()
    _write_audit(
        actor=actor, price=price, action="inventory.supplier_price.submitted",
        before=before, after=_price_state(price), reason=reason,
        requester=actor,
    )
    return supplier_price_payload(price)


@transaction.atomic
def approve_supplier_price(*, actor, price_id, reason):
    if not _can_approve(actor):
        raise PermissionError("Không có quyền duyệt bảng giá cấp chuỗi.")
    reason = _reason(reason)
    try:
        price = SupplierPriceVersion.objects.select_for_update(of=("self",)).select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by"
        ).get(pk=price_id)
    except SupplierPriceVersion.DoesNotExist as error:
        raise ValidationError("Không tìm thấy phiên bản giá.") from error
    if price.status != SupplierPriceVersion.Status.SUBMITTED:
        raise ValidationError("Phiên bản giá không ở trạng thái chờ duyệt.")
    if price.created_by_id == actor.pk:
        raise PermissionError("Người lập bảng giá không được tự duyệt phiên bản của mình.")
    supplier, _ = _lock_supplier_and_product(price)
    if not supplier.is_active:
        raise ValidationError("Nhà cung cấp đã ngừng hoạt động.")
    _assert_no_approved_overlap(price)
    before = _price_state(price)
    approved_at = timezone.now()
    SupplierPriceVersion.objects.filter(pk=price.pk).update(
        status=SupplierPriceVersion.Status.APPROVED,
        approved_by=actor,
        approved_at=approved_at,
    )
    price.refresh_from_db()
    _write_audit(
        actor=actor, price=price, action="inventory.supplier_price.approved",
        before=before, after=_price_state(price), reason=reason,
        requester=price.submitted_by or price.created_by,
        decision_maker=actor,
    )
    return supplier_price_payload(price)


@transaction.atomic
def withdraw_supplier_price_submission(*, actor, price_id):
    if not _can_create(actor):
        raise PermissionError("Không có quyền rút yêu cầu duyệt bảng giá.")
    try:
        price = SupplierPriceVersion.objects.select_for_update(of=("self",)).select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by", "rejected_by"
        ).get(pk=price_id)
    except SupplierPriceVersion.DoesNotExist as error:
        raise ValidationError("Không tìm thấy phiên bản giá.") from error
    if price.created_by_id != actor.pk:
        raise PermissionError("Chỉ người lập mới được rút yêu cầu duyệt của phiên bản này.")
    if price.status != SupplierPriceVersion.Status.SUBMITTED:
        raise ValidationError("Chỉ có thể rút phiên bản đang chờ duyệt.")

    before = _price_state(price)
    SupplierPriceVersion.objects.filter(pk=price.pk).update(
        status=SupplierPriceVersion.Status.DRAFT,
        submitted_by=None,
        submitted_at=None,
    )
    price.refresh_from_db()
    _write_audit(
        actor=actor,
        price=price,
        action="inventory.supplier_price.withdrawn",
        before=before,
        after=_price_state(price),
        reason="Người lập chủ động rút yêu cầu duyệt.",
        requester=actor,
    )
    return supplier_price_payload(price)


@transaction.atomic
def reject_supplier_price(*, actor, price_id, reason):
    if not _can_approve(actor):
        raise PermissionError("Không có quyền từ chối bảng giá cấp chuỗi.")
    reason = _reason(reason)
    try:
        price = SupplierPriceVersion.objects.select_for_update(of=("self",)).select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by", "rejected_by"
        ).get(pk=price_id)
    except SupplierPriceVersion.DoesNotExist as error:
        raise ValidationError("Không tìm thấy phiên bản giá.") from error
    if price.status != SupplierPriceVersion.Status.SUBMITTED:
        raise ValidationError("Chỉ có thể từ chối phiên bản đang chờ duyệt.")
    if price.created_by_id == actor.pk:
        raise PermissionError("Người lập bảng giá không được tự từ chối phiên bản của mình.")

    before = _price_state(price)
    rejected_at = timezone.now()
    SupplierPriceVersion.objects.filter(pk=price.pk).update(
        status=SupplierPriceVersion.Status.REJECTED,
        rejected_by=actor,
        rejected_at=rejected_at,
        rejection_reason=reason,
    )
    price.refresh_from_db()
    _write_audit(
        actor=actor,
        price=price,
        action="inventory.supplier_price.rejected",
        before=before,
        after=_price_state(price),
        reason=reason,
        requester=price.submitted_by or price.created_by,
        decision_maker=actor,
    )
    return supplier_price_payload(price)


@transaction.atomic
def create_supplier_price_draft_from_rejected(*, actor, price_id, data, reason):
    if not _can_create(actor):
        raise PermissionError("Không có quyền lập bảng giá cấp chuỗi.")
    reason = _reason(reason)
    try:
        source = SupplierPriceVersion.objects.select_for_update(of=("self",)).select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by", "rejected_by"
        ).get(pk=price_id)
    except SupplierPriceVersion.DoesNotExist as error:
        raise ValidationError("Không tìm thấy phiên bản giá.") from error
    if source.status != SupplierPriceVersion.Status.REJECTED:
        raise ValidationError("Chỉ có thể tạo bản nháp từ phiên bản đã bị từ chối.")
    if source.created_by_id != actor.pk:
        raise PermissionError("Chỉ người lập mới được tạo bản nháp từ phiên bản bị từ chối này.")

    values = _read_price_data(data)
    try:
        price = SupplierPriceVersion.objects.create(
            **values,
            created_by=actor,
            status=SupplierPriceVersion.Status.DRAFT,
        )
    except IntegrityError as error:
        raise ValidationError("Mã phiên bản đã tồn tại cho nhà cung cấp và SKU này.") from error
    after = {**_price_state(price), "source_rejected_version_id": source.pk}
    _write_audit(
        actor=actor,
        price=price,
        action="inventory.supplier_price.copied_from_rejected",
        before={},
        after=after,
        reason=reason,
        requester=actor,
    )
    return supplier_price_payload(price)
