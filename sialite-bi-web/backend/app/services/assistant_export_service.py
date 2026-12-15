"""Excel downloads from saved, authorized assistant results; never executes SQL."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
import json
import math
import re
import textwrap
import unicodedata
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.properties import CalcProperties

LABELS = {
    "date": "Ngày", "period": "Kỳ dữ liệu", "store_code": "Mã cửa hàng",
    "location_code": "Mã cửa hàng", "store_name": "Tên cửa hàng",
    "location_name": "Tên cửa hàng", "sku": "Mã SKU", "product_name": "Tên sản phẩm",
    "category_name": "Ngành hàng", "category": "Ngành hàng", "supplier_code": "Mã nhà cung cấp",
    "supplier_name": "Nhà cung cấp", "net_revenue": "Doanh thu thuần (VNĐ)",
    "gross_profit": "Lợi nhuận gộp (VNĐ)", "cogs": "Giá vốn (VNĐ)",
    "current_net_revenue": "Doanh thu kỳ này (VNĐ)", "yoy_net_revenue": "Doanh thu cùng kỳ (VNĐ)",
    "gross_margin_pct": "Biên lợi nhuận (%)", "quantity_sold": "Số lượng bán",
    "units_sold": "Số lượng bán", "orders_count": "Số đơn hàng", "closing_stock": "Tồn cuối kỳ",
    "current_stock": "Tồn hiện tại", "inventory_value": "Giá trị tồn kho (VNĐ)",
    "in_transit_qty": "Hàng đang về", "safety_stock": "Tồn an toàn", "rop": "Điểm đặt lại",
    "final_qty": "Số lượng đặt hàng", "suggested_qty": "Số lượng đề xuất",
    "total_value": "Thành tiền (VNĐ)", "status": "Trạng thái", "urgency": "Mức khẩn cấp",
    "count": "Số lượng bản ghi", "sku_count": "Số mặt hàng", "row_count": "Số dòng",
}


def _write(ws, row: int, col: int, value: Any):
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, float) and not math.isfinite(value):
        value = None
    if isinstance(value, str):
        value = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", "", value)
    cell = ws.cell(row, col, value)
    # Strings stay literal, including user input beginning with '=' or Excel error tokens.
    if isinstance(value, str):
        cell.data_type = "s"
    cell.font = Font(name="Helvetica Neue", size=10, color="172B4D")
    cell.alignment = Alignment(vertical="center", horizontal="right" if isinstance(value, (int, float)) and not isinstance(value, bool) else "left", wrap_text=True)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        cell.number_format = '#,##0;(#,##0);"-"' if isinstance(value, int) or value.is_integer() else '#,##0.00;(#,##0.00);"-"'
    return cell


def _sheet(wb, name: str, title: str, widths: list[int]):
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 2
    for col, width in enumerate(widths, 2):
        ws.column_dimensions[get_column_letter(col)].width = width
    last = len(widths) + 1
    for col in range(2, last + 1):
        cell = _write(ws, 2, col, title if col == 2 else None)
        cell.border = Border(bottom=Side(style="thin", color="94A3B8"))
        cell.font = Font(name="Helvetica Neue", size=14, bold=True, color="172B4D")
    if last > 2:
        ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=last)
    ws.row_dimensions[2].height = max(24, 20 * len(textwrap.wrap(title, max(12, sum(widths) - 4))))
    _write(ws, 3, 2, name)
    ws.freeze_panes = "C7" if name == "Dữ liệu" else "C5"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    return ws


def render_assistant_excel(payload: dict[str, Any], *, username: str, created_at: datetime) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    wb.calculation = CalcProperties(calcMode="autoNoTable", iterate=True, iterateCount=100, iterateDelta=0.001)
    rows = payload.get("rows") or []
    qa = _sheet(wb, "Hỏi đáp", "Kết quả hỏi đáp — MartVi Insight", [24, 100])
    fields = [
        ("Người hỏi", username), ("Thời điểm hỏi (UTC+7)", created_at.replace(tzinfo=None)),
        ("Câu hỏi", payload["question"]), ("Câu trả lời AI", payload["answer"]),
        ("Số dòng dữ liệu", len(rows)),
        ("Điều kiện tra cứu", "\n".join(f"{str(key).replace('_', ' ').capitalize()}: {value}" for key, value in (payload.get("understood") or {}).items())),
        ("Ghi chú", "Số liệu được lưu tại thời điểm AI trả lời. Xem bảng số liệu liên quan tại trang Dữ liệu."),
    ]
    for row_num, (label, value) in enumerate(fields, 5):
        label_cell = _write(qa, row_num, 2, label)
        label_cell.font = Font(name="Helvetica Neue", size=10, bold=True, color="172B4D")
        cell = _write(qa, row_num, 3, value)
        if isinstance(value, datetime):
            cell.number_format = "dd/mm/yyyy hh:mm"
        lines = sum(max(1, len(textwrap.wrap(line, 96))) for line in str(value).splitlines())
        qa.row_dimensions[row_num].height = max(14, lines * 14)
    qa.print_area = "B2:C11"
    columns = list(dict.fromkeys(key for row in rows for key in row))
    widths = [min(44, max(20, len(LABELS.get(key, key)) + 2, max((len(str(row.get(key) or "")) for row in rows[:80]), default=0) + 2)) for key in columns]
    data = _sheet(wb, "Dữ liệu", "Bảng số liệu liên quan", widths or [100])
    note = f"Nguồn: kết quả hỏi đáp MartVi Insight #{payload['log_id']} · {len(rows)} dòng · xem câu hỏi tại trang Hỏi đáp."
    _write(data, 5, 2, note)
    if len(columns) > 1:
        data.merge_cells(start_row=5, start_column=2, end_row=5, end_column=len(columns) + 1)
    data.row_dimensions[5].height = 14 * len(textwrap.wrap(note, max(18, sum(widths or [100]) - 4)))
    if columns:
        question = re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", payload["question"].lower()))
        for col, key in enumerate(columns, 2):
            label = LABELS.get(key, key.replace("_", " ").capitalize())
            if key == "sku":
                label = "Mã sản phẩm" if re.search(r"\bma\s+san\s+pham\b", question) else "Mã hàng"
            cell = _write(data, 6, col, label)
            cell.fill = PatternFill("solid", fgColor="E7E6E6")
            cell.font = Font(name="Helvetica Neue", size=10, bold=True, color="172B4D")
        data.row_dimensions[6].height = 28
        for row_num, item in enumerate(rows, 7):
            height = 14
            for col, key in enumerate(columns, 2):
                value = item.get(key)
                if key in {"date", "week_start", "month_start"} and isinstance(value, str):
                    try:
                        value = datetime.fromisoformat(value).date()
                    except ValueError:
                        pass
                cell = _write(data, row_num, col, value)
                if key in {"date", "week_start", "month_start"} and not isinstance(value, str):
                    cell.number_format = "dd/mm/yyyy"
                height = max(height, 14 * sum(max(1, len(textwrap.wrap(line, widths[col - 2] - 2))) for line in str(value or "").splitlines()))
            data.row_dimensions[row_num].height = height
        end = get_column_letter(len(columns) + 1)
        data.auto_filter.ref = f"B6:{end}{len(rows) + 6}"
        data.print_title_rows = "2:6"
        data.print_area = f"B2:{end}{len(rows) + 6}"
    else:
        _write(data, 6, 2, "Câu trả lời này không có bảng số liệu đi kèm.")
        data.print_area = "B2:B6"
    output = BytesIO()
    wb.save(output)
    return output.getvalue()
