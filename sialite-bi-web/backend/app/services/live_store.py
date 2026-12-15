"""Reconcile completed POS transactions and owner-specific sellable balances."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import threading
from urllib.parse import urlencode

from sqlalchemy import delete, select

from ..models import (DimProduct, DimStore, FactSalesDaily, FactInventoryDaily, LiveItem,
                      LiveInvoiceItem, LiveSync, SourceKind, VN_TZ, utc_now, vn_today, SIAAlert)
from .seed_service import rebuild_proposals_anomalies_and_alerts

LIVE = SourceKind.LIVE
_lock = threading.Lock()


def enabled():
    return bool(os.getenv("MARTVI_POS_FILE"))


def day(raw):
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(VN_TZ).date()


def read_pos(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as con:
        con.row_factory = sqlite3.Row
        con.execute("BEGIN")
        def rows(sql):
            return [dict(row) for row in con.execute(sql)]
        return (
            rows("""SELECT id,username,is_active FROM users
                    WHERE role='ADMIN' AND parent_owner_id IS NULL ORDER BY id"""),
            rows("""SELECT p.id,p.owner_id,p.sku,p.name,p.unit,p.stock_qty,p.cost_price,p.sale_price,
                    p.lead_time_days,p.moq,p.pack_size,p.min_stock,p.is_active,p.created_at,c.name category
                    FROM products p LEFT JOIN categories c ON c.id=p.category_id AND c.owner_id=p.owner_id ORDER BY p.id"""),
            rows("""SELECT h.owner_id,h.id doc,h.created_at,h.total_amount amount,h.cogs_total,
                    l.product_id,l.quantity,l.line_total,l.cost_price,l.unit_price
                    FROM invoices h JOIN invoice_items l ON l.invoice_id=h.id
                    WHERE h.status='COMPLETED' ORDER BY h.id,l.id"""),
            rows("""SELECT h.owner_id,h.id doc,h.created_at,h.refund_amount amount,
                    l.product_id,l.quantity,l.line_total,l.unit_price,
                    (SELECT sum(ii.quantity*ii.cost_price)/nullif(sum(ii.quantity),0) FROM invoice_items ii
                     WHERE ii.invoice_id=h.invoice_id AND ii.product_id=l.product_id) cost_price
                    FROM return_orders h JOIN return_items l ON l.return_order_id=h.id
                    WHERE h.status='COMPLETED' ORDER BY h.id,l.id"""),
            rows("""SELECT owner_id,product_id,created_at,qty_change,qty_after
                    FROM stock_ledger ORDER BY created_at,id"""),
        )


def warehouse_balances(products, bindings):
    from .warehouse_sync_service import _login_warehouse
    base = os.environ.get("WAREHOUSE_API_URL", "http://127.0.0.1:8020").rstrip("/")
    opener = None
    balances = {}
    for p in products:
        binding = bindings.get(str(p["owner_id"]))
        if not binding or not p["is_active"]:
            continue
        if opener is None:
            opener = _login_warehouse(base, os.environ["WAREHOUSE_SYNC_USER"], os.environ["WAREHOUSE_SYNC_PASSWORD"])
        location = binding[1]
        query = urlencode({"location":location,"sku":p["sku"]})
        with opener.open(base + "/api/inventory/analytics/stock/?" + query, timeout=5) as response:
            snap = json.load(response)
        if snap["location_code"] != location or snap["sku"].upper() != p["sku"].upper():
            raise ValueError("Warehouse location or item mismatch")
        balances[p["id"]] = (float(snap["available"]), float(snap.get("incoming") or 0) + float(snap.get("transfer_incoming") or 0))
    return balances


def allocate(total, weights):
    # Round cumulative amounts, leaving exactly the invoice total across all lines.
    amount = Decimal(str(total))
    scale = sum(weights)
    previous = running = Decimal(0)
    for i, weight in enumerate(weights):
        running += weight
        end = amount if i == len(weights)-1 else (round(amount * running / scale) if scale else Decimal(0))
        yield float(end - previous)
        previous = end


def sales_by_day(sales, returns, items):
    result = defaultdict(lambda: defaultdict(float))
    for refund, lines in [(False,sales),(True,returns)]:
        docs = defaultdict(list)
        for row in lines:
            docs[row["doc"]].append(row)
        for lines in docs.values():
            weights = [Decimal(str(x["line_total"])) for x in lines]
            net = allocate(lines[0]["amount"], weights)
            costs = [Decimal(str(x["quantity"])) * Decimal(str(x["cost_price"] if x["cost_price"] is not None else items[x["product_id"]]["cost_price"])) for x in lines]
            cogs = list(map(float,costs)) if refund else allocate(lines[0]["cogs_total"], costs)
            for index,(line,amount,cost) in enumerate(zip(lines,net,cogs)):
                pid = line["product_id"]
                if pid not in items or items[pid]["owner_id"] != line["owner_id"]:
                    raise ValueError("Invoice product outside owner scope")
                rec = result[day(line["created_at"]),pid]
                if refund:
                    rec["return_quantity"] += line["quantity"]
                    rec["net_revenue"] -= amount
                    rec["cogs"] -= cost
                else:
                    gross = line["quantity"] * line["unit_price"]
                    rec["orders_count"] += int(index == 0)
                    rec["quantity_sold"] += line["quantity"]
                    rec["gross_revenue"] += gross
                    rec["discount_amount"] += gross - amount
                    rec["net_revenue"] += amount
                    rec["cogs"] += cost
    return result


def sync_live(db, *, force=False):
    with _lock:
        today = vn_today()
        data = read_pos(os.environ["MARTVI_POS_FILE"])
        owners, products, sales, returns, ledger = data
        bindings = json.loads(os.environ["MARTVI_BINDINGS"])
        stores = {st.code:st for st in db.scalars(select(DimStore))}
        mapped = {}
        for owner in owners:
            code = "POS_" + "".join(c for c in owner["username"].upper() if c.isalnum())[:10]
            if code in mapped.values() or bindings.get(str(owner["id"]), [code])[0] != code:
                raise ValueError("Ambiguous POS store mapping")
            if code in stores:
                mapped[owner["id"]] = code
        items = {p["id"]:p for p in products if p["owner_id"] in mapped}
        active = {o["id"] for o in owners if o["is_active"]}
        live = {k for k,p in items.items() if p["is_active"] and p["owner_id"] in active}
        if not mapped or not items:
            raise ValueError("No mapped POS store data")
        wh = warehouse_balances([items[k] for k in live],bindings)
        digest = hashlib.sha256(repr((today,data,sorted(mapped.items()),wh)).encode()).hexdigest()
        state = db.get(LiveSync, 1)
        if not force and state and state.digest == digest:
            state.checked_at = utc_now()
            db.commit()
            return {"status":"OK","updated_inventory_positions":len(live)}
        records = sales_by_day([r for r in sales if r["owner_id"] in mapped],
                               [r for r in returns if r["owner_id"] in mapped],items)
        daily = defaultdict(lambda: defaultdict(lambda: [0.,0.,None]))
        for row in ledger:
            pid = row["product_id"]
            if pid not in items or pid in wh:
                continue
            if items[pid]["owner_id"] != row["owner_id"]:
                raise ValueError("Stock ledger outside owner scope")
            slot = daily[pid][day(row["created_at"])]
            change = row["qty_change"]
            slot[int(change < 0)] += abs(change)
            slot[2] = row["qty_after"]
        catalog = {r.pos_id:r for r in db.scalars(select(LiveItem))}
        for item in catalog.values():
            if item.pos_id not in live:
                item.active = False
        # Replace only the derived daily sales facts. Never append deltas on retry.
        db.execute(delete(FactSalesDaily).where(FactSalesDaily.source_kind == LIVE))
        db.execute(delete(FactInventoryDaily).where(FactInventoryDaily.source_kind == LIVE,FactInventoryDaily.date == today))
        inventory = {(r.date,r.product_id):r for r in db.scalars(select(FactInventoryDaily).where(FactInventoryDaily.source_kind == LIVE))}
        seen = set()
        for key,p in items.items():
            st = stores[mapped[p["owner_id"]]]
            sku = st.code + "-" + p["sku"].strip().upper()
            if sku in seen:
                raise ValueError("Duplicate product code")
            seen.add(sku)
            item = catalog.get(key)
            if item and item.location_id != st.id:
                raise ValueError("Changed product owner")
            prod = db.get(DimProduct,item.product_id) if item else db.scalar(select(DimProduct).where(DimProduct.sku==sku))
            if not prod:
                prod = DimProduct(sku=sku,supplier_code="NCC_"+st.code,supplier_name="Chưa gán nhà cung cấp")
                db.add(prod)
            prod.name,prod.sku,prod.unit_name = p["name"],sku,p["unit"] or "đơn vị"
            prod.category_name = p["category"] or "Chưa phân loại"
            prod.default_unit_cost,prod.default_unit_price = p["cost_price"],p["sale_price"]
            prod.lead_time_days,prod.moq,prod.pack_size = max(0,p["lead_time_days"] or 0),max(1,p["moq"] or 1),max(1,p["pack_size"] or 1)
            prod.is_active = key in live
            db.flush()
            if not item:
                item = catalog[key] = LiveItem(pos_id=key,location_id=st.id,product_id=prod.id)
                db.add(item)
            item.minimum,item.warehouse,item.active = max(0,p["min_stock"] or 0),key in wh,key in live
            if not item.active:
                continue
            qty,incoming = wh.get(key,(p["stock_qty"],0))
            # Never invent historical warehouse balances from today's stock.
            snapshots = daily[key]
            if key not in wh and snapshots and snapshots[max(snapshots)][2] != qty:
                snapshots.pop(today,None)
            snapshots.setdefault(today,[0,0,qty])
            for d,(added,removed,closing) in snapshots.items():
                inv = inventory.get((d,prod.id))
                if inv is None:
                    inv = FactInventoryDaily(date=d,location_id=st.id,product_id=prod.id,source_kind=LIVE)
                    db.add(inv)
                inv.opening_stock,inv.quantity_in,inv.quantity_out = closing-added+removed,added,removed
                inv.closing_stock,inv.in_transit_qty,inv.unit_name = closing,incoming if d==today else 0,prod.unit_name
                inv.unit_cost,inv.inventory_value = p["cost_price"],round(closing*p["cost_price"])
            # POS history is complete from product creation. No invoice that day means zero sales.
            d = max(day(p["created_at"]),today-timedelta(days=400))
            while d <= today:
                records[d,key]["orders_count"] += 0
                d += timedelta(days=1)
        db.execute(delete(LiveInvoiceItem))
        seen_lines = set()
        for row in sales:
            key = row["product_id"]
            pair = row["doc"],key
            if row["owner_id"] in mapped and pair not in seen_lines:
                seen_lines.add(pair)
                item = catalog[key]
                db.add(LiveInvoiceItem(invoice_id=row["doc"], product_id=item.product_id,
                     location_id=item.location_id, sold_on=day(row["created_at"])))
        for (d,key),values in records.items():
            item = catalog[key]
            db.add(FactSalesDaily(date=d,location_id=item.location_id,product_id=item.product_id,source_kind=LIVE,**values))
        # Exclude discontinued positions from current sellable stock, keeping sales history.
        active_ids = {catalog[k].product_id for k in live}
        for alert in db.scalars(select(SIAAlert).where(SIAAlert.dedup_key.like("LIVE:%"),SIAAlert.status.in_(("NEW","SEEN")))):
            if alert.product_id not in active_ids:
                alert.status = "RESOLVED"
        db.merge(LiveSync(id=1,digest=digest,checked_at=utc_now()))
        db.flush()
        info = rebuild_proposals_anomalies_and_alerts(db,source_kind=LIVE,commit=False)
        db.commit()
        return {"status":"OK","updated_inventory_positions":len(live),"synced_stores":sorted(set(mapped.values())),**info}
