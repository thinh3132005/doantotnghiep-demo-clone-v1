"""Post supplier deliveries into quarantine; QC release is a separate workflow."""

from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils.dateparse import parse_date

from access_audit.models import AuditEntry, StaffProfile
from access_audit.policy import has_action_at_location
from sales.quantities import validate_sku_quantity

from .ledger import apply_stock_change
from .models import (
    PurchaseOrder, PurchaseOrderLine, PurchaseReceipt, PurchaseReceiptLine, QCDiscrepancy, StockLocation,
    StockLot,
)


RECEIVE_ACTION = "inventory.receive"
ZERO = Decimal("0")


def can_receive_at(user, location):
    return has_action_at_location(user, StaffProfile.POINT_OPERATIONS, RECEIVE_ACTION, location)


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 128:
        raise ValidationError(f"{label} không hợp lệ.")
    return value.strip()


def _quantity(value, product, label):
    if not isinstance(value, str):
        raise ValidationError(f"{label} phải là chuỗi thập phân theo đơn vị cơ sở.")
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise ValidationError(f"{label} không hợp lệ.") from error
    if not result.is_finite() or result < ZERO:
        raise ValidationError(f"{label} không hợp lệ.")
    if result == ZERO and result.as_tuple().exponent < -6:
        raise ValidationError(f"{label} không khớp độ chính xác của đơn vị cơ sở.")
    if result:
        validate_sku_quantity(product, result)
    return result


def _receipt_payload(receipt):
    return {
        "code": receipt.code,
        "po_code": receipt.order.code,
        "supplier_code": receipt.order.supplier.code,
        "destination_code": receipt.order.destination.code,
        "supplier_document_number": receipt.supplier_document_number,
        "supplier_document_date": receipt.supplier_document_date.isoformat(),
        "received_by": receipt.received_by.get_username(),
        "received_at": receipt.received_at.isoformat(),
        "lines": [
            {
                "sku": line.order_line.product.sku,
                "document_quantity": f"{line.document_quantity:.6f}",
                "received_quantity": f"{line.received_quantity:.6f}",
                "discrepancy": f"{line.discrepancy:.6f}",
                "lot_id": line.lot_id,
                "supplier_lot_code": line.original_supplier_lot_code,
                "expires_on": line.original_expires_on.isoformat() if line.original_expires_on else None,
            }
            for line in receipt.lines.select_related("order_line__product", "lot").order_by("id")
        ],
    }


def _order_receiving_payload(order):
    received = {
        row["order_line_id"]: row["total"] or ZERO
        for row in PurchaseReceiptLine.objects.filter(receipt__order=order)
        .values("order_line_id").annotate(total=Sum("received_quantity"))
    }
    return {
        "code": order.code,
        "supplier_code": order.supplier.code,
        "supplier_name": order.supplier.name,
        "destination_code": order.destination.code,
        "lines": [
            {
                "sku": line.product.sku,
                "product_name": line.product.name,
                "unit": line.product.base_unit.name,
                "ordered_quantity": f"{line.quantity:.6f}",
                "received_quantity": f"{received.get(line.pk, ZERO):.6f}",
                "remaining_quantity": f"{line.quantity - received.get(line.pk, ZERO):.6f}",
            }
            for line in order.lines.select_related("product", "product__base_unit").order_by("id")
        ],
    }


def read_incoming_quantity(*, location, sku):
    """Approved PO quantity still due at the central location, outside stock positions."""
    if not location.is_central:
        return ZERO
    ordered = PurchaseOrderLine.objects.filter(
        order__destination=location, order__status=PurchaseOrder.Status.APPROVED,
        product__sku__iexact=sku,
    ).aggregate(total=Sum("quantity"))["total"] or ZERO
    received = PurchaseReceiptLine.objects.filter(
        receipt__order__destination=location,
        receipt__order__status=PurchaseOrder.Status.APPROVED,
        order_line__product__sku__iexact=sku,
    ).aggregate(total=Sum("received_quantity"))["total"] or ZERO
    return ordered - received


