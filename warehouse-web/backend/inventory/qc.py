"""Point-scoped QC workflow over immutable receipts and the stock ledger."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from access_audit.models import AuditEntry, StaffProfile
from .warehouse_access import has_action_at_location
from sales.quantities import validate_sku_quantity

from .ledger import apply_stock_change
from .models import (
    QCCheckResult, QCDecision, QCDiscrepancy, QCEvidence, QCEvidenceSettings,
    QCExpiryException, QCLotVerification, QCPart, QCPartRevision, QCPolicyVersion,
    PurchaseOrder, PurchaseReceipt, PurchaseReceiptLine, StockLocation, StockPosition,
)
from .receiving import can_receive_at


CRITERIA = ("SKU", "QUANTITY", "PACKAGING", "SEAL", "EXTERIOR", "LABEL", "LOT_CODE", "EXPIRY", "DOCUMENT")
NA_CANDIDATES = {"PACKAGING", "SEAL", "EXTERIOR", "LABEL", "LOT_CODE", "EXPIRY"}
CONFIGURE = "inventory.qc.configure"
from .warehouse_access import CHECKLIST

CHECK = "inventory.qc.check"
RELEASE = "inventory.qc.release"
VERIFY = "inventory.qc.verify"
RECORD_DISCREPANCY = "inventory.discrepancy.record"
RESOLVE_DISCREPANCY = "inventory.discrepancy.resolve"
APPROVE_EXCEPTION = "inventory.qc.exception.approve"
ZERO = Decimal("0")
QC_TIMEZONE = "Asia/Ho_Chi_Minh"


def _central():
    location = StockLocation.objects.filter(is_central=True).first()
    if location is None:
        raise ValidationError("Chưa cấu hình kho trung tâm.")
    return location


def has_qc_action(user, action, location=None):
    location = location or _central()
    profile = StaffProfile.MANAGEMENT if action in {CONFIGURE, RESOLVE_DISCREPANCY, APPROVE_EXCEPTION} else StaffProfile.QUALITY_CONTROL
    if action in (RECORD_DISCREPANCY, CHECKLIST):
        profile = StaffProfile.POINT_OPERATIONS
    return has_action_at_location(user, profile, action, location)


def _require(user, action, location=None):
    if not has_qc_action(user, action, location):
        raise PermissionError("Không có quyền thao tác QC tại kho trung tâm.")


def _text(value, label, limit=255):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValidationError(f"{label} không hợp lệ.")
    return value.strip()


def _quantity(value, product=None):
    if not isinstance(value, str):
        raise ValidationError("Số lượng phải là chuỗi thập phân.")
    try:
        quantity = Decimal(value)
    except InvalidOperation as error:
        raise ValidationError("Số lượng không hợp lệ.") from error
    if not quantity.is_finite() or quantity <= ZERO or quantity.as_tuple().exponent < -6:
        raise ValidationError("Số lượng không hợp lệ.")
    if product is not None:
        validate_sku_quantity(product, quantity)
    return quantity


def _audit(*, actor, action, target, location, before, after, reason, requester=None, decision_maker=None):
    AuditEntry.objects.create(
        actor=actor, action=action, target_kind=type(target).__name__, target_id=str(target.pk),
        location=location, before_state=before, after_state=after, reason=reason,
        requester=requester, decision_maker=decision_maker,
    )


def _receipt_line(lot):
    line = PurchaseReceiptLine.objects.select_related("receipt__order__destination", "order_line__product").filter(lot=lot).first()
    if line is None or not line.receipt.order.destination.is_central:
        raise ValidationError("Lô không thuộc phiếu nhận tại kho trung tâm.")
    return line


def _group_code(product):
    # Sales owns the canonical group. No inventory-side catalogue or guessed mapping.
    group = getattr(product, "group", None)
    if group is not None and getattr(group, "code", None):
        return group.code
    return getattr(product, "group_code", "") or ""


def qc_today():
    """QC uses the confirmed Vietnam business day independently of Sales settings."""
    return timezone.now().astimezone(ZoneInfo(QC_TIMEZONE)).date()


def effective_policy(product, on_date=None):
    on_date = on_date or qc_today()
    if on_date is None:
        return None
    valid = QCPolicyVersion.objects.filter(effective_from__lte=on_date).filter(
        Q(effective_until__isnull=True) | Q(effective_until__gte=on_date)
    )
    policy = valid.filter(product=product).order_by("-effective_from", "-version").first()
    if policy:
        return policy
    group_code = _group_code(product)
    return valid.filter(product__isnull=True, group_code=group_code).order_by("-effective_from", "-version").first() if group_code else None


@transaction.atomic
def create_policy(*, actor, sku=None, group_code=None, effective_from, effective_until=None,
                  expiry_mode, min_remaining_days=None, na_allowed, required_document_types,
                  replaces_policy_id=None, reason=None):
    from sales.models import Product

    location = _central()
    _require(actor, CONFIGURE, location)
    if bool(sku) == bool(group_code):
        raise ValidationError("Chọn đúng một phạm vi SKU hoặc nhóm hàng.")
    product = Product.objects.filter(sku__iexact=sku.strip()).first() if isinstance(sku, str) and sku.strip() else None
    if sku and product is None:
        raise ValidationError("SKU không có trong danh mục Bán hàng.")
    if group_code:
        group_code = _text(group_code, "Mã nhóm Bán hàng", 128)
        # No canonical Sales group model yet: do not accept an unverified group.
        if hasattr(Product, "group_code"):
            group_exists = Product.objects.filter(group_code__iexact=group_code).exists()
        elif hasattr(Product, "group"):
            group_exists = Product.objects.filter(group__code__iexact=group_code).exists()
        else:
            group_exists = False
        if not group_exists:
            raise ValidationError("Nhóm hàng chuẩn của Bán hàng chưa sẵn sàng.")
    start = parse_date(effective_from) if isinstance(effective_from, str) else None
    end = parse_date(effective_until) if isinstance(effective_until, str) and effective_until else None
    if start is None or (effective_until and end is None) or (end and end < start):
        raise ValidationError("Khoảng hiệu lực không hợp lệ.")
    if expiry_mode not in QCPolicyVersion.ExpiryMode.values:
        raise ValidationError("Chưa khai báo trạng thái hạn dùng.")
    if product is None and expiry_mode == QCPolicyVersion.ExpiryMode.NOT_APPLICABLE:
        raise ValidationError("Không áp dụng hạn dùng phải khai báo riêng theo SKU.")
    if expiry_mode == QCPolicyVersion.ExpiryMode.REQUIRED:
        if type(min_remaining_days) is not int or min_remaining_days < 0:
            raise ValidationError("Phải cấu hình số ngày hạn dùng tối thiểu.")
    elif min_remaining_days is not None:
        raise ValidationError("SKU không áp dụng hạn dùng không cần ngưỡng ngày.")
    if (not isinstance(na_allowed, list) or len(set(na_allowed)) != len(na_allowed)
            or not set(na_allowed) <= NA_CANDIDATES):
        raise ValidationError("Danh sách tiêu chí Không áp dụng không hợp lệ.")
    if expiry_mode == QCPolicyVersion.ExpiryMode.NOT_APPLICABLE and "EXPIRY" not in na_allowed:
        raise ValidationError("Chính sách không áp dụng hạn dùng phải cho phép mục hạn dùng Không áp dụng.")
    if not isinstance(required_document_types, list) or not required_document_types or any(
        not isinstance(item, str) or not re.fullmatch(r"[A-Z0-9_]{1,23}", item) for item in required_document_types
    ) or len(set(required_document_types)) != len(required_document_types):
        raise ValidationError("Phải cấu hình loại chứng từ bắt buộc.")
    if "DELIVERY_NOTE" not in required_document_types:
        raise ValidationError("Chính sách phải có chứng từ giao hàng DELIVERY_NOTE.")
    scope = Q(product=product) if product else Q(product__isnull=True, group_code__iexact=group_code)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    existing = QCPolicyVersion.objects.select_for_update().filter(scope)
    predecessor = None
    previous = None
    if replaces_policy_id is not None:
        reason = _text(reason, "Lý do thay thế chính sách", 4000)
        predecessor = existing.filter(pk=replaces_policy_id).first()
        if (predecessor is None or predecessor.effective_until is not None
                or start <= qc_today() or start <= predecessor.effective_from
                or existing.order_by("-version").first().pk != predecessor.pk):
            raise ValidationError("Chỉ thay phiên bản cuối chưa có ngày kết thúc, từ một ngày tương lai sau ngày bắt đầu cũ.")
        previous = policy_payload(predecessor)
        predecessor.effective_until = start - timedelta(days=1)
        predecessor.save(update_fields=["effective_until"])
    if existing.filter(Q(effective_until__isnull=True) | Q(effective_until__gte=start)).filter(
        effective_from__lte=end or date.max
    ).exists():
        raise ValidationError("Chính sách cùng phạm vi có thời gian hiệu lực chồng lấn.")
    version = (existing.order_by("-version").values_list("version", flat=True).first() or 0) + 1
    policy = QCPolicyVersion.objects.create(
        product=product, group_code=group_code or "", version=version,
        effective_from=start, effective_until=end, expiry_mode=expiry_mode,
        min_remaining_days=min_remaining_days, na_allowed=na_allowed,
        required_document_types=required_document_types, created_by=actor,
    )
    _audit(actor=actor, action="inventory.qc.policy.created", target=policy, location=location,
           before={}, after=policy_payload(policy), reason=reason or "Cấu hình chính sách QC.")
    if predecessor is not None:
        _audit(actor=actor, action="inventory.qc.policy.superseded", target=predecessor,
               location=location, before=previous,
               after=policy_payload(predecessor) | {"replacement_policy_id": policy.pk}, reason=reason)
    return policy


def policy_payload(policy):
    return {
        "id": policy.pk, "sku": policy.product.sku if policy.product_id else None,
        "group_code": policy.group_code or None, "version": policy.version,
        "effective_from": policy.effective_from.isoformat(),
        "effective_until": policy.effective_until.isoformat() if policy.effective_until else None,
        "expiry_mode": policy.expiry_mode, "min_remaining_days": policy.min_remaining_days,
        "na_allowed": policy.na_allowed, "required_document_types": policy.required_document_types,
    }


@transaction.atomic
def configure_evidence(*, actor, max_file_bytes, retention_days, business_timezone, document_retention_days=None):
    location = _central()
    _require(actor, CONFIGURE, location)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    if type(max_file_bytes) is not int or max_file_bytes <= 0 or type(retention_days) is not int or retention_days <= 0:
        raise ValidationError("Phải cấu hình giới hạn tệp và thời gian lưu dương.")
    if business_timezone != QC_TIMEZONE:
        raise ValidationError("Ngày nghiệp vụ QC phải dùng Asia/Ho_Chi_Minh (UTC+7).")
    document_retention_days = {} if document_retention_days is None else document_retention_days
    if not isinstance(document_retention_days, dict) or any(
        not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9_]{1,23}", code)
        or type(days) is not int or days <= 0
        for code, days in document_retention_days.items()
    ):
        raise ValidationError("Thời hạn riêng cần mã chứng từ và số ngày lưu dương hợp lệ.")
    before = QCEvidenceSettings.objects.order_by("-id").first()
    config = QCEvidenceSettings.objects.create(max_file_bytes=max_file_bytes, retention_days=retention_days,
                                                business_timezone=business_timezone.strip(), changed_by=actor,
                                                document_retention_days=document_retention_days)
    _audit(actor=actor, action="inventory.qc.evidence_config.created", target=config, location=location,
           before={"max_file_bytes": before.max_file_bytes, "retention_days": before.retention_days,
                   "business_timezone": before.business_timezone,
                   "document_retention_days": before.document_retention_days} if before else {},
           after={"max_file_bytes": max_file_bytes, "retention_days": retention_days,
                  "business_timezone": business_timezone.strip(),
                  "document_retention_days": document_retention_days}, reason="Cấu hình vận hành QC.")
    return config


@transaction.atomic
def set_evidence_retention(*, actor, evidence_id, hold, reason, retain_until=None):
    location = _central()
    _require(actor, CONFIGURE, location)
    if type(hold) is not bool:
        raise ValidationError("Cần xác định giữ lưu trữ hoặc bỏ cờ giữ.")
    reason = _text(reason, "Lý do lưu trữ", 4000)
    deadline = parse_datetime(retain_until) if isinstance(retain_until, str) and retain_until else None
    if retain_until and (deadline is None or timezone.is_naive(deadline)):
        raise ValidationError("Mốc lưu đến phải có múi giờ.")
    item = QCEvidence.objects.select_for_update().filter(pk=evidence_id, order__destination=location).first()
    if item is None:
        raise ValidationError("Bằng chứng không tồn tại tại điểm được cấp quyền.")
    before = {"hold": item.retention_hold, "reason": item.retention_reason,
              "retain_until": item.retain_until.isoformat() if item.retain_until else None}
    item.retention_hold, item.retention_reason, item.retain_until = hold, reason, deadline
    item.save(update_fields=["retention_hold", "retention_reason", "retain_until"])
    _audit(actor=actor, action="inventory.qc.evidence.retention_changed", target=item, location=location,
           before=before, after={"hold": hold, "reason": reason,
                                 "retain_until": deadline.isoformat() if deadline else None}, reason=reason)
    return item


def effective_received(line):
    return line.received_quantity - (QCPartRevision.objects.filter(
        line=line, kind="SHORTAGE", approved=True).aggregate(total=Sum("quantity"))["total"] or ZERO)


@transaction.atomic
def create_part(*, actor, lot_id, quantity):
    location = _central()
    _require(actor, CHECK, location)
    line = PurchaseReceiptLine.objects.select_for_update(of=("self",)).select_related("lot__product").filter(lot_id=lot_id).first()
    if line is None or line.receipt.order.destination_id != location.pk:
        raise ValidationError("Lô nhận không tồn tại tại kho trung tâm.")
    amount = _quantity(quantity, line.lot.product)
    allocated = QCPart.objects.filter(lot_id=lot_id).exclude(revisions__approved=True).aggregate(total=Sum("quantity"))["total"] or ZERO
    if allocated + amount > effective_received(line):
        raise ValidationError("Tổng các phần QC vượt lượng thực nhận của lô.")
    part = QCPart.objects.create(lot=line.lot, quantity=amount, created_by=actor)
    _audit(actor=actor, action="inventory.qc.part.created", target=part, location=location,
           before={}, after={"lot_id": lot_id, "quantity": str(amount)}, reason="Tách phần hàng để kiểm tra QC.")
    return part


@transaction.atomic
def save_check(*, actor, part_id, criterion, result, note):
    location = _central()
    if not has_qc_action(actor, CHECKLIST, location):
        _require(actor, CHECK, location)
    part = QCPart.objects.select_for_update().select_related("lot__product").filter(pk=part_id).first()
    if part is None or part.status != QCPart.Status.PENDING or part.revisions.exclude(approved=False).exists():
        raise ValidationError("Phần hàng không còn chờ QC.")
    _receipt_line(part.lot)
    if criterion not in CRITERIA or result not in QCCheckResult.Result.values:
        raise ValidationError("Tiêu chí hoặc kết quả không hợp lệ.")
    note = note.strip() if isinstance(note, str) else ""
    if not note or len(note) > 4000:
        raise ValidationError("Mỗi tiêu chí QC cần ghi chú hoặc lý do.")
    if result == QCCheckResult.Result.NA:
        policy = effective_policy(part.lot.product)
        if policy is None or criterion not in policy.na_allowed or criterion in {"SKU", "QUANTITY"}:
            raise ValidationError("Tiêu chí này không được cấu hình Không áp dụng.")
    if result == QCCheckResult.Result.FAIL and not QCEvidence.objects.filter(part=part, purpose="DEFECT").exists():
        raise ValidationError("Mục không đạt cần có bằng chứng lỗi chất lượng trước khi ghi.")
    check = QCCheckResult.objects.filter(part=part, criterion=criterion).first()
    before = {"result": check.result, "note": check.note} if check else {}
    if check is None:
        check = QCCheckResult.objects.create(part=part, criterion=criterion, result=result,
                                             note=note, checked_by=actor)
    else:
        check.result, check.note, check.checked_by = result, note, actor
        check.save(update_fields=["result", "note", "checked_by", "checked_at"])
    _audit(actor=actor, action="inventory.qc.check.saved", target=check, location=location,
           before=before, after={"part_id": part_id, "criterion": criterion, "result": result, "note": note},
           reason="Ghi kết quả checklist QC.")
    return check


def _evidence_rule():
    rule = QCEvidenceSettings.objects.order_by("-id").first()
    if rule is None or not rule.max_file_bytes or not rule.retention_days or not rule.business_timezone:
        raise ValidationError("Chưa cấu hình giới hạn, thời hạn lưu và múi giờ QC.")
    return rule


@transaction.atomic
def upload_evidence(*, actor, receipt_id=None, file, purpose, lot_id=None, part_id=None, discrepancy_id=None):
    location = _central()
    if not (can_receive_at(actor, location) or any(has_qc_action(actor, action, location) for action in
            (CHECK, CHECKLIST, VERIFY, RECORD_DISCREPANCY, RESOLVE_DISCREPANCY))):
        raise PermissionError("Không có quyền tải bằng chứng tại kho trung tâm.")
    rule = _evidence_rule()
    discrepancy = QCDiscrepancy.objects.select_related("order", "receipt").filter(
        pk=discrepancy_id, order__destination=location
    ).first() if discrepancy_id else None
    if discrepancy_id and discrepancy is None:
        raise ValidationError("Sai lệch không hợp lệ.")
    receipt = PurchaseReceipt.objects.filter(pk=receipt_id, order__destination=location).first() if receipt_id else None
    if receipt_id and receipt is None:
        raise ValidationError("Phiếu nhận không hợp lệ.")
    if discrepancy and receipt and discrepancy.receipt_id != receipt.pk:
        raise ValidationError("Bằng chứng không khớp phiếu nhận và sai lệch.")
    receipt = receipt or (discrepancy.receipt if discrepancy else None)
    order = receipt.order if receipt else (discrepancy.order if discrepancy else None)
    if order is None:
        raise ValidationError("Bằng chứng cần phiếu nhận hoặc hồ sơ sai lệch hợp lệ.")
    if not isinstance(purpose, str) or purpose not in {"DEFECT", "LOT_VERIFICATION", "EXCEPTION", "DISCREPANCY", "RECOUNT"} and not purpose.startswith("DOCUMENT:"):
        raise ValidationError("Mục đích bằng chứng không hợp lệ.")
    lot = _receipt_line_for_receipt(receipt, lot_id) if lot_id and receipt else None
    part = QCPart.objects.filter(pk=part_id, lot=lot).first() if part_id else None
    if (lot_id and lot is None) or (part_id and part is None):
        raise ValidationError("Bằng chứng không khớp phần hàng hoặc sai lệch.")
    if part and part.revisions.exclude(approved=False).exists():
        raise ValidationError("Phần đã thay thế hoặc đang chờ duyệt.")
    if purpose == "RECOUNT":
        _require(actor, RECORD_DISCREPANCY, location)
        if not part or part.status != "PENDING" or discrepancy or not receipt_id:
            raise ValidationError("Biên bản cần đúng phiếu, lô và phần đang kiểm tra.")
    if purpose in {"DEFECT", "EXCEPTION"} and part is None:
        raise ValidationError("Bằng chứng này cần gắn với phần hàng QC.")
    if purpose == "LOT_VERIFICATION" and lot is None:
        raise ValidationError("Bằng chứng xác minh cần gắn với lô.")
    if purpose == "DISCREPANCY" and discrepancy is None:
        raise ValidationError("Bằng chứng sai lệch cần gắn với hồ sơ sai lệch.")
    if purpose.startswith("DOCUMENT:") and (len(purpose) > 32 or not purpose[9:].strip()):
        raise ValidationError("Loại chứng từ không hợp lệ.")
    if file is None or not getattr(file, "name", None) or not getattr(file, "size", None) or file.size > rule.max_file_bytes:
        raise ValidationError("Tệp trống hoặc vượt giới hạn đã cấu hình.")
    original_name = Path(file.name).name
    if len(original_name) > 255:
        raise ValidationError("Tên tệp quá dài.")
    suffix = Path(original_name).suffix.lower()
    header = file.read(8)
    file.seek(0)
    formats = {".jpg": ("image/jpeg", b"\xff\xd8\xff"), ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
               ".png": ("image/png", b"\x89PNG\r\n\x1a\n"), ".pdf": ("application/pdf", b"%PDF-")}
    if suffix not in formats or not header.startswith(formats[suffix][1]):
        raise ValidationError("Chỉ chấp nhận tệp JPG, PNG hoặc PDF đúng định dạng.")
    evidence = QCEvidence(
        order=order, receipt=receipt, lot=lot, part=part, discrepancy=discrepancy, purpose=purpose,
        original_name=original_name, content_type=formats[suffix][0], size_bytes=file.size,
        uploaded_by=actor,
    )
    evidence.file.save(f"{uuid4().hex}{suffix}", file, save=False)
    evidence.save()
    _audit(actor=actor, action="inventory.qc.evidence.uploaded", target=evidence, location=location,
           before={}, after={"order_id": order.pk, "receipt_id": receipt.pk if receipt else None,
                             "lot_id": lot_id, "part_id": part_id,
                             "purpose": purpose, "name": original_name, "size_bytes": file.size},
           reason="Lưu bằng chứng QC có kiểm soát quyền.")
    return evidence


def _receipt_line_for_receipt(receipt, lot_id):
    line = PurchaseReceiptLine.objects.select_related("lot").filter(receipt=receipt, lot_id=lot_id).first()
    if line is None:
        raise ValidationError("Lô không thuộc phiếu nhận.")
    return line.lot


@transaction.atomic
def record_discrepancy(*, actor, kind, observed_sku, quantity,
                       holding_location, description, quantity_unit=None,
                       po_code=None, receipt_id=None, lot_id=None, part_id=None):
    location = _central()
    _require(actor, RECORD_DISCREPANCY, location)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    if po_code is not None and not isinstance(po_code, str):
        raise ValidationError("Mã PO không hợp lệ.")
    receipt = PurchaseReceipt.objects.select_related("order").filter(
        pk=receipt_id, order__destination=location
    ).first() if receipt_id else None
    if receipt_id and receipt is None:
        raise ValidationError("Phiếu nhận không hợp lệ.")
    order = receipt.order if receipt else PurchaseOrder.objects.filter(
        code__iexact=po_code.strip() if isinstance(po_code, str) else "",
        destination=location, status=PurchaseOrder.Status.APPROVED,
    ).first()
    if order is None or order.status != PurchaseOrder.Status.APPROVED or kind not in QCDiscrepancy.Kind.values:
        raise ValidationError("PO đã duyệt hoặc loại sai lệch không hợp lệ.")
    if po_code and order.code.casefold() != po_code.strip().casefold():
        raise ValidationError("PO và phiếu nhận không khớp.")
    if lot_id and receipt is None:
        raise ValidationError("Lô phải gắn với phiếu nhận.")
    lot = _receipt_line_for_receipt(receipt, lot_id) if lot_id else None
    part = None
    if part_id is not None:
        part = QCPart.objects.select_for_update().filter(pk=part_id, lot=lot, status=QCPart.Status.PENDING).first()
        if kind != QCDiscrepancy.Kind.QUALITY or lot is None or part is None or part.revisions.exclude(approved=False).exists():
            raise ValidationError("Chỉ lỗi chất lượng được khoanh vùng vào phần QC đang chờ thuộc đúng lô.")
    if kind == QCDiscrepancy.Kind.QUALITY and lot is None:
        raise ValidationError("Lỗi chất lượng phải xác định lô nhận, có thể khoanh vùng phần hàng.")
    if kind in {QCDiscrepancy.Kind.EXCESS, QCDiscrepancy.Kind.WRONG_SKU} and lot is not None:
        raise ValidationError("Hàng ngoài PO phải ở hồ sơ giữ riêng, không gắn lô tồn chính thức.")
    if kind != QCDiscrepancy.Kind.DOCUMENT and not observed_sku:
        raise ValidationError("Sai lệch hàng hóa phải ghi SKU quan sát được.")
    amount = _quantity(quantity) if quantity is not None else None
    if kind != QCDiscrepancy.Kind.DOCUMENT and amount is None:
        raise ValidationError("Sai lệch hàng hóa cần số lượng.")
    if amount is not None:
        quantity_unit = _text(quantity_unit, "Đơn vị kiểm đếm", 64)
        if part is not None:
            validate_sku_quantity(lot.product, amount)
            if (amount > part.quantity or quantity_unit != lot.product.base_unit.code
                    or not isinstance(observed_sku, str) or observed_sku.strip().casefold() != lot.product.sku.casefold()):
                raise ValidationError("Lượng lỗi phải nằm trong phần QC và dùng đơn vị cơ sở của SKU.")
    else:
        quantity_unit = ""
    discrepancy = QCDiscrepancy.objects.create(
        order=order, receipt=receipt, lot=lot, part=part, kind=kind,
        observed_sku=_text(observed_sku, "SKU quan sát", 128) if observed_sku else "",
        quantity=amount, quantity_unit=quantity_unit,
        holding_location=_text(holding_location, "Vị trí giữ hàng"),
        description=_text(description, "Mô tả sai lệch", 4000), recorded_by=actor,
    )
    _audit(actor=actor, action="inventory.qc.discrepancy.recorded", target=discrepancy,
           location=location, before={}, after={"po_code": order.code, "receipt_id": receipt_id,
           "lot_id": lot_id, "part_id": part_id,
           "kind": kind, "quantity": str(amount) if amount else None,
           "quantity_unit": quantity_unit,
           "holding_location": discrepancy.holding_location}, reason=description)
    return discrepancy


@transaction.atomic
def resolve_discrepancy(*, actor, discrepancy_id, resolution):
    location = _central()
    _require(actor, RESOLVE_DISCREPANCY, location)
    item = QCDiscrepancy.objects.select_for_update().filter(pk=discrepancy_id, order__destination=location).first()
    if item is None or item.resolved_at is not None:
        raise ValidationError("Sai lệch không tồn tại hoặc đã được xử lý.")
    if QCPartRevision.objects.filter(discrepancy=item).exists():
        raise ValidationError("Phải duyệt hoặc từ chối ở hồ sơ kiểm đếm.")
    if item.recorded_by_id == actor.pk:
        raise PermissionError("Người ghi nhận không được tự xác nhận sai lệch.")
    if item.kind == QCDiscrepancy.Kind.QUALITY and not QCEvidence.objects.filter(
        Q(discrepancy=item) | Q(part_id=item.part_id, purpose="DEFECT", part__isnull=False)
    ).exists():
        raise ValidationError("Xác nhận lỗi chất lượng cần bằng chứng của hồ sơ hoặc phần hàng.")
    resolution = _text(resolution, "Kết quả xử lý", 4000)
    item.resolved_by, item.resolved_at, item.resolution = actor, timezone.now(), resolution
    item.save(update_fields=["resolved_by", "resolved_at", "resolution"])
    _audit(actor=actor, action="inventory.qc.discrepancy.resolved", target=item, location=location,
           before={"status": "OPEN"}, after={"status": "RESOLVED", "resolution": resolution},
           reason=resolution, requester=item.recorded_by, decision_maker=actor)
    return item


@transaction.atomic
def request_lot_verification(*, actor, lot_id, proposed_lot_code, proposed_expires_on, evidence_id, reason):
    location = _central()
    _require(actor, VERIFY, location)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    line = PurchaseReceiptLine.objects.select_related("lot").filter(lot_id=lot_id, receipt__order__destination=location).first()
    if line is None or QCPart.objects.filter(lot_id=lot_id, status=QCPart.Status.RELEASED).exists():
        raise ValidationError("Lô không hợp lệ hoặc đã có phần được giải phóng.")
    if QCLotVerification.objects.filter(lot_id=lot_id, accepted__isnull=True).exists():
        raise ValidationError("Lô đã có yêu cầu xác minh đang chờ.")
    evidence = QCEvidence.objects.filter(pk=evidence_id, lot_id=lot_id, purpose="LOT_VERIFICATION").first()
    if evidence is None:
        raise ValidationError("Cần bằng chứng xác minh mã lô/hạn dùng.")
    code = proposed_lot_code.strip() if isinstance(proposed_lot_code, str) else ""
    expiry = parse_date(proposed_expires_on) if isinstance(proposed_expires_on, str) and proposed_expires_on else None
    if len(code) > 128 or not (code or expiry) or (proposed_expires_on and expiry is None):
        raise ValidationError("Mã lô/hạn dùng đề xuất không hợp lệ.")
    verification = QCLotVerification.objects.create(
        lot=line.lot, proposed_lot_code=code, proposed_expires_on=expiry,
        evidence=evidence, reason=_text(reason, "Lý do xác minh", 4000), requested_by=actor,
    )
    _audit(actor=actor, action="inventory.qc.lot_verification.requested", target=verification,
           location=location, before={}, after={"lot_id": lot_id, "code": code,
           "expires_on": expiry.isoformat() if expiry else None}, reason=reason)
    return verification


@transaction.atomic
def decide_lot_verification(*, actor, verification_id, accepted, reason):
    location = _central()
    _require(actor, VERIFY, location)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    item = QCLotVerification.objects.select_for_update().select_related("lot").filter(pk=verification_id).first()
    if item is None or item.accepted is not None or QCPart.objects.filter(lot=item.lot, status=QCPart.Status.RELEASED).exists():
        raise ValidationError("Yêu cầu xác minh không còn hiệu lực.")
    _receipt_line(item.lot)
    if type(accepted) is not bool:
        raise ValidationError("Kết quả xác minh không hợp lệ.")
    reason = _text(reason, "Lý do quyết định", 4000)
    before = {"supplier_lot_code": item.lot.supplier_lot_code,
              "expires_on": item.lot.expires_on.isoformat() if item.lot.expires_on else None}
    item.accepted, item.verified_by, item.verified_at = accepted, actor, timezone.now()
    item.save(update_fields=["accepted", "verified_by", "verified_at"])
    if accepted:
        if item.proposed_lot_code:
            item.lot.supplier_lot_code = item.proposed_lot_code
        if item.proposed_expires_on:
            item.lot.expires_on = item.proposed_expires_on
        item.lot.save(update_fields=["supplier_lot_code", "expires_on"])
    _audit(actor=actor, action="inventory.qc.lot_verification.decided", target=item,
           location=location, before=before, after={"accepted": accepted,
           "supplier_lot_code": item.lot.supplier_lot_code,
           "expires_on": item.lot.expires_on.isoformat() if item.lot.expires_on else None},
           reason=reason, requester=item.requested_by, decision_maker=actor)
    return item


@transaction.atomic
def request_expiry_exception(*, actor, part_id, evidence_id, reason):
    location = _central()
    _require(actor, CHECK, location)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    part = QCPart.objects.select_for_update().select_related("lot__product").filter(pk=part_id).first()
    if part is None or part.status != QCPart.Status.PENDING or part.revisions.exclude(approved=False).exists():
        raise ValidationError("Phần hàng không còn chờ QC.")
    _receipt_line(part.lot)
    policy = effective_policy(part.lot.product)
    if policy is None or policy.expiry_mode != QCPolicyVersion.ExpiryMode.REQUIRED or part.lot.expires_on is None:
        raise ValidationError("Chưa có căn cứ hạn dùng để yêu cầu ngoại lệ.")
    remaining = (part.lot.expires_on - qc_today()).days
    if remaining < 0:
        raise ValidationError("Hàng đã quá hạn không được yêu cầu ngoại lệ giải phóng.")
    if remaining >= policy.min_remaining_days:
        raise ValidationError("Lô không dưới ngưỡng hạn dùng.")
    evidence = QCEvidence.objects.filter(pk=evidence_id, part=part, purpose="EXCEPTION").first()
    if evidence is None:
        raise ValidationError("Ngoại lệ cần bằng chứng gắn với phần hàng.")
    if QCExpiryException.objects.filter(part=part, approved__isnull=True).exists():
        raise ValidationError("Đã có yêu cầu ngoại lệ đang chờ duyệt.")
    item = QCExpiryException.objects.create(
        part=part, policy=policy, effective_expires_on=part.lot.expires_on,
        minimum_days=policy.min_remaining_days, remaining_days=remaining,
        reason=_text(reason, "Lý do ngoại lệ", 4000), evidence=evidence, requested_by=actor,
    )
    _audit(actor=actor, action="inventory.qc.expiry_exception.requested", target=item, location=location,
           before={}, after={"part_id": part_id, "remaining_days": remaining,
                             "minimum_days": policy.min_remaining_days, "policy_id": policy.pk}, reason=reason,
           requester=actor)
    return item


@transaction.atomic
def decide_expiry_exception(*, actor, exception_id, approved, reason):
    location = _central()
    _require(actor, APPROVE_EXCEPTION, location)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    item = QCExpiryException.objects.select_for_update().select_related("part").filter(pk=exception_id).first()
    if item is None or item.approved is not None or item.part.status != QCPart.Status.PENDING or item.part.revisions.exclude(approved=False).exists():
        raise ValidationError("Ngoại lệ không còn chờ duyệt.")
    _receipt_line(item.part.lot)
    if item.requested_by_id == actor.pk:
        raise PermissionError("Người yêu cầu không được tự duyệt ngoại lệ.")
    if type(approved) is not bool:
        raise ValidationError("Quyết định không hợp lệ.")
    reason = _text(reason, "Lý do quyết định", 4000)
    if approved and (item.part.lot.expires_on is None or item.part.lot.expires_on < qc_today()):
        raise ValidationError("Hàng đã quá hạn hoặc chưa rõ hạn không được duyệt ngoại lệ.")
    item.approved, item.decided_by, item.decided_at, item.decision_reason = approved, actor, timezone.now(), reason
    item.save(update_fields=["approved", "decided_by", "decided_at", "decision_reason"])
    _audit(actor=actor, action="inventory.qc.expiry_exception.decided", target=item, location=location,
           before={"status": "PENDING"}, after={"approved": approved, "reason": reason}, reason=reason,
           requester=item.requested_by, decision_maker=actor)
    return item


def _check_release_gates(part, policy, location):
    if policy is None:
        raise ValidationError("Chưa có chính sách QC hiệu lực cho SKU hoặc nhóm hàng.")
    if policy.expiry_mode == QCPolicyVersion.ExpiryMode.NOT_APPLICABLE and policy.product_id != part.lot.product_id:
        raise ValidationError("Không áp dụng hạn dùng phải khai báo riêng cho SKU.")
    _evidence_rule()
    if not policy.required_document_types:
        raise ValidationError("Chưa cấu hình chứng từ bắt buộc.")
    checks = {check.criterion: check for check in part.checks.all()}
    if set(checks) != set(CRITERIA):
        raise ValidationError("Checklist QC chưa hoàn tất.")
    if checks["SKU"].result != QCCheckResult.Result.PASS or checks["QUANTITY"].result != QCCheckResult.Result.PASS or checks["DOCUMENT"].result != QCCheckResult.Result.PASS:
        raise ValidationError("SKU, lượng và chứng từ phải được kiểm tra đạt.")
    if any(check.result == QCCheckResult.Result.FAIL for check in checks.values()):
        raise ValidationError("Checklist còn tiêu chí Không đạt.")
    if any(check.result == QCCheckResult.Result.NA and
           (code not in policy.na_allowed or code in {"SKU", "QUANTITY"} or not check.note.strip())
           for code, check in checks.items()):
        raise ValidationError("Kết quả Không áp dụng không còn hợp lệ theo chính sách hiện hành.")
    if policy.expiry_mode == QCPolicyVersion.ExpiryMode.REQUIRED and checks["EXPIRY"].result != QCCheckResult.Result.PASS:
        raise ValidationError("Phải kiểm tra hạn dùng áp dụng.")
    if policy.expiry_mode == QCPolicyVersion.ExpiryMode.NOT_APPLICABLE and checks["EXPIRY"].result != QCCheckResult.Result.NA:
        raise ValidationError("SKU không áp dụng hạn dùng phải ghi Không áp dụng có lý do.")
    if not part.lot.supplier_lot_code:
        raise ValidationError("Mã lô chưa được ghi hoặc xác minh.")
    line = _receipt_line(part.lot)
    for document_type in set(policy.required_document_types) | {"DELIVERY_NOTE"}:
        if not QCEvidence.objects.filter(receipt=line.receipt,
                                          purpose=f"DOCUMENT:{document_type}").exclude(file="").filter(
            Q(lot=part.lot) | Q(lot__isnull=True)
        ).exists():
            raise ValidationError("Thiếu loại chứng từ bắt buộc.")
    if line.discrepancy != ZERO:
        expected_kind = QCDiscrepancy.Kind.EXCESS if line.discrepancy > ZERO else QCDiscrepancy.Kind.SHORTAGE
        if not QCDiscrepancy.objects.filter(
            receipt=line.receipt, lot=part.lot, kind=expected_kind,
            qcpartrevision__isnull=True, quantity=abs(line.discrepancy), part__isnull=True, resolved_at__isnull=False
        ).exists():
            raise ValidationError("Sai lệch lượng phiếu nhận chưa được quản lý xác nhận xử lý.")
    related = (Q(lot=part.lot) & (Q(part__isnull=True) | Q(part=part))) | (
        Q(lot__isnull=True, kind__in=["DOCUMENT", "IDENTITY", "EXPIRY", "SHORTAGE"])
        & (Q(receipt=line.receipt) | Q(receipt__isnull=True, order=line.receipt.order)))
    if QCDiscrepancy.objects.filter(related, resolved_at__isnull=True).exists():
        raise ValidationError("Lô hoặc phần hàng còn sai lệch liên quan chưa xử lý.")
    if QCLotVerification.objects.filter(lot=part.lot, accepted__isnull=True).exists():
        raise ValidationError("Lô còn yêu cầu xác minh chưa quyết định.")
    latest_verification = QCLotVerification.objects.filter(lot=part.lot, accepted=True).order_by("-verified_at").first()
    if latest_verification and any(checks[code].checked_at < latest_verification.verified_at for code in ("LOT_CODE", "EXPIRY")):
        raise ValidationError("Cần kiểm tra lại mã lô và hạn dùng sau xác minh bổ sung.")
    remaining = None
    if policy.expiry_mode == QCPolicyVersion.ExpiryMode.REQUIRED:
        if part.lot.expires_on is None:
            raise ValidationError("Chưa có hạn dùng được xác minh.")
        remaining = (part.lot.expires_on - qc_today()).days
        if remaining < 0:
            raise ValidationError("Hàng đã quá hạn không được giải phóng, kể cả đã có ngoại lệ.")
        if remaining < policy.min_remaining_days and not QCExpiryException.objects.filter(
            part=part, policy=policy, effective_expires_on=part.lot.expires_on,
            minimum_days=policy.min_remaining_days, approved=True
        ).exists():
            raise ValidationError("Lô dưới ngưỡng chưa có ngoại lệ được duyệt.")
    return remaining


def participated_in_checks(actor, part):
    return (part.checks.filter(checked_by=actor).exists() or AuditEntry.objects.filter(
        actor=actor, action="inventory.qc.check.saved", target_kind="QCCheckResult",
        target_id__in=[str(pk) for pk in part.checks.values_list("pk", flat=True)]).exists())


@transaction.atomic
def decide_part(*, actor, part_id, outcome, reason):
    location = _central()
    _require(actor, RELEASE, location)
    StockLocation.objects.select_for_update().get(pk=location.pk)
    part = QCPart.objects.select_for_update().select_related("lot__product").filter(pk=part_id).first()
    if part is None or part.status != QCPart.Status.PENDING or part.revisions.exclude(approved=False).exists() or QCDecision.objects.filter(part=part).exists():
        raise ValidationError("Phần hàng đã được quyết định hoặc không tồn tại.")
    _receipt_line(part.lot)
    if participated_in_checks(actor, part):
        raise PermissionError("Người đã ghi checklist không được quyết định phần hàng này.")
    if outcome not in QCDecision.Outcome.values:
        raise ValidationError("Quyết định QC không hợp lệ.")
    reason = _text(reason, "Lý do quyết định", 4000)
    policy = effective_policy(part.lot.product)
    if policy is None:
        raise ValidationError("Chưa có chính sách QC hiệu lực.")
    remaining = None
    if outcome == QCDecision.Outcome.RELEASE:
        remaining = _check_release_gates(part, policy, location)
    else:
        if not QCEvidence.objects.filter(part=part, purpose="DEFECT").exists():
            raise ValidationError("Từ chối chất lượng cần bằng chứng lỗi.")
    position = StockPosition.objects.select_for_update().filter(location=location, lot=part.lot).first()
    if position is None or position.quarantined < part.quantity:
        raise ValidationError("Số dư cách ly không đủ để quyết định phần hàng.")
    before_quarantined = position.quarantined
    snapshot = policy_payload(policy) | {
        "decision_date": qc_today().isoformat(),
        "business_timezone": QC_TIMEZONE,
        "effective_lot_code": part.lot.supplier_lot_code,
        "effective_expires_on": part.lot.expires_on.isoformat() if part.lot.expires_on else None,
        "remaining_days": remaining,
    }
    decision = QCDecision.objects.create(part=part, outcome=outcome, policy=policy,
                                         policy_snapshot=snapshot, reason=reason, decided_by=actor)
    part.status = QCPart.Status.RELEASED if outcome == QCDecision.Outcome.RELEASE else QCPart.Status.REJECTED
    part.save(update_fields=["status"])
    if outcome == QCDecision.Outcome.RELEASE:
        position = apply_stock_change(location=location, lot=part.lot, quarantined_delta=-part.quantity,
                           actor=actor, reason=f"QC giải phóng phần hàng #{part.pk}: {reason}",
                           reference=f"QC:{decision.pk}")
    _audit(actor=actor, action="inventory.qc.decision.recorded", target=decision, location=location,
           before={"part_status": "PENDING", "quarantined": str(before_quarantined)},
           after={"part_status": part.status, "outcome": outcome, "quantity": str(part.quantity),
                  "physical": str(position.physical), "quarantined": str(position.quarantined),
                  "available": str(position.available), "policy": snapshot},
           reason=reason, decision_maker=actor)
    return decision
