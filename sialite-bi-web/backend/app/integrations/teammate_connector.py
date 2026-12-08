"""Plug-and-play External Topic Connector (`app/integrations/teammate_connector.py`).

Designed specifically so SIA-Lite runs 100% independently today, and later connects
with teammates' graduation topics (Topic 1: POS/Sales, Topic 2: Warehouse/Inventory)
via ANY of 3 zero-code-change modes configured in `.env`:

1. Mode A — REST API Pull (`TEAMMATE_SALES_API_URL`, `TEAMMATE_INVENTORY_API_URL`, `TEAMMATE_API_TOKEN`)
2. Mode B — Real-Time Webhook Push (`POST /api/integrations/webhook/` with `X-SIA-Webhook-Secret`)
3. Mode C — Shared PostgreSQL Read-Sync (`TEAMMATE_DATABASE_URL` reading `sales_product`,
   `inventory_stocklocation`, `inventory_stockposition`, `inventory_stockledgerentry`)
"""

from __future__ import annotations

from datetime import date, datetime
import json
import secrets
from typing import Any

import httpx
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from ..config import (
    TEAMMATE_API_TOKEN,
    TEAMMATE_DATABASE_URL,
    TEAMMATE_INVENTORY_API_URL,
    TEAMMATE_SALES_API_URL,
)
from ..models import (
    DimProduct,
    DimStore,
    FactInventoryDaily,
    FactSalesDaily,
    SIAAlert,
    SourceKind,
    SyncLog,
    vn_now,
    vn_today,
)
from ..services.seed_service import rebuild_proposals_anomalies_and_alerts


def get_integration_status() -> dict[str, Any]:
    return {
        "standalone_mode": not bool(
            TEAMMATE_SALES_API_URL or TEAMMATE_INVENTORY_API_URL or TEAMMATE_DATABASE_URL
        ),
        "rest_sales_configured": bool(TEAMMATE_SALES_API_URL),
        "rest_inventory_configured": bool(TEAMMATE_INVENTORY_API_URL),
        "shared_db_configured": bool(TEAMMATE_DATABASE_URL),
        "webhook_endpoint": "/api/integrations/webhook/",
        "supported_modes": [
            "REST API Pull (TEAMMATE_SALES_API_URL / TEAMMATE_INVENTORY_API_URL)",
            "Webhook Push (POST /api/integrations/webhook/)",
            "Shared PostgreSQL Read-Only Sync (TEAMMATE_DATABASE_URL)",
        ],
    }


def _ensure_store_and_product(
    db: Session,
    *,
    store_code: str,
    store_name: str = "",
    sku: str,
    product_name: str = "",
    category_name: str = "Hàng đồng bộ POS / Kho",
    unit_price: float = 30000.0,
    unit_cost: float = 20000.0,
) -> tuple[DimStore, DimProduct]:
    st_code = store_code.strip().upper()
    st = db.scalar(select(DimStore).where(DimStore.code == st_code))
    if st is None:
        st = DimStore(code=st_code, name=store_name or f"Điểm bán {st_code}", is_active=True)
        db.add(st)
        db.flush()

    sku_clean = sku.strip().upper()
    pr = db.scalar(select(DimProduct).where(DimProduct.sku == sku_clean))
    if pr is None:
        pr = DimProduct(
            sku=sku_clean,
            name=product_name or f"Sản phẩm {sku_clean}",
            category_name=category_name,
            default_unit_price=unit_price,
            default_unit_cost=unit_cost,
            is_active=True,
        )
        db.add(pr)
        db.flush()
    return st, pr