@transaction.atomic
def post_purchase_receipt(*, actor, code, po_code, supplier_code,
                          supplier_document_number, supplier_document_date, lines):
    code = _text(code, "Mã phiếu nhận")
    po_code = _text(po_code, "Mã PO")
    supplier_code = _text(supplier_code, "Mã nhà cung cấp")
    document_number = _text(supplier_document_number, "Số chứng từ giao hàng")
    if not isinstance(supplier_document_date, str):
        raise ValidationError("Ngày giao trên chứng từ không hợp lệ.")
    document_date = parse_date(supplier_document_date)
    if document_date is None:
        raise ValidationError("Ngày giao trên chứng từ không hợp lệ.")
    if not isinstance(lines, list) or not lines:
        raise ValidationError("Phiếu nhận cần ít nhất một dòng chứng từ.")
    central = StockLocation.objects.filter(is_central=True).first()
    if central is None:
        raise ValidationError("Chưa cấu hình kho trung tâm.")
    if not can_receive_at(actor, central):
        raise PermissionError("Không có quyền nhận hàng tại kho trung tâm.")
    order = PurchaseOrder.objects.select_for_update().select_related(
        "supplier", "destination"
    ).filter(code__iexact=po_code).first()
    if order is None:
        raise ValidationError("Không tìm thấy PO.")
    if order.status != PurchaseOrder.Status.APPROVED or not order.destination.is_central:
        raise ValidationError("Chỉ nhận hàng theo PO đã duyệt tại kho trung tâm.")
    if order.supplier.code.casefold() != supplier_code.casefold():
        raise ValidationError("Nhà cung cấp trên chứng từ không khớp PO.")
    if PurchaseReceipt.objects.filter(code__iexact=code).exists():
        raise ValidationError("Mã phiếu nhận đã tồn tại; không ghi nhận hai lần.")

    po_lines = {line.product.sku.casefold(): line for line in order.lines.select_related("product")}
    prior = {
        row["order_line_id"]: row["total"] or ZERO
        for row in PurchaseReceiptLine.objects.filter(receipt__order=order)
        .values("order_line_id").annotate(total=Sum("received_quantity"))
    }
    validated = []
    received_in_receipt = {}
    for raw in lines:
        if not isinstance(raw, dict):
            raise ValidationError("Dòng chứng từ không hợp lệ.")
        sku = _text(raw.get("sku"), "SKU")
        po_line = po_lines.get(sku.casefold())
        if po_line is None:
            raise ValidationError("SKU không thuộc PO.")
        document_quantity = _quantity(raw.get("document_quantity"), po_line.product, "Lượng chứng từ")
        received_quantity = _quantity(raw.get("received_quantity"), po_line.product, "Lượng thực nhận")
        received_total = received_in_receipt.get(po_line.pk, ZERO) + received_quantity
        if prior.get(po_line.pk, ZERO) + received_total > po_line.quantity:
            raise ValidationError("Lượng thực nhận vượt phần PO còn lại.")
        received_in_receipt[po_line.pk] = received_total
        lot_code = raw.get("supplier_lot_code", "")
        if not isinstance(lot_code, str) or len(lot_code.strip()) > 128:
            raise ValidationError("Mã lô nhà cung cấp không hợp lệ.")
        expiry = raw.get("expires_on")
        if expiry in (None, ""):
            expiry = None
        elif isinstance(expiry, str):
            expiry = parse_date(expiry)
            if expiry is None:
                raise ValidationError("Ngày hết hạn không hợp lệ.")
        else:
            raise ValidationError("Ngày hết hạn không hợp lệ.")
        if received_quantity == ZERO and (lot_code.strip() or expiry):
            raise ValidationError("Dòng không thực nhận không được ghi mã lô hoặc hạn dùng.")
        validated.append((po_line, document_quantity, received_quantity, lot_code.strip(), expiry))

    try:
        receipt = PurchaseReceipt.objects.create(
            code=code, order=order, supplier_document_number=document_number,
            supplier_document_date=document_date, received_by=actor,
        )
        for index, (po_line, document_quantity, received_quantity, lot_code, expiry) in enumerate(validated, start=1):
            lot = None
            if received_quantity:
                lot = StockLot.objects.create(
                    product=po_line.product,
                    receipt_line_ref=f"purchase-receipt:{receipt.pk}:{index}",
                    supplier_lot_code=lot_code, expires_on=expiry,
                )
            receipt_line = PurchaseReceiptLine.objects.create(
                receipt=receipt, order_line=po_line, document_quantity=document_quantity,
                received_quantity=received_quantity, lot=lot,
                original_supplier_lot_code=lot_code, original_expires_on=expiry,
            )
            difference = received_quantity - document_quantity
            if difference:
                discrepancy = QCDiscrepancy.objects.create(
                    order=order, receipt=receipt, lot=lot,
                    kind=QCDiscrepancy.Kind.EXCESS if difference > ZERO else QCDiscrepancy.Kind.SHORTAGE,
                    observed_sku=po_line.product.sku, quantity=abs(difference),
                    quantity_unit=po_line.product.base_unit.code,
                    holding_location=order.destination.code,
                    description=f"Chênh lệch lượng chứng từ và thực nhận tại dòng phiếu #{receipt_line.pk}.",
                    recorded_by=actor,
                )
                AuditEntry.objects.create(
                    actor=actor, action="inventory.qc.discrepancy.recorded",
                    target_kind="QCDiscrepancy", target_id=str(discrepancy.pk),
                    location=order.destination, before_state={},
                    after_state={"receipt_code": receipt.code, "lot_id": lot.pk if lot else None,
                                 "kind": discrepancy.kind, "quantity": str(discrepancy.quantity),
                                 "holding_location": discrepancy.holding_location},
                    reason=discrepancy.description,
                )
            if lot is not None:
                apply_stock_change(
                    location=order.destination, lot=lot,
                    physical_delta=received_quantity, quarantined_delta=received_quantity,
                    actor=actor, reason="Nhận hàng cách ly chờ QC",
                    reference=receipt.code,
                )
    except IntegrityError as error:
        raise ValidationError("Phiếu nhận không thể ghi; kiểm tra mã phiếu và dữ liệu.") from error
    AuditEntry.objects.create(
        actor=actor, action="inventory.purchase_receipt.posted",
        target_kind="purchase_receipt", target_id=str(receipt.pk),
        location=order.destination, before_state={},
        after_state={
            "code": receipt.code, "po_code": order.code,
            "supplier_document_number": document_number,
            "supplier_document_date": document_date.isoformat(),
            "lines": [
                {"sku": line.product.sku, "document_quantity": str(document_qty),
                 "received_quantity": str(received_qty), "discrepancy": str(received_qty - document_qty)}
                for line, document_qty, received_qty, _, _ in validated
            ],
        },
        reason="Nhận hàng theo chứng từ nhà cung cấp; toàn bộ hàng thực nhận chờ QC.",
    )
    return _receipt_payload(receipt)


def transfer_incoming_quantity(*, location, sku):
    """Only shipped, unreceived quantities. Does not change the PO incoming contract."""
    from .models import TransferAllocation
    return sum((row.quantity - row.received - row.closed_shortage for row in TransferAllocation.objects.filter(
        line__transfer__destination=location, line__transfer__status__in=['IN_TRANSIT','PARTIAL','REVIEW'], line__product__sku__iexact=sku)), Decimal('0'))
