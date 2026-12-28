"""Close the unreceived remainder without rewriting the approved purchase order."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Sum, OuterRef, Subquery
from django.db.models.functions import Coalesce
from .models import QCPartRevision
from django.utils import timezone

from access_audit.models import AuditEntry, StaffProfile

from .models import PurchaseOrder, PurchaseOrderClosedLine, PurchaseOrderClosure, PurchaseReceiptLine, ReplenishmentProposal
from .warehouse_access import is_local_staff
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION
from .warehouse_access import has_action_at_location


ZERO = Decimal("0")
STATUS = PurchaseOrderClosure.Status


class ClosureConflict(ValidationError):
    pass


def _text(value, label, maximum=128):
    if not isinstance(value, str) or not value.strip() or "\x00" in value or len(value.strip()) > maximum:
        raise ValidationError(f"{label} không hợp lệ.")
    return value.strip()


def _can_decide(actor, order):
    return has_action_at_location(actor, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION, order.destination)


def _can_request(actor, order):
    if is_local_staff(actor):
        return False
    return _can_decide(actor, order) or has_action_at_location(
        actor, StaffProfile.PURCHASING, CREATE_PO_ACTION, order.destination,
    )


def net_received():
    # Independent sums avoid multiplying gross receipts when a lot is split more than once.
    gross = PurchaseReceiptLine.objects.filter(order_line_id=OuterRef("pk")).values("order_line_id").annotate(
        total=Sum("received_quantity")).values("total")
    shortage = QCPartRevision.objects.filter(line__order_line_id=OuterRef("pk"), kind="SHORTAGE",
                                             approved=True).values("line__order_line_id").annotate(
        total=Sum("quantity")).values("total")
    return Coalesce(Subquery(gross), ZERO) - Coalesce(Subquery(shortage), ZERO)


def received_by_order_line(order):
    return dict(order.lines.annotate(net=net_received()).values_list("pk", "net"))


def closed_quantity(line):
    remainder = getattr(line, "closed_remainder", None)
    return remainder.quantity if remainder is not None else ZERO


def _record(item):
    return {
        "id": item.pk, "status": item.status, "evidence_reference": item.evidence_reference,
        "request_reason": item.request_reason, "requested_by": item.requested_by.get_username(),
        "requested_at": item.requested_at.isoformat(), "decision_reason": item.decision_reason,
        "decided_by": item.decided_by.get_username() if item.decided_by_id else None,
        "decided_at": item.decided_at.isoformat() if item.decided_at else None,
        "lines": [{"sku": row.order_line.product.sku, "quantity": format(row.quantity, "f")}
                  for row in item.closed_lines.select_related("order_line__product").order_by("order_line_id")],
    }


def closure_details(order, actor):
    requests = order.closure_requests.select_related("requested_by", "decided_by").order_by("-id")
    latest = requests.first()
    return {
        "can_request": order.status == PurchaseOrder.Status.APPROVED
        and (latest is None or latest.status == STATUS.REJECTED) and _can_request(actor, order)
        and order.lines.annotate(received=net_received())
        .filter(quantity__gt=F("received")).exists(),
        "can_decide": latest is not None and latest.status == STATUS.PENDING
        and latest.requested_by_id != actor.pk and _can_decide(actor, order),
        "latest": _record(latest) if latest else None,
    }


def _audit(item, actor, action, before, reason):
    AuditEntry.objects.create(
        actor=actor, action=f"inventory.po.closure.{action}", target_kind="PurchaseOrderClosure",
        target_id=str(item.pk), location=item.order.destination, requester=item.requested_by,
        decision_maker=item.decided_by, before_state=before, after_state=_record(item), reason=reason,
    )


@transaction.atomic
def change_purchase_closure(*, actor, code, data):
    action = data.get("action")
    if action not in ("request", "approve", "reject"):
        raise ValidationError("Thao tác đóng PO không hợp lệ.")
    event = _text(data.get("event_id"), "Mã thao tác")
    reason = _text(data.get("reason"), "Lý do", 2000)
    orders = PurchaseOrder.objects.select_related("destination")
    order = orders.filter(code__iexact=code).first()
    if order is None:
        raise ValidationError("Không tìm thấy PO.")
    if not (_can_request(actor, order) if action == "request" else _can_decide(actor, order)):
        raise PermissionError("Không có quyền xử lý đóng PO tại điểm nhận này.")
    if order.status != PurchaseOrder.Status.APPROVED:
        raise ValidationError("Chỉ đóng phần chưa nhận của PO đã duyệt.")
    if action == "approve":
        # Replenishment review takes proposal locks before PO locks. Receipts take only the PO lock.
        proposal_ids = order.lines.exclude(purchase_proposal_id=None).values_list("purchase_proposal_id", flat=True)
        list(ReplenishmentProposal.objects.select_for_update().filter(pk__in=proposal_ids).order_by("pk"))
    order = orders.select_for_update(of=("self",)).get(pk=order.pk)
    if not (_can_request(actor, order) if action == "request" else _can_decide(actor, order)):
        raise PermissionError("Không có quyền xử lý đóng PO tại điểm nhận này.")
    requests = order.closure_requests

    if action == "request":
        evidence = _text(data.get("evidence_reference"), "Tham chiếu xác nhận của nhà cung cấp")
        if requests.filter(decision_event=event).exists():
            raise ClosureConflict("Mã thao tác đã được dùng cho quyết định đóng.")
        previous = requests.filter(request_event=event).first()
        if previous:
            if (previous.requested_by_id, previous.evidence_reference, previous.request_reason) != (actor.pk, evidence, reason):
                raise ClosureConflict("Mã yêu cầu đóng đã được dùng với nội dung khác.")
            return _record(previous)
        if requests.filter(status__in=(STATUS.PENDING, STATUS.APPROVED)).exists():
            raise ClosureConflict("PO đã có yêu cầu chờ xử lý hoặc đã đóng phần còn lại.")
        if QCPartRevision.objects.filter(line__receipt__order=order, approved=None).exists():
            raise ClosureConflict("Cần xử lý kiểm đếm thiếu trước khi đóng PO.")
        received = received_by_order_line(order)
        if not any(line.quantity > received.get(line.pk, ZERO) for line in order.lines.all()):
            raise ValidationError("PO không còn phần chưa nhận để đóng.")
        item = requests.create(request_event=event, evidence_reference=evidence, request_reason=reason, requested_by=actor)
        _audit(item, actor, "requested", {}, reason)
        return _record(item)

    request_id = data.get("request_id")
    if type(request_id) is not int or not 0 < request_id < 2**63:
        raise ValidationError("Mã yêu cầu đóng không hợp lệ.")
    item = requests.filter(pk=request_id).first()
    if item is None:
        raise ValidationError("Không tìm thấy yêu cầu đóng của PO.")
    if item.requested_by_id == actor.pk:
        raise PermissionError("Người gửi yêu cầu không được tự quyết định đóng PO.")
    status = STATUS.APPROVED if action == "approve" else STATUS.REJECTED
    if requests.filter(request_event=event).exists():
        raise ClosureConflict("Mã thao tác đã được dùng cho yêu cầu đóng.")
    previous = requests.filter(decision_event=event).first()
    if previous:
        if (previous.pk, previous.decided_by_id, previous.status, previous.decision_reason) != (item.pk, actor.pk, status, reason):
            raise ClosureConflict("Mã quyết định đóng đã được dùng với nội dung khác.")
        return _record(previous)
    if item.status != STATUS.PENDING:
        raise ClosureConflict("Yêu cầu đóng đã có quyết định.")

    before = _record(item)
    if status == STATUS.APPROVED:
        lines = list(order.lines.order_by("pk"))
        if QCPartRevision.objects.filter(line__receipt__order=order, approved=None).exists():
            raise ClosureConflict("Cần xử lý kiểm đếm thiếu trước khi đóng PO.")
        received = received_by_order_line(order)
        remainder = [
            PurchaseOrderClosedLine(closure=item, order_line=line, quantity=line.quantity - received.get(line.pk, ZERO))
            for line in lines if line.quantity > received.get(line.pk, ZERO)
        ]
        if not remainder:
            raise ValidationError("PO đã nhận đủ trong lúc chờ. Từ chối yêu cầu đóng để lưu kết quả xử lý.")
        PurchaseOrderClosedLine.objects.bulk_create(remainder)
    item.status, item.decision_event, item.decision_reason = status, event, reason
    item.decided_by, item.decided_at = actor, timezone.now()
    item.save(update_fields=["status", "decision_event", "decision_reason", "decided_by", "decided_at"])
    _audit(item, actor, "approved" if status == STATUS.APPROVED else "rejected", before, reason)
    return _record(item)