def ingest_teammate_payload(
    db: Session,
    payload: dict[str, Any],
    *,
    actor_username: str = "teammate_webhook",
    source_name: str = "teammate_integration",
) -> dict[str, Any]:
    """Ingest normalized JSON payload pushed via Webhook or pulled from Teammates' REST APIs.

    Expected flexible schema:
    {
      "sales": [{"date": "2026-12-06", "store_code": "CH01", "sku": "SP001", "quantity_sold": 10, "net_revenue": 360000, ...}],
      "inventory": [{"date": "2026-12-06", "location_code": "CH01", "sku": "SP001", "closing_stock": 140, "unit_cost": 25500, ...}]
    }
    """
    sales_items = payload.get("sales") or []
    inv_items = payload.get("inventory") or []
    upserted = 0

    for s in sales_items:
        d_str = str(s.get("date") or vn_today().isoformat())[:10]
        d_val = datetime.strptime(d_str, "%Y-%m-%d").date()
        st, pr = _ensure_store_and_product(
            db,
            store_code=str(s.get("store_code") or s.get("location_code") or "CH01"),
            store_name=str(s.get("store_name") or ""),
            sku=str(s.get("sku") or "SP001"),
            product_name=str(s.get("product_name") or ""),
            category_name=str(s.get("category_name") or "Hàng đồng bộ POS / Kho"),
        )
        qty = float(s.get("quantity_sold") or 0)
        gross = float(s.get("gross_revenue") or (qty * pr.default_unit_price))
        disc = float(s.get("discount_amount") or 0)
        net = float(s.get("net_revenue") or max(0.0, gross - disc))
        cogs = float(s.get("cogs") or (qty * pr.default_unit_cost))
        ords = int(s.get("orders_count") or max(1, round(qty / 2.5)))

        existing = db.scalar(
            select(FactSalesDaily).where(
                FactSalesDaily.date == d_val,
                FactSalesDaily.location_id == st.id,
                FactSalesDaily.product_id == pr.id,
                FactSalesDaily.source_kind == SourceKind.OPERATIONAL,
            )
        )
        if existing:
            existing.quantity_sold = qty
            existing.gross_revenue = gross
            existing.discount_amount = disc
            existing.net_revenue = net
            existing.cogs = cogs
            existing.orders_count = ords
        else:
            db.add(
                FactSalesDaily(
                    date=d_val,
                    location_id=st.id,
                    product_id=pr.id,
                    source_kind=SourceKind.OPERATIONAL,
                    orders_count=ords,
                    quantity_sold=qty,
                    gross_revenue=gross,
                    discount_amount=disc,
                    net_revenue=net,
                    cogs=cogs,
                )
            )
        upserted += 1

    for inv in inv_items:
        d_str = str(inv.get("date") or vn_today().isoformat())[:10]
        d_val = datetime.strptime(d_str, "%Y-%m-%d").date()
        st, pr = _ensure_store_and_product(
            db,
            store_code=str(inv.get("location_code") or inv.get("store_code") or "CH01"),
            store_name=str(inv.get("store_name") or ""),
            sku=str(inv.get("sku") or "SP001"),
            product_name=str(inv.get("product_name") or ""),
        )
        cl = float(inv.get("closing_stock") or inv.get("on_hand") or 0)
        q_in = float(inv.get("quantity_in") or 0)
        q_out = float(inv.get("quantity_out") or 0)
        op = float(inv.get("opening_stock") or max(0.0, cl - q_in + q_out))
        u_cost = float(inv.get("unit_cost") or pr.default_unit_cost)

        existing = db.scalar(
            select(FactInventoryDaily).where(
                FactInventoryDaily.date == d_val,
                FactInventoryDaily.location_id == st.id,
                FactInventoryDaily.product_id == pr.id,
                FactInventoryDaily.source_kind == SourceKind.OPERATIONAL,
            )
        )
        if existing:
            existing.opening_stock = op
            existing.quantity_in = q_in
            existing.quantity_out = q_out
            existing.closing_stock = cl
            existing.unit_cost = u_cost
            existing.inventory_value = round(cl * u_cost, 0)
        else:
            db.add(
                FactInventoryDaily(
                    date=d_val,
                    location_id=st.id,
                    product_id=pr.id,
                    source_kind=SourceKind.OPERATIONAL,
                    opening_stock=op,
                    quantity_in=q_in,
                    quantity_out=q_out,
                    closing_stock=cl,
                    unit_cost=u_cost,
                    inventory_value=round(cl * u_cost, 0),
                )
            )
        upserted += 1

    db.commit()
    if upserted > 0:
        rebuild_proposals_anomalies_and_alerts(db, source_kind=SourceKind.OPERATIONAL, actor_username=actor_username)
        is_ship = len(inv_items) > 0 and len(sales_items) == 0
        db.add(
            SIAAlert(
                dedup_key=f"sync-order-{int(vn_now().timestamp())}-{secrets.token_hex(3)}",
                alert_type="SHIPMENT" if is_ship else "ORDER",
                severity="LOW",
                location_id=None,
                product_id=None,
                title="Phiếu gửi hàng & nhập kho mới" if is_ship else "Đơn hàng & phiếu kho mới tiếp nhận",
                message=(
                    f"Hệ thống vừa ghi nhận {len(sales_items)} đơn bán hàng và "
                    f"{len(inv_items)} bản ghi biến động kho mới."
                ),
                status="NEW",
            )
        )

    db.add(
        SyncLog(
            source_name=source_name,
            source_kind=SourceKind.OPERATIONAL,
            actor_username=actor_username,
            records_upserted=upserted,
            records_rejected=0,
            status="COMPLETED",
            notes_json=json.dumps([f"Đồng bộ thành công {upserted} bản ghi vận hành ({source_name})."], ensure_ascii=False),
        )
    )
    db.commit()
    return {"upserted": upserted, "mode": source_name}


