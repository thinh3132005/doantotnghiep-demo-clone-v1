"""Approved purchase order PDF rendering from immutable order price snapshots."""

from decimal import Decimal
from html import escape
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


REGULAR_FONT = "WarehouseDejaVu"
BOLD_FONT = "WarehouseDejaVuBold"


def _register_fonts():
    regular_path = Path(settings.PO_PDF_FONT_PATH)
    bold_path = Path(settings.PO_PDF_FONT_BOLD_PATH)
    if not regular_path.is_file() or not bold_path.is_file():
        raise ValidationError("Thiếu font Unicode cho PDF; kiểm tra PO_PDF_FONT_PATH và PO_PDF_FONT_BOLD_PATH.")
    if REGULAR_FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(REGULAR_FONT, str(regular_path)))
    if BOLD_FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(BOLD_FONT, str(bold_path)))
    pdfmetrics.registerFontFamily(
        REGULAR_FONT, normal=REGULAR_FONT, bold=BOLD_FONT, italic=REGULAR_FONT, boldItalic=BOLD_FONT
    )


def _safe(value):
    return escape(str(value or "")).replace("\n", "<br/>")


def _money(value):
    amount = Decimal(value)
    raw = format(amount, "f")
    whole, dot, fraction = raw.partition(".")
    grouped = f"{int(whole):,}".replace(",", ".")
    fraction = fraction.rstrip("0")
    return f"{grouped},{fraction} ₫" if dot and fraction else f"{grouped} ₫"


def _local_datetime(value):
    if value is None:
        return "—"
    return timezone.localtime(value).strftime("%d/%m/%Y %H:%M")


