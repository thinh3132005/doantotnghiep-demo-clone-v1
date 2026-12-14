from datetime import datetime, timedelta
from io import BytesIO
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app import warehouse_sync as wh
from app.models import Customer, Invoice, InvoiceItem, Product, ReturnOrder, Supplier, User
from app.services.sales_ledger import sales_ledger
from app.security import require_store_owner

router = APIRouter(prefix="/api/reports", tags=["Reports"])


def _parse_range(date_from: str | None, date_to: str | None) -> tuple[datetime, datetime]:
    now = datetime.now()
    try:
        dt_to = datetime.fromisoformat(f"{date_to}T23:59:59.999999") if date_to else now.replace(hour=23, minute=59, second=59, microsecond=999999)
        dt_from = (
            datetime.fromisoformat(f"{date_from}T00:00:00")
            if date_from
            else (dt_to - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Định dạng ngày không hợp lệ (YYYY-MM-DD)")
    if dt_from > dt_to:
        raise HTTPException(status_code=400, detail="Từ ngày không được lớn hơn Đến ngày")
    return dt_from, dt_to


def _build_report_data(db: Session, owner_id: int, dt_from: datetime, dt_to: datetime) -> dict:
    ledger = sales_ledger(db, owner_id, dt_from, dt_to)
    invoices, returns = ledger["invoices"], ledger["returns"]
    daily = ledger["daily"]
    gross_revenue = sum(i.subtotal + sum(line.discount for line in i.items) for i in invoices)
    total_discount = gross_revenue - sum(i.total_amount for i in invoices)
    total_refunds = sum(r["refunds"] for r in daily)
    actual_revenue = sum(r["revenue"] for r in daily)
    total_cogs = sum(r["cogs"] for r in daily)
    gross_profit = actual_revenue - total_cogs
    gross_margin = round(gross_profit * 100 / actual_revenue, 1) if actual_revenue > 0 else None

    products = db.scalars(
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.owner_id == owner_id)
        .order_by(Product.stock_qty.asc())
    ).all()
    products = sorted(wh.with_stock(owner_id, products), key=lambda p:p.stock_qty)
    inventory_value = sum(p.stock_qty * p.cost_price for p in products)
    retail_value = sum(p.stock_qty * p.sale_price for p in products)

    customer_debt = (
        db.scalar(select(func.coalesce(func.sum(Customer.debt), 0.0)).where(Customer.owner_id == owner_id)) or 0.0
    )
    supplier_debt = (
        db.scalar(select(func.coalesce(func.sum(Supplier.debt), 0.0)).where(Supplier.owner_id == owner_id)) or 0.0
    )

    return {
        "period": {"from": dt_from.strftime("%Y-%m-%d"), "to": dt_to.strftime("%Y-%m-%d")},
        "summary": {
            "orders_count": len(invoices),
            "returns_count": len(returns),
            "gross_revenue": round(gross_revenue, 0),
            "total_discount": round(total_discount, 0),
            "returned_value": sum(r["returned"] for r in daily),
            "recovered_cost": sum(r["recovered_cost"] for r in daily),
            "pending_refunds": sum(r.refund_amount for r in returns if r.refund_status == "PENDING"),
            "reconcile_refunds": sum(r.refund_amount for r in returns if r.refund_status == "RECONCILE"),
            "estimated_refund_dates": ledger["estimated_dates"],
            "missing_return_cost": ledger["missing_cost"],
            "total_refunds": round(total_refunds, 0),
            "actual_revenue": round(actual_revenue, 0),
            "total_cogs": round(total_cogs, 0),
            "gross_profit": round(gross_profit, 0),
            "gross_margin": gross_margin,
            "inventory_value": round(inventory_value, 0),
            "retail_value": round(retail_value, 0),
            "customer_debt": round(customer_debt, 0),
            "supplier_debt": round(supplier_debt, 0),
        },
        "payment_breakdown": [
            {"method": k, "amount": round(v, 0)} for k, v in ledger["payments"].items() if v > 0
        ],
        "daily": daily,
        "top_products": ledger["products"][:15],
        "inventory_items": [
            {
                "sku": p.sku,
                "name": p.name,
                "category": p.category.name if p.category else "Khác",
                "unit": p.unit,
                "stock_qty": p.stock_qty,
                "min_stock": p.min_stock,
                "cost_price": p.cost_price,
                "sale_price": p.sale_price,
                "stock_value": round(p.stock_qty * p.cost_price, 0),
            }
            for p in products
        ],
    }


@router.get("/overview")
def get_report_overview(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    dt_from, dt_to = _parse_range(date_from, date_to)
    return _build_report_data(db, current_user.id, dt_from, dt_to)


@router.get("/export-excel")
def export_report_excel(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    dt_from, dt_to = _parse_range(date_from, date_to)
    data = _build_report_data(db, current_user.id, dt_from, dt_to)

    wb = Workbook()
    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    ws1 = wb.active
    ws1.title = "TongQuan"
    ws1.append(["BÁO CÁO TỔNG HỢP KINH DOANH", f"{data['period']['from']} → {data['period']['to']}"])
    ws1["A1"].font = Font(bold=True, size=14)
    ws1.append([])
    ws1.append(["Chỉ tiêu", "Giá trị"])
    for cell in ws1[3]:
        cell.fill = header_fill
        cell.font = header_font

    s = data["summary"]
    rows_summary = [
        ("Tổng số hóa đơn hoàn thành", s["orders_count"]),
        ("Tổng số phiếu trả hàng", s["returns_count"]),
        ("Doanh thu gộp (VND)", s["gross_revenue"]),
        ("Tổng chiết khấu (VND)", s["total_discount"]),
        ("Giá trị hàng nhận trả trong kỳ (VND)", s["returned_value"]),
        ("Giá vốn nhập lại hàng bán được (VND)", s["recovered_cost"]),
        ("Tiền đã hoàn theo ngày xác nhận (VND)", s["total_refunds"]),
        ("Còn chờ hoàn từ phiếu nhận trong kỳ (VND)", s["pending_refunds"]),
        ("Cần đối soát từ phiếu nhận trong kỳ (VND)", s["reconcile_refunds"]),
        ("Số phiếu cũ ước tính ngày chi", s["estimated_refund_dates"]),
        ("Số mục thiếu dữ liệu hoàn nhập giá vốn", s["missing_return_cost"]),
        ("Doanh thu thuần thực tế (VND)", s["actual_revenue"]),
        ("Giá vốn hàng bán - COGS (VND)", s["total_cogs"]),
        ("Lợi nhuận gộp (VND)", s["gross_profit"]),
        ("Biên lợi nhuận gộp (%)", s["gross_margin"] if s["gross_margin"] is not None else "—"),
        ("Giá trị tồn kho theo giá vốn (VND)", s["inventory_value"]),
        ("Công nợ khách hàng phải thu (VND)", s["customer_debt"]),
        ("Công nợ nhà cung cấp phải trả (VND)", s["supplier_debt"]),
    ]
    for label, val in rows_summary:
        ws1.append([label, val])
    ws1.column_dimensions["A"].width = 52
    ws1.column_dimensions["B"].width = 22

    ws2 = wb.create_sheet("DoanhThuNgay")
    ws2.append(["Ngày", "Số hóa đơn", "Doanh thu (VND)", "Giá vốn (VND)", "Lợi nhuận gộp (VND)", "Hàng nhận trả", "Đã hoàn tiền", "Giá vốn nhập lại"])
    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
    for d in data["daily"]:
        ws2.append([d["date"], d["orders"], d["revenue"], d["cogs"], d["profit"], d["returned"], d["refunds"], d["recovered_cost"]])
    for col in ("A", "B", "C", "D", "E", "F", "G", "H"):
        ws2.column_dimensions[col].width = 20

    ws3 = wb.create_sheet("TopSanPham")
    ws3.append(["SKU", "Tên sản phẩm", "SL sau trả", "Doanh thu (VND)", "Giá vốn (VND)", "Lợi nhuận (VND)"])
    for cell in ws3[1]:
        cell.fill = header_fill
        cell.font = header_font
    for p in data["top_products"]:
        ws3.append([p["sku"], p["name"], p["quantity"], p["revenue"], p["cogs"], p["profit"]])
    ws3.column_dimensions["A"].width = 16
    ws3.column_dimensions["B"].width = 36
    for col in ("C", "D", "E", "F"):
        ws3.column_dimensions[col].width = 18

    ws4 = wb.create_sheet("TonKho")
    ws4.append(["SKU", "Tên sản phẩm", "Danh mục", "ĐVT", "Tồn kho", "Định mức tối thiểu", "Giá vốn", "Giá bán", "Giá trị tồn"])
    for cell in ws4[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
    for p in data["inventory_items"]:
        ws4.append([p["sku"], p["name"], p["category"], p["unit"], p["stock_qty"], p["min_stock"], p["cost_price"], p["sale_price"], p["stock_value"]])
    ws4.column_dimensions["A"].width = 14
    ws4.column_dimensions["B"].width = 34
    ws4.column_dimensions["C"].width = 20

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"BaoCao_RetailPro_{data['period']['from']}_{data['period']['to']}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
