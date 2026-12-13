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
from app.security import require_store_owner

router = APIRouter(prefix="/api/reports", tags=["Reports"])


def _parse_range(date_from: str | None, date_to: str | None) -> tuple[datetime, datetime]:
    now = datetime.now()
    try:
        dt_to = datetime.fromisoformat(f"{date_to}T23:59:59") if date_to else now.replace(hour=23, minute=59, second=59)
        dt_from = (
            datetime.fromisoformat(f"{date_from}T00:00:00")
            if date_from
            else (dt_to - timedelta(days=29)).replace(hour=0, minute=0, second=0)
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Định dạng ngày không hợp lệ (YYYY-MM-DD)")
    if dt_from > dt_to:
        raise HTTPException(status_code=400, detail="Từ ngày không được lớn hơn Đến ngày")
    return dt_from, dt_to


def _build_report_data(db: Session, owner_id: int, dt_from: datetime, dt_to: datetime) -> dict:
    invoices = db.scalars(
        select(Invoice)
        .options(joinedload(Invoice.items))
        .where(
            Invoice.owner_id == owner_id,
            Invoice.status == "COMPLETED",
            Invoice.created_at >= dt_from,
            Invoice.created_at <= dt_to,
        )
        .order_by(Invoice.created_at.asc())
    ).unique().all()

    returns = db.scalars(
        select(ReturnOrder).where(
            ReturnOrder.owner_id == owner_id, ReturnOrder.status == "COMPLETED",
            ReturnOrder.created_at >= dt_from,
            ReturnOrder.created_at <= dt_to,
        )
    ).all()

    gross_revenue = sum(i.subtotal for i in invoices)
    total_discount = sum(i.discount_amount for i in invoices)
    net_revenue = sum(i.total_amount for i in invoices)
    total_refunds = sum(r.refund_amount for r in returns)
    actual_revenue = max(0.0, net_revenue - total_refunds)
    total_cogs = sum(i.cogs_total for i in invoices)
    gross_profit = actual_revenue - total_cogs
    gross_margin = round((gross_profit / actual_revenue) * 100, 1) if actual_revenue > 0 else 0.0

    payment_map: dict[str, float] = {"CASH": 0.0, "TRANSFER": 0.0, "CARD": 0.0, "DEBT": 0.0}
    daily_map: dict[str, dict] = {}
    for inv in invoices:
        payment_map[inv.payment_method] = payment_map.get(inv.payment_method, 0.0) + inv.total_amount
        day_key = inv.created_at.strftime("%Y-%m-%d")
        if day_key not in daily_map:
            daily_map[day_key] = {
                "date": day_key,
                "label": inv.created_at.strftime("%d/%m"),
                "orders": 0,
                "revenue": 0.0,
                "cogs": 0.0,
                "profit": 0.0,
            }
        daily_map[day_key]["orders"] += 1
        daily_map[day_key]["revenue"] += inv.total_amount
        daily_map[day_key]["cogs"] += inv.cogs_total
        daily_map[day_key]["profit"] += inv.total_amount - inv.cogs_total

    prod_rows = db.execute(
        select(
            InvoiceItem.sku,
            InvoiceItem.product_name,
            func.sum(InvoiceItem.quantity).label("qty"),
            func.sum(InvoiceItem.line_total).label("rev"),
            func.sum(InvoiceItem.cost_price * InvoiceItem.quantity).label("cogs"),
        )
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .where(
            Invoice.owner_id == owner_id,
            Invoice.status == "COMPLETED",
            Invoice.created_at >= dt_from,
            Invoice.created_at <= dt_to,
        )
        .group_by(InvoiceItem.sku, InvoiceItem.product_name)
        .order_by(func.sum(InvoiceItem.line_total).desc())
        .limit(15)
    ).all()

    top_products = [
        {
            "sku": r.sku,
            "name": r.product_name,
            "quantity": int(r.qty),
            "revenue": float(r.rev),
            "cogs": float(r.cogs),
            "profit": float(r.rev) - float(r.cogs),
        }
        for r in prod_rows
    ]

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
            {"method": k, "amount": round(v, 0)} for k, v in payment_map.items() if v > 0
        ],
        "daily": list(daily_map.values()),
        "top_products": top_products,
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
        ("Tổng tiền hoàn trả hàng (VND)", s["total_refunds"]),
        ("Doanh thu thuần thực tế (VND)", s["actual_revenue"]),
        ("Giá vốn hàng bán - COGS (VND)", s["total_cogs"]),
        ("Lợi nhuận gộp (VND)", s["gross_profit"]),
        ("Biên lợi nhuận gộp (%)", s["gross_margin"]),
        ("Giá trị tồn kho theo giá vốn (VND)", s["inventory_value"]),
        ("Công nợ khách hàng phải thu (VND)", s["customer_debt"]),
        ("Công nợ nhà cung cấp phải trả (VND)", s["supplier_debt"]),
    ]
    for label, val in rows_summary:
        ws1.append([label, val])
    ws1.column_dimensions["A"].width = 38
    ws1.column_dimensions["B"].width = 22

    ws2 = wb.create_sheet("DoanhThuNgay")
    ws2.append(["Ngày", "Số hóa đơn", "Doanh thu (VND)", "Giá vốn (VND)", "Lợi nhuận gộp (VND)"])
    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
    for d in data["daily"]:
        ws2.append([d["date"], d["orders"], d["revenue"], d["cogs"], d["profit"]])
    for col in ("A", "B", "C", "D", "E"):
        ws2.column_dimensions[col].width = 20

    ws3 = wb.create_sheet("TopSanPham")
    ws3.append(["SKU", "Tên sản phẩm", "SL bán", "Doanh thu (VND)", "Giá vốn (VND)", "Lợi nhuận (VND)"])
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
