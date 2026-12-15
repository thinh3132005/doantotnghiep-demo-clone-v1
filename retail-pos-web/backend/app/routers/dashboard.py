from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app import warehouse_sync as wh
from app.models import Category, Customer, Invoice, InvoiceItem, Product, ReturnOrder, User
from app.services.sales_ledger import sales_ledger
from app.security import require_store_owner

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    oid = current_user.id
    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    fourteen_days_ago = today_start - timedelta(days=13)

    thirty_days_ago = today_start - timedelta(days=29)
    ledger = sales_ledger(db, oid, min(month_start, thirty_days_ago), now)
    by_date = {d["date"]: d for d in ledger["daily"]}
    today = by_date.get(now.date().isoformat(), {})
    month = [d for key, d in by_date.items() if key >= month_start.date().isoformat()]

    # Inventory & Partner snapshot
    all_products = db.scalars(
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.owner_id == oid, Product.is_active.is_(True))
    ).all()
    all_products = wh.with_stock(oid, all_products)
    low_stock_products = [
        {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "category_name": p.category.name if p.category else "Khác",
            "stock_qty": p.stock_qty,
            "min_stock": p.min_stock,
            "unit": p.unit,
        }
        for p in all_products
        if p.stock_qty <= p.min_stock
    ]
    low_stock_products.sort(key=lambda x: x["stock_qty"])

    inventory_value = sum(p.stock_qty * p.cost_price for p in all_products)
    total_customers = db.scalar(select(func.count(Customer.id)).where(Customer.owner_id == oid)) or 0

    # 14-day revenue chart
    daily_map: dict[str, dict] = {}
    for offset in range(14):
        d = (fourteen_days_ago + timedelta(days=offset)).strftime("%Y-%m-%d")
        label = (fourteen_days_ago + timedelta(days=offset)).strftime("%d/%m")
        daily_map[d] = {"date": d, "label": label, "revenue": 0.0, "profit": 0.0, "orders": 0}
        if d in by_date:
            daily_map[d].update(by_date[d])

    top_products = (ledger if month_start >= thirty_days_ago else
                    sales_ledger(db, oid, thirty_days_ago, now))["products"][:6]

    # Revenue by category (last 30 days)
    cat_rows = db.execute(
        select(
            func.coalesce(Category.name, "Khác").label("cat_name"),
            func.coalesce(Category.color, "#0f766e").label("color"),
            func.sum(InvoiceItem.line_total).label("rev"),
        )
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .outerjoin(Product, Product.id == InvoiceItem.product_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .where(Invoice.owner_id == oid, Invoice.status == "COMPLETED", Invoice.created_at >= thirty_days_ago)
        .group_by(Category.name, Category.color)
        .order_by(func.sum(InvoiceItem.line_total).desc())
    ).all()
    category_revenue = [
        {"name": r.cat_name, "color": r.color, "revenue": float(r.rev)}
        for r in cat_rows
    ]

    # Recent 6 invoices
    latest_invoices = db.scalars(
        select(Invoice)
        .options(joinedload(Invoice.customer), joinedload(Invoice.cashier))
        .where(Invoice.owner_id == oid)
        .order_by(Invoice.created_at.desc(), Invoice.id.desc())
        .limit(6)
    ).all()

    return {
        "kpis": {
            "today_revenue": today.get("revenue", 0),
            "today_orders": today.get("orders", 0),
            "today_profit": today.get("profit", 0),
            "today_returns": today.get("returned", 0),
            "month_revenue": sum(d["revenue"] for d in month),
            "month_profit": sum(d["profit"] for d in month),
            "month_orders": sum(d["orders"] for d in month),
            "inventory_value": round(inventory_value, 0),
            "total_products": len(all_products),
            "low_stock_count": len(low_stock_products),
            "total_customers": total_customers,
        },
        "revenue_chart": list(daily_map.values()),
        "top_products": top_products,
        "category_revenue": category_revenue,
        "low_stock_products": low_stock_products[:8],
        "recent_invoices": [
            {
                "id": inv.id,
                "code": inv.code,
                "customer_name": inv.customer.name if inv.customer else "Khách lẻ",
                "cashier_name": inv.cashier.full_name if inv.cashier else "",
                "total_amount": inv.total_amount,
                "payment_method": inv.payment_method,
                "status": inv.status,
                "created_at": inv.created_at.isoformat(),
            }
            for inv in latest_invoices
        ],
    }
