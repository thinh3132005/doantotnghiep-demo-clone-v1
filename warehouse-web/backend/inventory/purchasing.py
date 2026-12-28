"""Chain-scoped purchase order commands. No stock changes happen here."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils.dateparse import parse_date
from django.utils import timezone

from access_audit.models import AuditEntry, StaffProfile
from sales.models import Product
from sales.quantities import validate_sku_quantity

from .models import PurchaseOrder, PurchaseOrderLine, ReplenishmentProposal, StockLocation, Supplier, SupplierPriceVersion
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION, has_chain_purchase_action
from .purchase_price_options import effective_approved_prices
from .business_time import business_date
from .purchase_replenishment import purchase_basis_expired
from .replenishment_proposals import can_read, staff_owns_scope
from .warehouse_access import is_local_staff


def _required_text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 128:
        raise ValidationError(f"{label} không hợp lệ.")
    return value.strip()


def _order_payload(order):
    lines = []
    total = Decimal("0")
    for line in order.lines.select_related("product", "product__base_unit").order_by("id"):
        line_total = line.quantity * line.unit_price
        total += line_total
        lines.append({
            "sku": line.product.sku,
            "product_name": line.product.name,
            "unit": line.product.base_unit.name,
            "quantity": f"{line.quantity:.6f}",
            "unit_price": f"{line.unit_price:.6f}",
            "line_total": f"{line_total:.6f}",
            "price_version_id": line.price_version_id,
            "purchase_proposal_id": line.purchase_proposal_id,
        })
    attempts = list(order.send_attempts.select_related("sent_by").order_by("attempt_number"))
    responses = list(order.supplier_responses.select_related("recorded_by").order_by("recorded_at", "id"))
    return {
        "code": order.code,
        "supplier_code": order.supplier.code,
        "supplier_name": order.supplier.name,
        "supplier_email": order.supplier.email,
        "supplier_phone": order.supplier.phone,
        "supplier_address": order.supplier.address,
        "destination_code": order.destination.code,
        "destination_name": order.destination.name,
        "destination_address": order.destination.address or settings.PO_DESTINATION_ADDRESS,
        "status": order.status,
        "created_by": order.created_by.get_username(),
        "created_at": order.created_at.isoformat().replace("+00:00", "Z"),
        "approved_by": order.approved_by.get_username() if order.approved_by_id else None,
        "approved_at": order.approved_at.isoformat().replace("+00:00", "Z") if order.approved_at else None,
        "requested_delivery_date": order.requested_delivery_date.isoformat() if order.requested_delivery_date else None,
        "notes": order.notes,
        "total_value": f"{total:.6f}",
        "lines": lines,
        "send_status": attempts[-1].status if attempts else "NOT_SENT",
        "send_attempts": [
            {
                "attempt_number": attempt.attempt_number,
                "status": attempt.status,
                "recipient_email": attempt.recipient_email,
                "sent_by": attempt.sent_by.get_username(),
                "started_at": attempt.started_at.isoformat().replace("+00:00", "Z"),
                "completed_at": attempt.completed_at.isoformat().replace("+00:00", "Z") if attempt.completed_at else None,
                "failure_detail": attempt.failure_detail,
                "message_id": attempt.message_id,
            }
            for attempt in attempts
        ],
        "supplier_responses": [
            {
                "response_text": response.response_text,
                "expected_delivery_date": response.expected_delivery_date.isoformat() if response.expected_delivery_date else None,
                "recorded_by": response.recorded_by.get_username(),
                "recorded_at": response.recorded_at.isoformat().replace("+00:00", "Z"),
            }
            for response in responses
        ],
    }


def _lock_purchase_proposals(actor, destination, lines):
    proposal_ids = set()
    for line in lines:
        if not isinstance(line, dict):
            raise ValidationError("Dòng PO không hợp lệ.")
        proposal_id = line.get("purchase_proposal_id")
        if proposal_id is not None:
            if type(proposal_id) is not int or not 0 < proposal_id < 2**63:
                raise ValidationError("Mã đề xuất mua không hợp lệ.")
            if proposal_id in proposal_ids:
                raise ValidationError("Một đề xuất mua chỉ được tham chiếu một lần trong một PO.")
            proposal_ids.add(proposal_id)
    proposals = ReplenishmentProposal.objects.select_for_update().filter(
        pk__in=proposal_ids, source=destination, kind=ReplenishmentProposal.Kind.PURCHASE,
    ).prefetch_related("destinations").order_by("pk")
    locked = {proposal.pk: proposal for proposal in proposals}
    if proposal_ids != locked.keys() or any(
        not (staff_owns_scope(actor, proposal, lock=True) if is_local_staff(actor) else can_read(actor, proposal))
        for proposal in locked.values()
    ):
        raise PermissionError("Đề xuất mua không thuộc phạm vi lập PO.")
    return locked


def _validate_purchase_allocation(proposal, product, quantity):
    from .counter_demand import require_pos_basis
    require_pos_basis(proposal)
    if proposal.status != ReplenishmentProposal.Status.ACCEPTED:
        raise ValidationError("Đề xuất mua chưa được chấp nhận.")
    if proposal.product_id != product.pk or proposal.snapshot.get("unit") != product.base_unit.code:
        raise ValidationError("SKU hoặc đơn vị cơ sở không khớp đề xuất mua.")
    if purchase_basis_expired(proposal.snapshot, business_date()):
        raise ValidationError("Kỳ nhu cầu của đề xuất đã hết. Cần xác minh lại căn cứ trước khi lập PO mới.")
    approved = Decimal(proposal.accepted["quantity"])
    totals = proposal.purchase_order_lines.aggregate(
        ordered=Sum("quantity", default=Decimal("0")), closed=Sum("closed_remainder__quantity", default=Decimal("0")),
    )
    allocated = totals["ordered"] - totals["closed"]
    if quantity > approved - allocated:
        raise ValidationError("Lượng dòng PO vượt lượng còn lại của đề xuất mua.")
    return allocated


@transaction.atomic
def create_purchase_order(*, actor, code, supplier_code, lines, reason, requested_delivery_date=None, notes=""):
    if not has_chain_purchase_action(actor, StaffProfile.PURCHASING, CREATE_PO_ACTION):
        raise PermissionError("Không có quyền lập PO cấp chuỗi.")
    code = _required_text(code, "Mã PO")
    supplier_code = _required_text(supplier_code, "Mã nhà cung cấp")
    reason = _required_text(reason, "Lý do")
    if requested_delivery_date in (None, ""):
        requested_delivery_date = None
    elif isinstance(requested_delivery_date, str):
        requested_delivery_date = parse_date(requested_delivery_date)
        if requested_delivery_date is None:
            raise ValidationError("Ngày giao yêu cầu không hợp lệ.")
    else:
        raise ValidationError("Ngày giao yêu cầu không hợp lệ.")
    if not isinstance(notes, str) or len(notes) > 4000:
        raise ValidationError("Ghi chú PO không hợp lệ.")
    notes = notes.strip()
    if not isinstance(lines, list) or not lines:
        raise ValidationError("PO cần ít nhất một dòng hàng.")
    supplier = Supplier.objects.select_for_update().filter(code__iexact=supplier_code, is_active=True).first()
    if supplier is None:
        raise ValidationError("Không tìm thấy nhà cung cấp đang hoạt động.")
    destination = StockLocation.objects.filter(is_central=True).first()
    if destination is None:
        raise ValidationError("Chưa cấu hình kho trung tâm.")
    proposals = _lock_purchase_proposals(actor, destination, lines)
    prices = effective_approved_prices().filter(supplier=supplier)
    validated = []
    seen = set()
    for raw in lines:
        sku = _required_text(raw.get("sku"), "SKU")
        product = Product.objects.filter(sku__iexact=sku).first()
        if product is None or product.pk in seen:
            raise ValidationError("SKU không tồn tại hoặc bị lặp trong PO.")
        seen.add(product.pk)
        quantity_text = raw.get("quantity")
        if not isinstance(quantity_text, str):
            raise ValidationError("Lượng phải là chuỗi thập phân theo đơn vị cơ sở.")
        try:
            quantity = Decimal(quantity_text)
        except Exception as error:
            raise ValidationError("Lượng không hợp lệ.") from error
        validate_sku_quantity(product, quantity)
        version_id = raw.get("price_version_id")
        if type(version_id) is not int or version_id < 1:
            raise ValidationError("Cần phiên bản giá đã duyệt.")
        price = prices.filter(pk=version_id, product=product).first()
        if price is None:
            raise ValidationError("Phiên bản giá không có hiệu lực hoặc chưa được duyệt.")
        proposal = proposals.get(raw.get("purchase_proposal_id"))
        allocated = _validate_purchase_allocation(proposal, product, quantity) if proposal else None
        validated.append((product, quantity, price, proposal, allocated))
    if PurchaseOrder.objects.filter(code__iexact=code).exists():
        raise ValidationError("Mã PO đã tồn tại.")
    try:
        order = PurchaseOrder.objects.create(
            code=code, supplier=supplier, destination=destination, created_by=actor,
            requested_delivery_date=requested_delivery_date, notes=notes,
        )
        for product, quantity, price, proposal, allocated in validated:
            line = PurchaseOrderLine.objects.create(
                order=order, product=product, quantity=quantity,
                price_version=price, unit_price=price.unit_price, purchase_proposal=proposal,
            )
            if proposal:
                AuditEntry.objects.create(
                    actor=actor, action="inventory.replenishment.allocated_to_po",
                    target_kind="ReplenishmentProposal", target_id=str(proposal.pk), location=destination,
                    before_state={"allocated": str(allocated)},
                    after_state={"allocated": str(allocated + quantity), "quantity": str(quantity),
                                 "po": order.code, "po_line_id": line.pk},
                    reason=reason,
                )
    except IntegrityError as error:
        raise ValidationError("PO không thể được tạo; kiểm tra mã và dòng hàng.") from error
    AuditEntry.objects.create(
        actor=actor, action="inventory.po.created", target_kind="purchase_order",
        target_id=str(order.pk), location=destination, before_state={},
        after_state={
            "code": order.code, "status": order.status,
            "requested_delivery_date": order.requested_delivery_date.isoformat() if order.requested_delivery_date else None,
            "notes": order.notes,
        }, reason=reason,
    )
    return _order_payload(order)


@transaction.atomic
def approve_purchase_order(*, actor, code, reason):
    if not has_chain_purchase_action(actor, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION):
        raise PermissionError("Không có quyền duyệt PO cấp chuỗi.")
    code = _required_text(code, "Mã PO")
    reason = _required_text(reason, "Lý do")
    order = PurchaseOrder.objects.select_for_update(of=("self",)).select_related(
        "supplier", "destination", "created_by"
    ).filter(code__iexact=code).first()
    if order is None:
        raise ValidationError("Không tìm thấy PO.")
    if order.status != PurchaseOrder.Status.DRAFT:
        raise ValidationError("PO không còn chờ duyệt.")
    if order.created_by_id == actor.pk:
        raise PermissionError("Người lập PO không được tự duyệt.")
    for line in order.lines.select_related("price_version"):
        if line.purchase_proposal_id:
            from .counter_demand import require_pos_basis
            require_pos_basis(line.purchase_proposal)
        price = line.price_version
        if price.status != SupplierPriceVersion.Status.APPROVED or price.unit_price != line.unit_price:
            raise ValidationError("Giá nguồn của PO không còn hợp lệ; không thể duyệt PO.")
    order.status = PurchaseOrder.Status.APPROVED
    order.approved_by = actor
    order.approved_at = timezone.now()
    order.save(update_fields=["status", "approved_by", "approved_at"])
    AuditEntry.objects.create(
        actor=actor, action="inventory.po.approved", target_kind="purchase_order",
        target_id=str(order.pk), location=order.destination,
        before_state={"status": PurchaseOrder.Status.DRAFT},
        after_state={"status": order.status, "approved_by": actor.get_username(), "approved_at": order.approved_at.isoformat()}, reason=reason,
    )
    return _order_payload(order)
