from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app import warehouse_sync as wh
from app.models import Category, Customer, Invoice, InvoiceItem, Product, ReturnOrder, User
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

    # Today metrics
    today_invoices = db.scalars(
        select(Invoice).where(
            Invoice.owner_id == oid, Invoice.status == "COMPLETED", Invoice.created_at >= today_start
        )
    ).all()
    today_revenue = sum(i.total_amount for i in today_invoices)
    today_cogs = sum(i.cogs_total for i in today_invoices)
    today_orders = len(today_invoices)

    today_returns = db.scalar(
        select(func.coalesce(func.sum(ReturnOrder.refund_amount), 0.0)).where(
            ReturnOrder.owner_id == oid, ReturnOrder.status == "COMPLETED", ReturnOrder.created_at >= today_start
        )
    ) or 0.0

    # Month metrics
    month_invoices = db.scalars(
        select(Invoice).where(
            Invoice.owner_id == oid, Invoice.status == "COMPLETED", Invoice.created_at >= month_start
        )
    ).all()
    month_revenue = sum(i.total_amount for i in month_invoices)
    month_cogs = sum(i.cogs_total for i in month_invoices)
    month_profit = month_revenue - month_cogs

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
    recent_14 = db.scalars(
        select(Invoice).where(
            Invoice.owner_id == oid, Invoice.status == "COMPLETED", Invoice.created_at >= fourteen_days_ago
        )
    ).all()
    daily_map: dict[str, dict] = {}
    for offset in range(14):
        d = (fourteen_days_ago + timedelta(days=offset)).strftime("%Y-%m-%d")
        label = (fourteen_days_ago + timedelta(days=offset)).strftime("%d/%m")
        daily_map[d] = {"date": d, "label": label, "revenue": 0.0, "profit": 0.0, "orders": 0}
    for inv in recent_14:
        d = inv.created_at.strftime("%Y-%m-%d")
        if d in daily_map:
            daily_map[d]["revenue"] += inv.total_amount
            daily_map[d]["profit"] += inv.total_amount - inv.cogs_total
            daily_map[d]["orders"] += 1

    # Top 6 products (last 30 days)
    thirty_days_ago = today_start - timedelta(days=29)
    top_rows = db.execute(
        select(
            InvoiceItem.product_name,
            InvoiceItem.sku,
            func.sum(InvoiceItem.quantity).label("qty"),
            func.sum(InvoiceItem.line_total).label("rev"),
        )
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .where(Invoice.owner_id == oid, Invoice.status == "COMPLETED", Invoice.created_at >= thirty_days_ago)
        .group_by(InvoiceItem.product_name, InvoiceItem.sku)
        .order_by(func.sum(InvoiceItem.line_total).desc())
        .limit(6)
    ).all()
    top_products = [
        {"name": r.product_name, "sku": r.sku, "quantity": int(r.qty), "revenue": float(r.rev)}
        for r in top_rows
    ]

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
            "today_revenue": round(today_revenue - today_returns, 0),
            "today_orders": today_orders,
            "today_profit": round(today_revenue - today_cogs - today_returns, 0),
            "today_returns": round(today_returns, 0),
            "month_revenue": round(month_revenue, 0),
            "month_profit": round(month_profit, 0),
            "month_orders": len(month_invoices),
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
