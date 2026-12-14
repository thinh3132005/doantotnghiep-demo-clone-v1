"""Recognize merchandise returns once, independently of cash disbursements."""
from collections import Counter
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.models import Invoice, ReturnOrder, RefundEvent
from app.services.refunds import allocate_net


def sales_ledger(db, owner_id, start, end):
    invoices = db.scalars(select(Invoice).options(selectinload(Invoice.items)).where(
        Invoice.owner_id == owner_id, Invoice.status == "COMPLETED",
        Invoice.created_at.between(start, end))).all()
    received = func.coalesce(ReturnOrder.completed_at, ReturnOrder.created_at)
    returns = db.scalars(select(ReturnOrder).options(
        selectinload(ReturnOrder.items), selectinload(ReturnOrder.invoice).selectinload(Invoice.items)
    ).where(ReturnOrder.owner_id == owner_id, ReturnOrder.status == "COMPLETED",
            received.between(start, end))).all()

    # Previous releases recorded only a status. Expose the number of estimated dates.
    confirmed = select(func.min(RefundEvent.created_at)).where(
        RefundEvent.return_id == ReturnOrder.id, RefundEvent.refund_status == "REFUNDED"
    ).correlate(ReturnOrder).scalar_subquery()
    paid_at = func.coalesce(confirmed, received)
    payouts = db.execute(select(ReturnOrder.refund_amount, paid_at, confirmed).where(
        ReturnOrder.owner_id == owner_id, ReturnOrder.status == "COMPLETED",
        ReturnOrder.refund_status == "REFUNDED", paid_at.between(start, end))).all()
    daily, products = {}, {}
    payments = Counter()
    missing_cost = 0

    def day(dt):
        key = dt.date().isoformat()
        return daily.setdefault(key, dict(date=key, label=dt.strftime("%d/%m"), orders=0,
            revenue=0, cogs=0, returned=0, recovered_cost=0, refunds=0))

    def product(item, qty, revenue, cost):
        row = products.setdefault(item.sku, dict(sku=item.sku, name=item.product_name,
            quantity=0, revenue=0, cogs=0))
        row["quantity"] += qty
        row["revenue"] += revenue
        row["cogs"] += cost

    for inv in invoices:
        row = day(inv.created_at)
        row["orders"] += 1
        row["revenue"] += inv.total_amount
        row["cogs"] += inv.cogs_total
        payments[inv.payment_method] += inv.total_amount
        if inv.items:
            net = allocate_net(inv)
            for line in inv.items:
                product(line, line.quantity, net[line.id], round(line.quantity * line.cost_price))

    for ret in returns:
        row = day(ret.completed_at or ret.created_at)
        row["returned"] += ret.refund_amount
        row["revenue"] -= ret.refund_amount
        original = ret.invoice
        lines = original.items if original and original.owner_id == owner_id else []
        if not ret.items and ret.refund_amount:
            missing_cost += 1
        for item in ret.items:
            matches = [line for line in lines if line.sku == item.sku]
            qty = item.sellable_qty
            if qty is None:
                qty = {"SELLABLE": item.quantity, "QUARANTINED": 0}.get(item.condition)
            cost = 0
            if qty is None or not 0 <= qty <= item.quantity or (qty and len(matches) != 1):
                missing_cost += 1
            elif qty:
                cost = round(qty * matches[0].cost_price)
            row["cogs"] -= cost
            row["recovered_cost"] += cost
            product(item, -item.quantity, -item.line_total, -cost)

    for amount, when, _ in payouts:
        day(when)["refunds"] += amount
    for row in [*products.values(), *daily.values()]:
        row["profit"] = row["revenue"] - row["cogs"]
    return dict(invoices=invoices, returns=returns, payments=payments,
                daily=[daily[k] for k in sorted(daily)],
                products=sorted(products.values(), key=lambda r: (-r["revenue"], r["sku"])),
                estimated_dates=sum(ts is None for _, _, ts in payouts),
                missing_cost=missing_cost)
