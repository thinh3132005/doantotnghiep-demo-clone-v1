"""Email delivery and supplier response recording for approved purchase orders."""

import smtplib
import socket
from datetime import date
from email.utils import make_msgid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from access_audit.models import AuditEntry, StaffProfile

from .models import PurchaseOrder, PurchaseOrderSendAttempt, PurchaseOrderSupplierResponse
from .permissions import SEND_PO_ACTION, has_chain_purchase_action
from .purchase_documents import render_purchase_order_pdf
from .purchasing import _order_payload, _required_text


def _approved_order(code, *, lock=False):
    code = _required_text(code, "Mã PO")
    orders = PurchaseOrder.objects
    if lock:
        orders = orders.select_for_update(of=("self",))
    order = orders.select_related("supplier", "destination", "created_by", "approved_by").filter(
        code__iexact=code
    ).first()
    if order is None:
        raise ValidationError("Không tìm thấy PO.")
    if order.status != PurchaseOrder.Status.APPROVED or not order.approved_at:
        raise ValidationError("Chỉ PO đã được duyệt mới được gửi hoặc xuất PDF.")
    return order


def _require_send_permission(actor):
    if not has_chain_purchase_action(actor, StaffProfile.PURCHASING, SEND_PO_ACTION):
        raise PermissionError("Không có quyền gửi PO cho nhà cung cấp.")


def get_approved_order(code):
    return _approved_order(code)


def create_send_attempt(*, actor, code):
    _require_send_permission(actor)
    with transaction.atomic():
        order = _approved_order(code, lock=True)
        recipient = (order.supplier.email or "").strip()
        if not recipient:
            raise ValidationError("Nhà cung cấp chưa có email nhận PO.")
        try:
            validate_email(recipient)
        except ValidationError as error:
            raise ValidationError("Email nhà cung cấp không hợp lệ.") from error

        previous = order.send_attempts.order_by("-attempt_number").first()
        if previous and previous.status in (
            PurchaseOrderSendAttempt.Status.SENDING,
            PurchaseOrderSendAttempt.Status.SENT,
            PurchaseOrderSendAttempt.Status.UNKNOWN,
        ):
            raise ValidationError("PO đang gửi, đã gửi thành công hoặc chưa xác định được kết quả; hệ thống chặn gửi trùng.")
        number = previous.attempt_number + 1 if previous else 1
        try:
            with transaction.atomic():
                attempt = PurchaseOrderSendAttempt.objects.create(
                    order=order, attempt_number=number, sent_by=actor, recipient_email=recipient,
                )
        except IntegrityError as error:
            raise ValidationError("Đã có yêu cầu gửi PO đang xử lý; không tạo lần gửi trùng.") from error
        AuditEntry.objects.create(
            actor=actor, action="inventory.po.email_send_started", target_kind="purchase_order",
            target_id=str(order.pk), location=order.destination,
            before_state={"send_status": previous.status if previous else "NOT_SENT"},
            after_state={
                "send_status": attempt.status, "attempt_number": number,
                "recipient_email": recipient,
            }, reason="Bắt đầu gửi PO đã duyệt cho nhà cung cấp.",
        )
        return attempt.pk


def _delivery_is_unknown(error):
    return isinstance(error, (TimeoutError, ConnectionError, socket.timeout, smtplib.SMTPServerDisconnected))


def _finish_attempt(*, attempt_id, actor, status, detail="", message_id="", pdf_sha256=""):
    now = timezone.now()
    with transaction.atomic():
        attempt = PurchaseOrderSendAttempt.objects.select_for_update().select_related(
            "order", "order__destination"
        ).get(pk=attempt_id)
        before = {"send_status": attempt.status}
        attempt.status = status
        attempt.completed_at = now
        attempt.failure_detail = detail[:2000]
        attempt.message_id = message_id[:255]
        attempt.pdf_sha256 = pdf_sha256
        attempt.save(update_fields=["status", "completed_at", "failure_detail", "message_id", "pdf_sha256"])
        action = {
            PurchaseOrderSendAttempt.Status.SENT: "inventory.po.email_sent",
            PurchaseOrderSendAttempt.Status.FAILED: "inventory.po.email_send_failed",
            PurchaseOrderSendAttempt.Status.UNKNOWN: "inventory.po.email_delivery_unknown",
        }[status]
        AuditEntry.objects.create(
            actor=actor, action=action, target_kind="purchase_order", target_id=str(attempt.order_id),
            location=attempt.order.destination, before_state=before,
            after_state={
                "send_status": status, "attempt_number": attempt.attempt_number,
                "recipient_email": attempt.recipient_email, "message_id": attempt.message_id,
                "pdf_sha256": attempt.pdf_sha256, "failure_detail": attempt.failure_detail,
            }, reason=detail[:2000] if detail else "Email chứa PO đã được ghi nhận gửi thành công.",
        )