def render_purchase_order_pdf(order):
    """Return a PDF for an approved PO, never re-resolving its prices."""
    if order.status != order.Status.APPROVED or not order.approved_at:
        raise ValidationError("Chỉ PO đã duyệt mới có thể xuất PDF.")
    company_name = settings.PO_BUYER_NAME
    company_address = settings.PO_BUYER_ADDRESS
    if not company_name or not company_address:
        raise ValidationError("Cần cấu hình PO_BUYER_NAME và PO_BUYER_ADDRESS trước khi tạo PDF.")
    destination_address = order.destination.address.strip() or settings.PO_DESTINATION_ADDRESS
    if not destination_address:
        raise ValidationError("Cần cấu hình địa chỉ kho trung tâm nhận hàng trước khi tạo PDF.")

    _register_fonts()
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4), rightMargin=28, leftMargin=28, topMargin=28, bottomMargin=28,
        title=f"Đơn đặt hàng {order.code}", author=company_name,
    )
    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "WarehouseTitle", parent=base["Title"], fontName=BOLD_FONT, fontSize=17, leading=22,
        textColor=colors.HexColor("#173a2c"), alignment=1, spaceAfter=12,
    )
    heading_style = ParagraphStyle(
        "WarehouseHeading", parent=base["Heading2"], fontName=BOLD_FONT, fontSize=10, leading=14,
        textColor=colors.HexColor("#173a2c"), spaceBefore=7, spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "WarehouseBody", parent=base["BodyText"], fontName=REGULAR_FONT, fontSize=8, leading=11,
    )
    small_style = ParagraphStyle(
        "WarehouseSmall", parent=body_style, fontSize=7, leading=9,
    )
    story = [Paragraph("ĐƠN ĐẶT HÀNG", title_style), Paragraph(f"Mã PO: {_safe(order.code)}", heading_style)]
    company_rows = [
        [Paragraph(f"<b>{_safe(company_name)}</b>", body_style), Paragraph("NHÀ CUNG CẤP", heading_style)],
        [Paragraph(_safe(company_address), body_style), Paragraph(f"<b>{_safe(order.supplier.name)}</b> · {_safe(order.supplier.code)}", body_style)],
        [Paragraph(
            "<br/>".join(filter(None, [
                f"MST: {_safe(settings.PO_BUYER_TAX_CODE)}" if settings.PO_BUYER_TAX_CODE else "",
                f"Điện thoại: {_safe(settings.PO_BUYER_PHONE)}" if settings.PO_BUYER_PHONE else "",
                f"Email: {_safe(settings.PO_BUYER_EMAIL)}" if settings.PO_BUYER_EMAIL else "",
            ])) or " ", body_style),
            Paragraph("<br/>".join(filter(None, [
                f"Liên hệ: {_safe(order.supplier.contact_name)}" if order.supplier.contact_name else "",
                f"Email: {_safe(order.supplier.email)}" if order.supplier.email else "",
                f"Điện thoại: {_safe(order.supplier.phone)}" if order.supplier.phone else "",
                f"Địa chỉ: {_safe(order.supplier.address)}" if order.supplier.address else "",
            ])) or " ", body_style)],
    ]
    parties = Table(company_rows, colWidths=[doc.width * 0.5, doc.width * 0.5])
    parties.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f8f5")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#dce7df")),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dce7df")),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([parties, Spacer(1, 8)])

    order_info = [
        ["Ngày lập", _local_datetime(order.created_at), "Ngày duyệt", _local_datetime(order.approved_at)],
        ["Kho nhận", f"{order.destination.code} · {order.destination.name}", "Địa chỉ kho", destination_address],
        ["Ngày giao yêu cầu", order.requested_delivery_date.strftime("%d/%m/%Y") if order.requested_delivery_date else "—", "Ghi chú", order.notes or "—"],
    ]
    info = Table(
        [[
            Paragraph(f"<b>{_safe(row[0])}</b>", small_style),
            Paragraph(_safe(row[1]), small_style),
            Paragraph(f"<b>{_safe(row[2])}</b>", small_style),
            Paragraph(_safe(row[3]), small_style),
        ] for row in order_info],
        colWidths=[doc.width * 0.14, doc.width * 0.36, doc.width * 0.14, doc.width * 0.36],
    )
    info.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.45, colors.HexColor("#dce7df")),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dce7df")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([Paragraph("THÔNG TIN ĐƠN", heading_style), info, Spacer(1, 8)])

    header_style = ParagraphStyle(
        "WarehouseTableHeader", parent=small_style, fontName=BOLD_FONT, textColor=colors.white,
    )
    cell_style = ParagraphStyle("WarehouseCell", parent=small_style, wordWrap="CJK")
    table_data = [[Paragraph(label, header_style) for label in (
        "SKU", "Sản phẩm", "Đơn vị", "Số lượng", "Đơn giá", "Thành tiền"
    )]]
    total = Decimal("0")
    for line in order.lines.select_related("product", "product__base_unit").order_by("id"):
        line_total = line.quantity * line.unit_price
        total += line_total
        table_data.append([
            Paragraph(_safe(line.product.sku), cell_style),
            Paragraph(_safe(line.product.name), cell_style),
            Paragraph(_safe(line.product.base_unit.name), cell_style),
            Paragraph(_safe(f"{line.quantity:.6f}"), cell_style),
            Paragraph(_safe(_money(line.unit_price)), cell_style),
            Paragraph(_safe(_money(line_total)), cell_style),
        ])
    lines_table = Table(table_data, colWidths=[doc.width * share for share in (0.13, 0.28, 0.11, 0.12, 0.17, 0.19)], repeatRows=1)
    lines_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#197451")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dce7df")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7faf8")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    total_table = Table([[Paragraph("TỔNG GIÁ TRỊ PO", heading_style), Paragraph(f"<b>{_safe(_money(total))}</b>", heading_style)]], colWidths=[doc.width * 0.7, doc.width * 0.3])
    total_table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, 0), "RIGHT"), ("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.HexColor("#197451")),
    ]))
    story.extend([Paragraph("DANH SÁCH HÀNG HÓA", heading_style), lines_table, Spacer(1, 5), total_table])
    doc.build(story)
    return buffer.getvalue()
