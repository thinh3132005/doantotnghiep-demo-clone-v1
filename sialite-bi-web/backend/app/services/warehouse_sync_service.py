"""Spec v0.74 Read-Only Bridge from Warehouse (8000/8020) into SIA-Lite BI (5173/8001)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import http.cookiejar
import json
import os
import re
from typing import Any
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActivityLog, DimProduct, DimStore, FactInventoryDaily, SyncLog

VN_TZ = timezone(timedelta(hours=7))


def _store_to_location_code(store_code: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "-", store_code.strip().upper()).strip("-")
    return f"{clean}-LOC"


def _login_warehouse(base_url: str, username: str, password: str) -> urllib_request.OpenerDirector:
    cj = http.cookiejar.CookieJar()
    opener = urllib_request.build_opener(urllib_request.HTTPCookieProcessor(cj))
    sess0 = json.loads(opener.open(f"{base_url}/api/admin/session/", timeout=8).read().decode("utf-8"))
    csrf = sess0.get("csrf_token") or ""
    req = urllib_request.Request(
        f"{base_url}/api/admin/login/",
        data=json.dumps({"username": username, "password": password}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-CSRFToken": csrf, "Referer": base_url + "/"},
        method="POST",
    )
    res = json.loads(opener.open(req, timeout=8).read().decode("utf-8"))
    if not res.get("authenticated"):
        raise RuntimeError("Không xác thực được tài khoản đồng bộ tại Kho 8000.")
    return opener


def sync_warehouse_8000_to_sialite(
    db: Session,
    *,
    source_kind: str = "synthetic",
    actor_username: str = "warehouse_bridge",
    write_audit_log: bool = True,
) -> dict[str, Any]:
    """Pull live Stock, Expiry Alerts, Transfers, and Forecasts from Warehouse 8000 (/api/inventory/analytics/)
    and synchronize real inventory snapshots into SIA-Lite BI (5173).
    """
    base_url = os.getenv("WAREHOUSE_API_URL", "http://127.0.0.1:8020").strip().rstrip("/")
    wh_user = os.getenv("WAREHOUSE_SYNC_USER", "demo_admin").strip()
    wh_pass = os.getenv("WAREHOUSE_SYNC_PASSWORD", "Demo@2026").strip()

    opener = _login_warehouse(base_url, wh_user, wh_pass)
    today = datetime.now(VN_TZ).date()

    # 1. Read Expiry Alerts from 8000 (/api/inventory/analytics/expiry-alerts/)
    expiring_by_loc_sku: dict[tuple[str, str], float] = defaultdict(float)
    expiry_alerts_count = 0
    try:
        exp_data = json.loads(opener.open(f"{base_url}/api/inventory/analytics/expiry-alerts/", timeout=10).read().decode("utf-8"))
        for row in exp_data.get("results") or []:
            loc_c = str(row.get("location_code") or "").upper()
            sku_c = str(row.get("sku") or "").upper()
            qty = float(row.get("available") or row.get("physical") or 0)
            if loc_c and sku_c and qty > 0:
                expiring_by_loc_sku[(loc_c, sku_c)] += qty
                expiry_alerts_count += 1
    except Exception:
        pass

    # 2. Read In-Transit Transfers from 8000 (/api/inventory/analytics/transfers/)
    in_transit_by_loc_sku: dict[tuple[str, str], float] = defaultdict(float)
    transfers_count = 0
    try:
        tr_data = json.loads(opener.open(f"{base_url}/api/inventory/analytics/transfers/", timeout=10).read().decode("utf-8"))
        for item in tr_data.get("results") or []:
            transfers_count += 1
            if str(item.get("status") or "").upper() in ("IN_TRANSIT", "PARTIAL", "APPROVED"):
                dest_c = str(item.get("destination") or "").upper()
                for ln in item.get("lines") or []:
                    sku_c = str(ln.get("sku") or "").upper()
                    qty = float(ln.get("quantity") or 0)
                    if dest_c and sku_c and qty > 0:
                        in_transit_by_loc_sku[(dest_c, sku_c)] += qty
    except Exception:
        pass

    # 3. Read Operational Forecasts count from 8000 (/api/inventory/analytics/forecasts/)
    forecasts_count = 0
    try:
        fc_data = json.loads(opener.open(f"{base_url}/api/inventory/analytics/forecasts/", timeout=10).read().decode("utf-8"))
        forecasts_count = len(fc_data.get("results") or fc_data.get("series") or [])
    except Exception:
        pass

    # 4. Pull live store stock snapshots from 8000 (/api/inventory/analytics/stock/) for matching SIA-Lite stores & SKUs
    stores = list(db.scalars(select(DimStore).where(DimStore.is_active == True)))  # noqa: E712
    products = list(db.scalars(select(DimProduct).where(DimProduct.is_active == True)))  # noqa: E712

    # Build lookup by canonical SKU (both raw SKU like SP001 and POS-prefixed like POS_NGUYENTRUO-DU001 -> DU001)
    updated_positions = 0
    matched_stores: set[str] = set()

    for st in stores:
        loc_code = _store_to_location_code(st.code)
        # Filter products relevant to this store to keep sync fast & accurate
        if st.code.startswith("POS_"):
            prefix = f"{st.code}-"
            cand_products = [p for p in products if p.sku.startswith(prefix) or re.match(r"^SP0\d\d$", p.sku)]
        else:
            cand_products = [p for p in products if not p.sku.startswith("POS_")]

        for prod in cand_products[:25]:
            wh_sku = prod.sku[len(st.code) + 1 :] if prod.sku.startswith(f"{st.code}-") else prod.sku
            qs = urllib_parse.urlencode({"location": loc_code, "sku": wh_sku})
            try:
                snap = json.loads(
                    opener.open(f"{base_url}/api/inventory/analytics/stock/?{qs}", timeout=5).read().decode("utf-8")
                )
            except Exception:
                continue

            avail = float(snap.get("available") or 0)
            phys = float(snap.get("physical") or 0)
            incoming = float(snap.get("transfer_incoming") or 0) + float(snap.get("incoming") or 0)
            in_tr = max(incoming, in_transit_by_loc_sku.get((loc_code.upper(), wh_sku.upper()), 0.0))
            exp_qty = expiring_by_loc_sku.get((loc_code.upper(), wh_sku.upper()), 0.0)

            if phys == 0 and in_tr == 0 and exp_qty == 0:
                continue

            matched_stores.add(st.code)
            existing = db.scalar(
                select(FactInventoryDaily).where(
                    FactInventoryDaily.source_kind == source_kind,
                    FactInventoryDaily.date == today,
                    FactInventoryDaily.location_id == st.id,
                    FactInventoryDaily.product_id == prod.id,
                )
            )
            unit_cost = float(prod.default_unit_cost or 0)
            if existing:
                existing.closing_stock = avail
                existing.in_transit_qty = in_tr
                existing.expiring_soon_qty = exp_qty
                existing.inventory_value = round(avail * unit_cost, 0)
            else:
                db.add(
                    FactInventoryDaily(
                        source_kind=source_kind,
                        date=today,
                        location_id=st.id,
                        product_id=prod.id,
                        opening_stock=phys,
                        quantity_in=0.0,
                        quantity_out=max(0.0, phys - avail),
                        closing_stock=avail,
                        in_transit_qty=in_tr,
                        unit_cost=unit_cost,
                        inventory_value=round(avail * unit_cost, 0),
                        expiring_soon_qty=exp_qty,
                    )
                )
            updated_positions += 1

    summary_note = (
        f"Đồng bộ v0.74 từ Kho 8000 ({base_url}): {updated_positions} vị thế tồn kho "
        f"tại {len(matched_stores)} cửa hàng, {expiry_alerts_count} cảnh báo HSD, "
        f"{transfers_count} phiếu điều chuyển, {forecasts_count} chuỗi dự báo."
    )
    if write_audit_log:
        db.add(
            SyncLog(
                source_name="operational_rest_api",
                source_kind=source_kind,
                actor_username=actor_username,
                records_upserted=updated_positions,
                records_rejected=0,
                status="SUCCESS",
                notes_json=json.dumps([summary_note], ensure_ascii=False),
            )
        )
        db.add(
            ActivityLog(
                actor=actor_username,
                action_type="DATA_IMPORT",
                target_summary="Kho 8000 (v0.74)",
                detail=summary_note[:490],
            )
        )
    db.commit()

    return {
        "status": "OK",
        "warehouse_url": base_url,
        "updated_inventory_positions": updated_positions,
        "synced_stores": sorted(matched_stores),
        "expiry_alerts_read": expiry_alerts_count,
        "transfers_read": transfers_count,
        "forecasts_read": forecasts_count,
    }