def send_purchase_order(*, actor, code):
    attempt_id = create_send_attempt(actor=actor, code=code)
    attempt = PurchaseOrderSendAttempt.objects.select_related(
        "order", "order__supplier", "order__destination", "order__created_by", "order__approved_by"
    ).get(pk=attempt_id)
    order = attempt.order
    message_id = make_msgid()
    pdf_sha256 = ""
    try:
        from hashlib import sha256

        pdf_bytes = render_purchase_order_pdf(order)
        pdf_sha256 = sha256(pdf_bytes).hexdigest()
        attempt.pdf_sha256 = pdf_sha256
        attempt.save(update_fields=["pdf_sha256"])
        if not settings.DEFAULT_FROM_EMAIL:
            raise ValidationError("Cần cấu hình DEFAULT_FROM_EMAIL hoặc PO_BUYER_EMAIL trước khi gửi PO.")
        message = EmailMessage(
            subject=f"Đơn đặt hàng {order.code}",
            body=(
                f"Kính gửi {order.supplier.name},\n\n"
                f"Vui lòng xem đơn đặt hàng {order.code} đã được phê duyệt trong tệp PDF đính kèm.\n"
                "Đề nghị phản hồi xác nhận và ngày giao dự kiến.\n\nTrân trọng."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[attempt.recipient_email],
            headers={"Message-ID": message_id},
        )
        message.attach(f"{order.code}.pdf", pdf_bytes, "application/pdf")
        sent_count = message.send(fail_silently=False)
        if sent_count != 1:
            raise RuntimeError("Email backend không xác nhận đã gửi thư.")
    except Exception as error:
        status = (
            PurchaseOrderSendAttempt.Status.UNKNOWN
            if _delivery_is_unknown(error)
            else PurchaseOrderSendAttempt.Status.FAILED
        )
        detail = "Không xác định được email đã tới hệ thống nhận; cần kiểm tra trước khi gửi lại." if status == PurchaseOrderSendAttempt.Status.UNKNOWN else f"Gửi PO thất bại: {error}"
        _finish_attempt(
            attempt_id=attempt_id, actor=actor, status=status, detail=detail,
            message_id=message_id, pdf_sha256=pdf_sha256,
        )
    else:
        _finish_attempt(
            attempt_id=attempt_id, actor=actor, status=PurchaseOrderSendAttempt.Status.SENT,
            message_id=message_id, pdf_sha256=pdf_sha256,
        )
    return _order_payload(_approved_order(code))


def record_supplier_response(*, actor, code, response_text, expected_delivery_date=None):
    _require_send_permission(actor)
    response_text = _required_text(response_text, "Phản hồi nhà cung cấp")
    if len(response_text) > 4000:
        raise ValidationError("Phản hồi nhà cung cấp không được vượt quá 4000 ký tự.")
    if expected_delivery_date in (None, ""):
        expected_delivery_date = None
    elif isinstance(expected_delivery_date, str):
        expected_delivery_date = parse_date(expected_delivery_date)
        if expected_delivery_date is None:
            raise ValidationError("Ngày giao dự kiến không hợp lệ.")
    elif not isinstance(expected_delivery_date, date):
        raise ValidationError("Ngày giao dự kiến không hợp lệ.")

    with transaction.atomic():
        order = _approved_order(code, lock=True)
        if not order.send_attempts.exists():
            raise ValidationError("Chỉ ghi nhận phản hồi sau khi đã có lần gửi PO.")
        response = PurchaseOrderSupplierResponse.objects.create(
            order=order, recorded_by=actor, response_text=response_text,
            expected_delivery_date=expected_delivery_date,
        )
        AuditEntry.objects.create(
            actor=actor, action="inventory.po.supplier_response_recorded",
            target_kind="purchase_order", target_id=str(order.pk), location=order.destination,
            before_state={}, after_state={
                "response_text": response.response_text,
                "expected_delivery_date": response.expected_delivery_date.isoformat() if response.expected_delivery_date else None,
                "recorded_at": response.recorded_at.isoformat(),
            }, reason=response.response_text,
        )
    return _order_payload(_approved_order(code))
