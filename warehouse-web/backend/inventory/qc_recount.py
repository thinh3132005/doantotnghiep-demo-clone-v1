"""Post-receipt recounts. Serialize PO -> point -> receipt line -> part -> position."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .ledger import apply_stock_change
from .models import (PurchaseOrder, PurchaseOrderClosure, PurchaseReceiptLine, QCDecision,
                     QCDiscrepancy, QCEvidence, QCExpiryException, QCPart, QCPartRevision,
                     StockLocation, StockPosition)
from .qc import (CHECK, RECORD_DISCREPANCY, RESOLVE_DISCREPANCY, _audit, _central,
                 _quantity, _require, _text, record_discrepancy)


def _id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValidationError("Mã hồ sơ không hợp lệ.")
    return value


def _proof(actor, line, part, pk):
    proof = QCEvidence.objects.filter(
        pk=_id(pk), purpose="RECOUNT", receipt=line.receipt, order=line.receipt.order,
        lot_id=line.lot_id, part=part, discrepancy=None, uploaded_by=actor,
    ).first()
    if not proof or not proof.file or not proof.size_bytes:
        raise ValidationError("Chọn biên bản kiểm đếm của bạn cho đúng phần hàng.")
    try:
        if proof.file.size != proof.size_bytes:
            raise ValidationError("Dung lượng biên bản không khớp.")
    except OSError as exc:
        raise ValidationError("Không đọc được biên bản kiểm đếm.") from exc
    return proof


def _new_part(actor, part, quantity):
    if not quantity:
        return None
    return QCPart.objects.create(lot=part.lot, quantity=quantity, created_by=actor)


@transaction.atomic
def revise(actor, data):
    action = data.get("action")
    if action not in ("split_part", "request_shortage", "decide_shortage"):
        raise ValidationError("Thao tác kiểm đếm không hợp lệ.")
    split = action == "split_part"
    deciding = action == "decide_shortage"
    permission = RESOLVE_DISCREPANCY if deciding else CHECK if split else RECORD_DISCREPANCY
    location = _central()
    _require(actor, permission, location)
    reason = _text(data.get("reason"), "Lý do", 4000)
    part_id = _id(data.get("part_id"))
    orders = PurchaseOrder.objects.filter(destination=location, receipts__lines__lot__qc_parts__id=part_id)
    order = orders.select_for_update(of=("self",)).first()
    if not order or order.status != PurchaseOrder.Status.APPROVED:
        raise ValidationError("Không tìm thấy phần hàng thuộc PO đã duyệt tại kho trung tâm.")
    location = StockLocation.objects.select_for_update().get(pk=location.pk)
    _require(actor, permission, location)
    if not location.is_central or not location.is_active:
        raise ValidationError("Điểm nhận không còn hoạt động.")
    line = PurchaseReceiptLine.objects.select_for_update(of=("self",)).get(
        receipt__order=order, lot__qc_parts__id=part_id)
    part = QCPart.objects.select_for_update().get(pk=part_id, lot_id=line.lot_id)
    product = part.lot.product
    if line.order_line.order_id != order.pk or line.order_line.product_id != product.pk:
        raise ValidationError("Dòng nhận không khớp PO.")
    if deciding:
        item = part.revisions.select_for_update().filter(
            pk=_id(data.get("revision_id")), kind="SHORTAGE", line=line).first()
        approve = data.get("approve")
        if not item or type(approve) is not bool:
            raise ValidationError("Quyết định không hợp lệ.")
        if actor.pk == item.requested_by_id:
            raise PermissionError("Người đề nghị không được tự duyệt hoặc từ chối.")
        if item.approved is not None:
            if (item.approved, item.decided_by_id, item.resolution) == (approve, actor.pk, reason):
                return item
            raise ValidationError("Đã có quyết định khác.")
        amount = item.quantity
    else:
        raw = data.get("quantity")
        if not isinstance(raw, str) or len(raw) > 19 or not raw.replace(".", "", 1).isascii() or not raw.replace(".", "", 1).isdigit():
            raise ValidationError("Nhập lượng theo đơn vị cơ sở, tối đa 6 chữ số thập phân.")
        amount = _quantity(raw, product)
        proof_id = None if split else _id(data.get("evidence_id"))
        prior = part.revisions.filter(kind="SPLIT").first() if split else QCPartRevision.objects.filter(evidence_id=proof_id).first()
        if prior:
            if (prior.part_id, prior.requested_by_id, prior.quantity, prior.reason) == (part_id, actor.pk, amount, reason):
                return prior
            raise ValidationError("Phần hàng hoặc biên bản đã dùng cho yêu cầu khác.")
        if part.revisions.exclude(approved=False).exists():
            raise ValidationError("Phần hàng đã thay thế hoặc đang chờ duyệt.")
    if part.status != "PENDING" or QCDecision.objects.filter(part=part).exists():
        raise ValidationError("Chỉ điều chỉnh phần đang chờ QC.")
    if amount > part.quantity or (split and amount == part.quantity):
        raise ValidationError("Lượng không hợp lệ trong phần đang cách ly.")
    if not deciding or approve:
        if not split and order.closure_requests.filter(status__in=[
                PurchaseOrderClosure.Status.PENDING, PurchaseOrderClosure.Status.APPROVED]).exists():
            raise ValidationError("PO đang chờ đóng hoặc đã đóng phần chưa nhận.")
        if part.discrepancies.filter(resolved_at=None).exists() or QCExpiryException.objects.filter(part=part, approved=None).exists():
            raise ValidationError("Còn sai lệch hoặc ngoại lệ chờ xử lý trên phần này.")
        position = StockPosition.objects.select_for_update().filter(location=location, lot=part.lot).first()
        if not position or position.quarantined < part.quantity:
            raise ValidationError("Không đủ lượng cách ly của phần hàng.")
    if split:
        item = QCPartRevision.objects.create(
            part=part, line=line, kind="SPLIT", quantity=amount, requested_by=actor,
            reason=reason, approved=True, first=_new_part(actor, part, part.quantity - amount),
            second=_new_part(actor, part, amount))
    elif not deciding:
        proof = _proof(actor, line, part, proof_id)
        discrepancy = record_discrepancy(
            actor=actor, kind="SHORTAGE", observed_sku=product.sku, quantity=str(amount),
            holding_location=location.code, description=reason, quantity_unit=product.base_unit.code,
            receipt_id=line.receipt_id, lot_id=line.lot_id)
        item = QCPartRevision.objects.create(part=part, line=line, kind="SHORTAGE", quantity=amount,
                                             requested_by=actor, reason=reason, evidence=proof,
                                             discrepancy=discrepancy)
    else:
        discrepancy = QCDiscrepancy.objects.select_for_update().get(pk=item.discrepancy_id)
        if discrepancy.resolved_at or (discrepancy.receipt_id, discrepancy.lot_id, discrepancy.order_id,
                discrepancy.quantity, discrepancy.kind) != (line.receipt_id, line.lot_id, order.pk, amount, "SHORTAGE"):
            raise ValidationError("Hồ sơ sai lệch không còn khớp.")
        if approve:
            _proof(item.requested_by, line, part, item.evidence_id)
            item.first = _new_part(actor, part, part.quantity - amount)
            apply_stock_change(location=location, lot=part.lot, actor=actor,
                               physical_delta=-amount, quarantined_delta=-amount,
                               reference=f"QC-SHORT:{item.pk}", reason=reason)
        item.approved, item.decided_at, item.decided_by, item.resolution = approve, timezone.now(), actor, reason
        item.save(update_fields=["approved", "decided_at", "decided_by", "resolution", "first"])
        discrepancy.resolved_by, discrepancy.resolved_at = actor, item.decided_at
        discrepancy.resolution = ("Duyệt thiếu. " if approve else "Từ chối điều chỉnh. ") + reason
        discrepancy.save(update_fields=["resolved_by", "resolved_at", "resolution"])
    _audit(actor=actor, action=f"inventory.qc.{action}", target=item, location=location,
           before={"part": part.pk, "quantity": str(part.quantity), "line": line.pk},
           after={"amount": str(amount), "approved": item.approved, "first": item.first_id,
                  "second": item.second_id, "proof": item.evidence_id, "discrepancy": item.discrepancy_id},
           reason=reason, requester=item.requested_by, decision_maker=actor if deciding else None)
    return item