def sync_from_teammates(db: Session, *, actor_username: str = "system") -> dict[str, Any]:
    """Pull from configured REST APIs or Shared Database if set; gracefully no-ops when standalone."""
    headers = {"Authorization": f"Bearer {TEAMMATE_API_TOKEN}"} if TEAMMATE_API_TOKEN else {}
    combined: dict[str, list[dict[str, Any]]] = {"sales": [], "inventory": []}

    if TEAMMATE_SALES_API_URL or TEAMMATE_INVENTORY_API_URL:
        with httpx.Client(timeout=10.0, headers=headers) as client:
            if TEAMMATE_SALES_API_URL:
                resp = client.get(TEAMMATE_SALES_API_URL)
                resp.raise_for_status()
                data = resp.json()
                combined["sales"] = data if isinstance(data, list) else data.get("results", data.get("sales", []))
            if TEAMMATE_INVENTORY_API_URL:
                resp = client.get(TEAMMATE_INVENTORY_API_URL)
                resp.raise_for_status()
                data = resp.json()
                combined["inventory"] = data if isinstance(data, list) else data.get("results", data.get("inventory", []))
        return ingest_teammate_payload(
            db, combined, actor_username=actor_username, source_name="operational_rest_api"
        )

    if TEAMMATE_DATABASE_URL:
        ext_url = (
            TEAMMATE_DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
            if TEAMMATE_DATABASE_URL.startswith("postgresql://")
            else TEAMMATE_DATABASE_URL
        )
        ext_engine = create_engine(ext_url, pool_pre_ping=True)
        try:
            with ext_engine.connect() as conn:
                pos_rows = conn.execute(
                    text(
                        """
                        SELECT l.code AS location_code, l.name AS store_name,
                               p.sku AS sku, p.name AS product_name,
                               sp.quantity_on_hand AS closing_stock
                        FROM inventory_stockposition sp
                        JOIN inventory_stocklocation l ON l.id = sp.location_id
                        JOIN sales_product p ON p.id = sp.product_id
                        """
                    )
                ).mappings().all()
                for r in pos_rows:
                    combined["inventory"].append(
                        {
                            "date": vn_today().isoformat(),
                            "location_code": r["location_code"],
                            "store_name": r["store_name"],
                            "sku": r["sku"],
                            "product_name": r["product_name"],
                            "closing_stock": float(r["closing_stock"] or 0),
                        }
                    )
        finally:
            ext_engine.dispose()
        return ingest_teammate_payload(
            db, combined, actor_username=actor_username, source_name="operational_shared_db"
        )

    # Standalone mode: log ready message without error
    db.add(
        SyncLog(
            source_name="operational_sync",
            source_kind=SourceKind.SYNTHETIC,
            actor_username=actor_username,
            records_upserted=0,
            records_rejected=0,
            status="COMPLETED",
            notes_json=json.dumps(
                [
                    "Kho dữ liệu phân tích đang vận hành ở chế độ độc lập. "
                    "Cấu hình URL hệ thống Bán hàng (POS) / Quản lý Kho (WMS) trong .env khi cần đồng bộ tự động."
                ],
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    return {"upserted": 0, "standalone": True}
