"""Multi-sheet Excel (.xlsx with embedded charts & Supplier POs), Vietnamese Unicode PDF,
and two-way Excel imports.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from html import escape
import io
import json
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import DEFAULT_EXCEL_PATH, FONT_BOLD_PATH, FONT_REGULAR_PATH
from ..models import (
    CsvChangeSet,
    DimProduct,
    DimStore,
    FactInventoryDaily,
    FactSalesDaily,
    ReplenishmentProposal,
    SourceKind,
    SyncLog,
)
from .seed_service import rebuild_proposals_anomalies_and_alerts

SIA_FONT = "SIADejaVu"
SIA_FONT_BOLD = "SIADejaVuBold"


def _ensure_pdf_fonts() -> None:
    if SIA_FONT not in pdfmetrics.getRegisteredFontNames() and FONT_REGULAR_PATH.exists():
        pdfmetrics.registerFont(TTFont(SIA_FONT, str(FONT_REGULAR_PATH)))
    if SIA_FONT_BOLD not in pdfmetrics.getRegisteredFontNames() and FONT_BOLD_PATH.exists():
        pdfmetrics.registerFont(TTFont(SIA_FONT_BOLD, str(FONT_BOLD_PATH)))


def _thin_border() -> Border:
    side = Side(border_style="thin", color="CBD5E1")
    return Border(left=side, right=side, top=side, bottom=side)


def _style_header(ws, row_idx: int, max_col: int, bg_hex: str = "1E3A8A") -> None:
    fill = PatternFill(start_color=bg_hex, end_color=bg_hex, fill_type="solid")
    font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
    bdr = _thin_border()
    for col in range(1, max_col + 1):
        c = ws.cell(row=row_idx, column=col)
        c.fill = fill
        c.font = font
        c.border = bdr
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row_idx].height = 24


def _autofit(ws, max_cols: int) -> None:
    for col_idx in range(1, max_cols + 1):
        letter = get_column_letter(col_idx)
        max_len = 12
        for row in ws.iter_rows(min_col=col_idx, max_col=col_idx, max_row=min(80, ws.max_row)):
            v = row[0].value
            if v is not None:
                max_len = max(max_len, min(42, len(str(v)) + 3))
        ws.column_dimensions[letter].width = max_len


def build_export_filename(
    prefix: str,
    *,
    start_date: str | date | None = None,
    end_date: str | date | None = None,
    location: str = "",
    supplier: str = "",
    ext: str = "xlsx",
) -> str:
    def _fmt(d: str | date | None) -> str:
        if not d:
            return ""
        s = d.isoformat() if isinstance(d, date) else str(d)[:10]
        parts = s.split("-")
        return f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else s

    sup = supplier.strip().upper()
    loc = location.strip().upper()
    s_lbl = _fmt(start_date)
    e_lbl = _fmt(end_date)
    sup_part = f"_{sup}" if sup else ""
    loc_part = f"_{loc}" if loc else ""
    date_part = f"_tu_{s_lbl}_den_{e_lbl}" if (s_lbl and e_lbl) else ""
    return f"{prefix}{sup_part}{loc_part}{date_part}.{ext}"


REPORT_DETAIL_LIMIT = 5000


def sale_amounts(qty, price, discount, cost, returned):
    """Prorate the line discount on returned units and round once per line to VND."""
    from decimal import Decimal, ROUND_HALF_UP
    if not all(math.isfinite(v) and v >= 0 for v in (qty, price, discount, cost, returned)) or returned > qty:
        raise ValueError("Số lượng trả phải nằm trong số lượng đã bán.")
    q, p, d, c, r = (Decimal(str(v)) for v in (qty, price, discount, cost, returned))
    if d > q * p:
        raise ValueError("Chiết khấu vượt doanh số.")
    def vnd(value):
        return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return vnd(q * p), vnd((q * p - d) * (q - r) / q) if q else 0, vnd((q - r) * c)


def sales_unit_prices(row: dict[str, Any]) -> tuple[float, float]:
    """Use the same per-unit values for the workbook and online report."""
    qty = float(row.get("quantity_sold") or 0)
    if qty <= 0:
        return 0, 0
    kept = qty if str(row.get("store_code", "")).startswith("POS_") else qty - float(row.get("return_quantity") or 0)
    return float(row.get("gross_revenue") or 0) / qty, float(row.get("cogs") or 0) / kept if kept > 0 else 0


def render_analytics_excel_workbook(
    *,
    period_label: str,
    source_label: str,
    sku_rows: list[dict[str, Any]],
    sales_rows: list[dict[str, Any]],
    inv_rows: list[dict[str, Any]],
) -> bytes:
    wb = Workbook()
    bdr = _thin_border()
    body_font = Font(name="Calibri", size=10, color="0F172A")
    title_font = Font(name="Calibri", size=13.5, bold=True, color="0F172A")

    ws1 = wb.active
    ws1.title = "Tong_Hop_SKU"
    ws1["A1"] = "BÁO CÁO PHÂN TÍCH BÁN HÀNG & TỒN KHO — MartVi Insight"
    ws1["A1"].font = title_font
    ws1["A2"] = f"Kỳ dữ liệu: {period_label}  |  Nguồn: {source_label}"

    h1 = ["Mã SKU", "Tên sản phẩm", "Ngành hàng", "ABC/XYZ", "Số lượng bán", "Doanh thu thuần (VNĐ)", "Lợi nhuận gộp (VNĐ)", "Tồn cuối kỳ", "Giá trị tồn (VNĐ)"]
    for idx, h in enumerate(h1, start=1):
        ws1.cell(row=4, column=idx, value=h)
    _style_header(ws1, 4, len(h1), "312E81")

    r_idx = 5
    for item in sku_rows:
        vals = [
            item.get("sku", ""),
            item.get("product_name", ""),
            item.get("category", ""),
            item.get("abc_xyz", ""),
            round(float(item.get("units_sold") or 0), 0),
            round(float(item.get("net_revenue") or 0), 0),
            round(float(item.get("gross_profit") or 0), 0) if item.get("gross_profit") is not None else 0,
            round(float(item.get("closing_stock") or 0), 0),
            round(float(item.get("inventory_value") or 0), 0) if item.get("inventory_value") is not None else 0,
        ]
        for c_i, val in enumerate(vals, start=1):
            c = ws1.cell(row=r_idx, column=c_i, value=val)
            c.font = body_font
            c.border = bdr
            if c_i >= 5:
                c.number_format = "#,##0"
        r_idx += 1

    if r_idx > 5:
        chart = BarChart()
        chart.type = "col"
        chart.style = 10
        chart.title = "Số lượng Bán ra & Tồn cuối kỳ theo SKU"
        chart.width = 22
        chart.height = 12
        data_ref = Reference(ws1, min_col=5, max_col=5, min_row=4, max_row=min(r_idx - 1, 18))
        cats_ref = Reference(ws1, min_col=1, min_row=5, max_row=min(r_idx - 1, 18))
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        ws1.add_chart(chart, "K4")
    _autofit(ws1, len(h1))

    # Sheet 2: Chi tiết Bán hàng (2-way sync compatible)
    ws2 = wb.create_sheet("Ban_Hang")
    h2 = ["date", "store_code", "sku", "quantity_sold", "unit_price", "discount_amount", "unit_cost", "orders_count", "return_quantity"]
    for idx, h in enumerate(h2, start=1):
        ws2.cell(row=1, column=idx, value=h)
    _style_header(ws2, 1, len(h2), "1E40AF")
    for idx, sr in enumerate(sales_rows[:REPORT_DETAIL_LIMIT], start=2):
        qty = float(sr.get("quantity_sold") or 0)
        u_price, u_cost = sales_unit_prices(sr)
        row_v = [
            sr.get("date"),
            sr.get("store_code"),
            sr.get("sku"),
            qty,
            u_price,
            float(sr.get("discount_amount") or 0),
            u_cost,
            int(sr.get("orders_count") or 0),
            float(sr.get("return_quantity") or 0),
        ]
        for c_i, val in enumerate(row_v, start=1):
            ws2.cell(row=idx, column=c_i, value=val).border = bdr
    _autofit(ws2, len(h2))

    # Sheet 3: Chi tiết Tồn kho (2-way sync compatible)
    ws3 = wb.create_sheet("Ton_Kho")
    h3 = ["date", "location_code", "sku", "opening_stock", "quantity_in", "quantity_out", "closing_stock", "unit_cost", "expiring_soon_qty", "lots", "unit_name"]
    for idx, h in enumerate(h3, start=1):
        ws3.cell(row=1, column=idx, value=h)
    _style_header(ws3, 1, len(h3), "0F766E")
    for idx, ir in enumerate(inv_rows[:REPORT_DETAIL_LIMIT], start=2):
        row_v = [
            ir.get("date"),
            ir.get("location_code"),
            ir.get("sku"),
            float(ir.get("opening_stock") or 0),
            float(ir.get("quantity_in") or 0),
            float(ir.get("quantity_out") or 0),
            float(ir.get("closing_stock") or 0),
            float(ir.get("unit_cost") or 0),
            float(ir.get("expiring_soon_qty") or 0),
            ir.get("lots") or None, ir.get("unit_name") or None,
        ]
        for c_i, val in enumerate(row_v, start=1):
            ws3.cell(row=idx, column=c_i, value=val).border = bdr
    _autofit(ws3, len(h3))

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def render_supplier_po_excel(
    proposals: list[ReplenishmentProposal],
    stores_by_id: dict[int, DimStore],
    products_by_id: dict[int, DimProduct],
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Don_Dat_Hang_NCC"
    bdr = _thin_border()
    ws["A1"] = "ĐƠN ĐẶT HÀNG BỔ SUNG TỒN KHO THEO NHÀ CUNG CẤP — MartVi Insight"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True, color="0F172A")

    headers = [
        "Mã đề xuất", "Nhà cung cấp", "Tên NCC", "Cửa hàng", "Mã SKU", "Tên sản phẩm",
        "Nhóm ABC/XYZ", "Tồn hiện tại", "ROP", "MOQ", "Bội số đóng gói", "SL Chốt đặt",
        "Đơn giá vốn (VNĐ)", "Thành tiền (VNĐ)", "Trạng thái",
    ]
    for idx, h in enumerate(headers, start=1):
        ws.cell(row=3, column=idx, value=h)
    _style_header(ws, 3, len(headers), "312E81")

    for r_i, rp in enumerate(proposals, start=4):
        st = stores_by_id.get(rp.location_id)
        pr = products_by_id.get(rp.product_id)
        vals = [
            rp.proposal_code,
            rp.supplier_code,
            rp.supplier_name,
            st.code if st else "",
            pr.sku if pr else "",
            pr.name if pr else "",
            f"{rp.abc_class}{rp.xyz_class}",
            rp.current_stock,
            rp.rop,
            rp.moq,
            rp.pack_size,
            rp.final_qty,
            rp.unit_cost,
            rp.total_value,
            rp.status,
        ]
        for c_i, val in enumerate(vals, start=1):
            cell = ws.cell(row=r_i, column=c_i, value=val)
            cell.border = bdr
            if c_i in (8, 9, 10, 11, 12, 13, 14):
                cell.number_format = "#,##0"
    _autofit(ws, len(headers))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_pdf_report(
    report_data: dict[str, Any],
    kpis: dict[str, Any],
    sku_rows: list[dict[str, Any]],
) -> bytes:
    _ensure_pdf_fonts()
    font_reg = SIA_FONT if SIA_FONT in pdfmetrics.getRegisteredFontNames() else "Helvetica"
    font_bold = SIA_FONT_BOLD if SIA_FONT_BOLD in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    t_style = ParagraphStyle("T", parent=styles["Heading1"], fontName=font_bold, fontSize=14.5, leading=19, textColor=colors.HexColor("#1E1B4B"), spaceAfter=6)
    m_style = ParagraphStyle("M", parent=styles["Normal"], fontName=font_reg, fontSize=9, leading=13, textColor=colors.HexColor("#475569"), spaceAfter=10)
    h_style = ParagraphStyle("H", parent=styles["Heading2"], fontName=font_bold, fontSize=11, leading=15, textColor=colors.HexColor("#312E81"), spaceBefore=10, spaceAfter=4)
    b_style = ParagraphStyle("B", parent=styles["Normal"], fontName=font_reg, fontSize=9.5, leading=14, textColor=colors.HexColor("#0F172A"), spaceAfter=5)

    def _vnd(v: Any) -> str:
        if v is None:
            return "—"
        return f"{float(v):,.0f} VNĐ".replace(",", ".")

    story = [
        Paragraph(escape(report_data.get("title", "Báo cáo Điều hành MartVi Insight")), t_style),
        Paragraph(escape(report_data.get("disclaimer", "")), m_style),
    ]

    kpi_tbl = Table(
        [
            ["Chỉ số KPI", "Giá trị", "Chỉ số KPI", "Giá trị"],
            ["Doanh thu thuần", _vnd(kpis.get("net_revenue")), "Giá trị tồn cuối kỳ", _vnd(kpis.get("ending_inventory_value"))],
            ["Lợi nhuận gộp", _vnd(kpis.get("gross_profit")), "Số đơn hoàn tất", f"{int(kpis.get('valid_orders') or 0):,}".replace(",", ".")],
            ["Biên lợi nhuận gộp", f"{kpis.get('gross_margin_pct') or 0:.1f}%", "Vòng quay kho", f"{kpis.get('inventory_turnover') or 0:.2f} vòng"],
        ],
        colWidths=[125, 135, 125, 135],
    )
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTNAME", (0, 1), (-1, -1), font_reg),
                ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2FF")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(kpi_tbl)
    story.append(Spacer(1, 8))

    for sec in report_data.get("sections", []):
        story.append(Paragraph(escape(sec.get("heading", "")), h_style))
        story.append(Paragraph(escape(sec.get("body", "")), b_style))

    if sku_rows:
        story.append(Paragraph("Top mặt hàng theo Doanh thu thuần", h_style))
        rows_t = [["Mã SKU", "Tên sản phẩm", "SL bán", "Doanh thu thuần", "Tồn cuối"]]
        for r in sku_rows[:12]:
            rows_t.append(
                [
                    str(r.get("sku", "")),
                    str(r.get("product_name", ""))[:34],
                    str(int(float(r.get("units_sold") or 0))),
                    _vnd(r.get("net_revenue")),
                    str(int(float(r.get("closing_stock") or 0))),
                ]
            )
        st_tbl = Table(rows_t, colWidths=[65, 195, 65, 120, 75])
        st_tbl.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), font_bold),
                    ("FONTNAME", (0, 1), (-1, -1), font_reg),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.3),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(st_tbl)

    doc.build(story)
    return buf.getvalue()


def render_import_template(kind, today):
    wb = Workbook()
    ws = wb.active
    if kind == "sales_xlsx":
        ws.title = "Bán hàng"
        ws.append(["date","store_code","sku","quantity_sold","unit_price","discount_amount","unit_cost","orders_count","return_quantity"])
        ws.append([today,"CH01","SP001",32,36000,0,25500,12,0])
        ws.append([today,"CH02","SP002",45,42000,15000,28000,18,0])
    else:
        ws.title = "Tồn kho"
        ws.append(["date","location_code","sku","opening_stock","quantity_in","quantity_out","closing_stock","unit_cost","expiring_soon_qty","lots","unit_name"])
        ws.append([today,"CH01","SP001",150,48,32,166,25500,0,"","túi"])
        ws.append([today,"CH01","SP002",75,0,30,45,28000,0,"",""])
    ws.freeze_panes = "A2"
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F766E")
        ws.column_dimensions[cell.column_letter].width = max(16,len(cell.value)+6)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _parse_iso_date(raw: Any) -> date | None:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    s = str(raw or "").strip()[:10]
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_lots(raw: str, balance: float):
    """Validate the full snapshot and return lots in earliest-expiry order."""
    import re
    if not raw:
        return []
    lots = []
    seen = set()
    for entry in raw.split("|"):
        code, expiry, count = [v.strip() for v in entry.split(":")]
        quantity = float(count)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,47}", code) or code.casefold() in seen:
            raise ValueError("Mã lô không hợp lệ hoặc trùng.")
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError("Số lượng lô phải dương.")
        seen.add(code.casefold())
        lots.append((date.fromisoformat(expiry), code, quantity))
    if not math.isclose(sum(x[2] for x in lots), balance, abs_tol=1e-6, rel_tol=0):
        raise ValueError("Tổng các lô khác tồn cuối.")
    return sorted(lots)


def _import_rows(
    db: Session,
    *,
    mode: str,
    rows: list[dict[str, str]],
    actor_username: str,
    source_kind: str = SourceKind.CSV_IMPORT,
    preview: bool = False,
) -> dict[str, Any]:
    seen = set()
    updated = 0
    changes = []
    fields = ("orders_count", "quantity_sold", "gross_revenue", "discount_amount", "net_revenue", "cogs", "return_quantity") if mode == "csv_sales" else ("opening_stock", "quantity_in", "quantity_out", "closing_stock", "unit_cost", "inventory_value", "expiring_soon_qty", "in_transit_qty", "lots", "unit_name")
    def capture(record):
        return {field: getattr(record, field) for field in fields}
    stores = {s.code.upper(): s for s in db.scalars(select(DimStore))}
    products = {p.sku.upper(): p for p in db.scalars(select(DimProduct))}

    upserted = 0
    rejected = 0
    notes: list[str] = []

    for idx, row in enumerate(rows, start=2):
        norm = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        d_val = _parse_iso_date(norm.get("date") or norm.get("sale_date") or norm.get("snapshot_date") or norm.get("ngay"))
        st_code = (norm.get("store_code") or norm.get("location_code") or norm.get("ma_cua_hang") or "").upper()
        sku_code = (norm.get("sku") or norm.get("ma_sp") or norm.get("ma_san_pham") or "").upper()

        if not d_val or st_code not in stores or sku_code not in products:
            rejected += 1
            notes.append(f"Dòng {idx}: Ngày, mã cửa hàng ({st_code}) hoặc SKU ({sku_code}) không hợp lệ.")
            continue

        key = (d_val, st_code, sku_code)
        if key in seen:
            rejected += 1
            notes.append(f"Dòng {idx}: trùng ngày, cửa hàng và mã hàng.")
            continue
        seen.add(key)
        st = stores[st_code]
        pr = products[sku_code]
        try:
            if mode == "csv_sales":
                qty = float(norm.get("quantity_sold") or norm.get("so_luong") or 0)
                u_price = float(norm.get("unit_price") or norm.get("don_gia") or pr.default_unit_price)
                disc = float(norm.get("discount_amount") or norm.get("chiet_khau") or 0)
                u_cost = float(norm.get("unit_cost") or norm.get("gia_von") or pr.default_unit_cost)
                raw_orders = norm.get("orders_count") or norm.get("so_don")
                order_value = float(raw_orders or 0)
                if not order_value.is_integer() or not 0 <= order_value <= 2147483647 or (qty > 0 and not raw_orders):
                    rejected += 1
                    notes.append(f"Dòng {idx}: Cần số đơn thực tế (orders_count) là số nguyên không âm. Không tự ước lượng theo số lượng bán.")
                    continue
                ords = int(order_value)
                if not (norm.get("quantity_sold") or norm.get("so_luong")) or not all(math.isfinite(v) and v >= 0 for v in (qty,u_price,disc,u_cost,ords,qty*u_price,qty*u_cost)) or disc > qty*u_price:
                    raise ValueError("Số âm")
                returned = float(norm.get("return_quantity") or norm.get("so_luong_tra") or 0)
                gross, net, cogs = sale_amounts(qty, u_price, disc, u_cost, returned)

                existing = db.scalar(
                    select(FactSalesDaily).where(
                        FactSalesDaily.date == d_val,
                        FactSalesDaily.location_id == st.id,
                        FactSalesDaily.product_id == pr.id,
                        FactSalesDaily.source_kind == source_kind,
                    )
                )
                before = capture(existing) if existing else None
                if existing:
                    updated += 1
                    existing.orders_count = ords
                    existing.return_quantity = returned
                    existing.quantity_sold = qty
                    existing.gross_revenue = gross
                    existing.discount_amount = disc
                    existing.net_revenue = net
                    existing.cogs = cogs
                else:
                    db.add(
                        created_record := FactSalesDaily(
                            date=d_val,
                            location_id=st.id,
                            product_id=pr.id,
                            source_kind=source_kind,
                            orders_count=ords,
                            quantity_sold=qty,
                            return_quantity=returned,
                            gross_revenue=gross,
                            discount_amount=disc,
                            net_revenue=net,
                            cogs=cogs,
                        )
                    )
                changes.append((existing if existing else created_record, before))
                upserted += 1
            else:
                op_s = float(norm.get("opening_stock") or norm.get("ton_dau") or 0)
                q_in = float(norm.get("quantity_in") or norm.get("sl_nhap") or 0)
                q_out = float(norm.get("quantity_out") or norm.get("sl_xuat") or 0)
                cl_s = float(norm.get("closing_stock") or norm.get("ton_cuoi") or max(0.0, op_s + q_in - q_out))
                u_cost = float(norm.get("unit_cost") or norm.get("gia_von") or pr.default_unit_cost)
                exp_q = float(norm.get("expiring_soon_qty") or 0)
                if not any(norm.get(k) for k in ("closing_stock","ton_cuoi","opening_stock","ton_dau")) or not all(math.isfinite(v) and v >= 0 for v in (op_s,q_in,q_out,cl_s,u_cost,exp_q,cl_s*u_cost)) or exp_q > cl_s:
                    raise ValueError("Tồn âm")

                existing = db.scalar(
                    select(FactInventoryDaily).where(
                        FactInventoryDaily.date == d_val,
                        FactInventoryDaily.location_id == st.id,
                        FactInventoryDaily.product_id == pr.id,
                        FactInventoryDaily.source_kind == source_kind,
                    )
                )
                raw_lots = norm.get("lots", existing.lots if existing else "") or ""
                unit = norm.get("unit_name", existing.unit_name if existing else "") or ""
                try:
                    if len(unit) > 32 or (unit and not unit[0].isalnum()):
                        raise ValueError()
                    parsed = parse_lots(raw_lots, cl_s)
                except (ValueError, OverflowError):
                    rejected += 1
                    notes.append(f"Dòng {idx}: Kiểm tra đơn vị, mã lô, hạn dùng và tổng số lượng lô bằng tồn cuối.")
                    continue
                if parsed:
                    exp_q = sum(qty for expiry, _, qty in parsed if 0 <= (expiry - d_val).days <= 30)
                before = capture(existing) if existing else None
                if existing:
                    updated += 1
                    existing.opening_stock = op_s
                    existing.quantity_in = q_in
                    existing.quantity_out = q_out
                    existing.closing_stock = cl_s
                    existing.unit_cost = u_cost
                    existing.inventory_value = round(cl_s * u_cost, 0)
                    existing.lots, existing.unit_name = raw_lots, unit
                    existing.expiring_soon_qty = exp_q
                else:
                    db.add(
                        created_record := FactInventoryDaily(
                            date=d_val,
                            location_id=st.id,
                            product_id=pr.id,
                            source_kind=source_kind,
                            opening_stock=op_s,
                            quantity_in=q_in,
                            quantity_out=q_out,
                            closing_stock=cl_s,
                            unit_cost=u_cost,
                            inventory_value=round(cl_s * u_cost, 0),
                            expiring_soon_qty=exp_q, lots=raw_lots, unit_name=unit,
                        )
                    )
                changes.append((existing if existing else created_record, before))
                upserted += 1
        except (ValueError, OverflowError):
            rejected += 1
            notes.append(f"Dòng {idx}: Giá trị số không hợp lệ hoặc bị âm.")

    if preview or rejected or not upserted:
        examples = []
        for record, old in changes:
            if old is None:
                continue
            values = capture(record)
            changed = [f"{key}: {old[key]} → {value}" for key,value in values.items() if old[key] != value]
            if changed:
                examples.append(f"{record.date} {next(st.code for st in stores.values() if st.id==record.location_id)} {next(p.sku for p in products.values() if p.id==record.product_id)} · " + ", ".join(changed)[:160])
            if len(examples) == 5:
                break
        db.rollback()
        return {"examples":examples, "created": upserted-updated, "updated": updated, "records_rejected": rejected, "notes": notes, "records_upserted": 0}
    db.flush()
    snapshots = [{"id": row.id, "date": row.date.isoformat(), "store": row.location_id, "product": row.product_id,
                  "before": before, "after": capture(row)} for row, before in changes]
    if upserted > 0:
        rebuild_proposals_anomalies_and_alerts(db, source_kind=source_kind, actor_username=actor_username, commit=False)

    db.add(
        log := SyncLog(
            source_name=mode,
            source_kind=source_kind,
            actor_username=actor_username,
            records_upserted=upserted,
            records_rejected=rejected,
            status="COMPLETED" if rejected == 0 else "PARTIAL",
            notes_json=json.dumps(notes or [f"Nạp thành công {upserted} bản ghi ({mode})."], ensure_ascii=False),
        )
    )
    db.flush()
    db.add(CsvChangeSet(log_id=log.id, changes=json.dumps(snapshots)))
    db.flush()
    return {"records_upserted": upserted, "records_rejected": rejected, "notes": notes}


def import_excel_workbook_bytes(
    db: Session, xlsx_bytes: bytes, *, actor_username: str, source_name: str = "excel_upload", preview: bool = False
) -> dict[str, Any]:
    from fastapi import HTTPException
    try:
        wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    except Exception as exc:
        raise HTTPException(400, "Không đọc được tệp Excel. Hãy kiểm tra định dạng .xlsx.") from exc
    groups = {"csv_sales": [], "csv_inventory": []}
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        headers = [str(c or "").strip().lower() for c in next(rows, ())]
        if "quantity_sold" in headers or "so_luong" in headers:
            mode = "csv_sales"
        elif "closing_stock" in headers or "ton_cuoi" in headers:
            mode = "csv_inventory"
        else:
            continue
        if len(set(headers)) != len(headers) or "" in headers:
            raise HTTPException(400, "Tiêu đề cột bị trống hoặc trùng trong trang " + ws.title)
        for values in rows:
            if any(v is not None and v != "" for v in values):
                groups[mode].append(dict(zip(headers, ("" if v is None else str(v) for v in values))))
    if not any(groups.values()):
        raise HTTPException(400, "Không có dữ liệu. Vui lòng dùng mẫu Excel bán hàng hoặc tồn kho.")
    results = [_import_rows(db, mode=k, rows=v, actor_username=actor_username, preview=True)
               for k,v in groups.items() if v]
    summary = {key: sum(x[key] for x in results) for key in ("created","updated","records_rejected")}
    summary.update({key: [line for x in results for line in x[key]][:5] for key in ("notes","examples")})
    if preview:
        return summary
    if summary["records_rejected"]:
        raise HTTPException(400, "Chưa ghi dữ liệu. " + " ".join(summary["notes"][:3]))
    for mode, rows in groups.items():
        if rows:
            result = _import_rows(db, mode=mode, rows=rows, actor_username=actor_username)
            if result["records_rejected"]:
                raise HTTPException(400, "Không thể nạp dữ liệu. Vui lòng kiểm tra lại tệp.")
    sales_rows, inv_rows = map(len, groups.values())
    rejected = 0

    db.add(
        SyncLog(
            source_name=source_name,
            source_kind=SourceKind.CSV_IMPORT,
            actor_username=actor_username,
            records_upserted=sales_rows + inv_rows,
            records_rejected=rejected,
            status="COMPLETED" if rejected == 0 else "PARTIAL",
            notes_json=json.dumps(
                [f"Đồng bộ Excel: {sales_rows} dòng bán hàng, {inv_rows} dòng tồn kho."], ensure_ascii=False
            ),
        )
    )
    db.commit()
    return {"sales_rows": sales_rows, "inventory_rows": inv_rows, "records_rejected": rejected}


def safe_write_project_excel(xlsx_bytes: bytes) -> Path:
    DEFAULT_EXCEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        DEFAULT_EXCEL_PATH.write_bytes(xlsx_bytes)
        return DEFAULT_EXCEL_PATH
    except PermissionError:
        alt = DEFAULT_EXCEL_PATH.with_name("SIA_Lite_Du_Lieu_Cap_Nhat.xlsx")
        alt.write_bytes(xlsx_bytes)
        return alt
