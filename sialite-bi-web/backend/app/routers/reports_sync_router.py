"""Executive Reports (`/api/analytics/reports/`) with Date-Stamped Exports (XLSX)
and Data Sync / 2-Way Excel Import (`/api/analytics/data-sync/`).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..config import DEFAULT_EXCEL_PATH
from ..database import get_db
from ..integrations.teammate_connector import sync_from_teammates
from ..models import (
    ActivityLog, CsvChangeSet,
    AppUser,
    DimProduct,
    DimStore,
    FactInventoryDaily,
    FactSalesDaily,
    SIARole,
    SourceKind,
    SyncLog,
    format_vn_dt,
    to_vn_dt,
    vn_today,
)
from ..security import build_capabilities, permitted_stores_for_user, require_user
from ..services.export_service import (
    REPORT_DETAIL_LIMIT,
    build_export_filename,
    import_excel_workbook_bytes,
    render_analytics_excel_workbook,
    safe_write_project_excel,
    sales_unit_prices,
)
from ..engine.sialite_engine import classify_abc_xyz_matrix
from ..models import LiveItem, LiveInvoiceItem
from ..services.seed_service import latest_inventory, get_or_create_system_params, active_source_kind, seed_sialite_dataset

router = APIRouter(prefix="/api/analytics", tags=["Reports, Exports & Data Sync"])


def category_label(name: str) -> str:
    label = name.strip()
    return "Bánh kẹo & Ăn vặt" if label.casefold() in {"bánh kẹo","bánh kẹo & ăn vặt"} else label


def resolve_scope_dates_and_stores(
    db: Session, user: AppUser, params: Any
) -> dict[str, Any]:
    allowed_stores = permitted_stores_for_user(db, user)
    if not allowed_stores:
        raise HTTPException(status_code=403, detail="Tài khoản chưa được gán cửa hàng nào.")
    by_code = {s.code.upper(): s for s in allowed_stores}

    req_loc = str(params.get("location") or "").strip().upper()
    if req_loc:
        if req_loc not in by_code:
            raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập cửa hàng này.")
        scoped_stores = [by_code[req_loc]]
    else:
        scoped_stores = allowed_stores

    scoped_ids = [s.id for s in scoped_stores]
    src = active_source_kind(db, str(params.get("source_kind") or "").strip())
    if src == SourceKind.LIVE:
        personal = [s for s in allowed_stores if s.code.startswith("POS_")]
        if personal:
            allowed_stores = personal
            scoped_stores = [s for s in scoped_stores if s in personal]
            scoped_ids = [s.id for s in scoped_stores]
        elif not params.get("source_kind"):
            src = SourceKind.CSV_IMPORT
    cat = category_label(str(params.get("category") or ""))

    max_s = db.scalar(
        select(func.max(FactSalesDaily.date)).where(
            FactSalesDaily.source_kind == src,
            FactSalesDaily.location_id.in_(scoped_ids),
        )
    )
    min_s = db.scalar(
        select(func.min(FactSalesDaily.date)).where(
            FactSalesDaily.source_kind == src,
            FactSalesDaily.location_id.in_(scoped_ids),
        )
    )
    anchor_end = vn_today() if src == SourceKind.LIVE else (max_s or vn_today())

    preset = str(params.get("preset") or "").strip().lower()
    raw_start = str(params.get("start_date") or "").strip()
    raw_end = str(params.get("end_date") or "").strip()

    if raw_start or raw_end:
        try:
            end_d = date.fromisoformat(raw_end[:10]) if raw_end else anchor_end
        except ValueError:
            end_d = anchor_end
        try:
            start_d = date.fromisoformat(raw_start[:10]) if raw_start else (end_d - timedelta(days=29))
        except ValueError:
            start_d = end_d - timedelta(days=29)
    elif preset == "yesterday":
        start_d = end_d = anchor_end - timedelta(days=1)
    elif preset == "7d":
        end_d = anchor_end
        start_d = anchor_end - timedelta(days=6)
    elif preset == "this_month":
        end_d = anchor_end
        start_d = anchor_end.replace(day=1)
    elif preset == "this_year":
        end_d = anchor_end
        start_d = anchor_end.replace(month=1, day=1)
    else:
        end_d = anchor_end
        start_d = anchor_end - timedelta(days=29)

    if raw_start and raw_end and start_d > end_d:
        raise HTTPException(
            status_code=400,
            detail="Ngày bắt đầu (Từ ngày) không được lớn hơn ngày kết thúc (Đến ngày).",
        )
    if start_d > end_d:
        start_d, end_d = end_d, start_d

    period_days = max(1, (end_d - start_d).days + 1)
    prev_end = start_d - timedelta(days=1)
    prev_start = prev_end - timedelta(days=period_days - 1)

    return {
        "allowed_stores": allowed_stores,
        "scoped_stores": scoped_stores,
        "scoped_ids": scoped_ids,
        "selected_location": req_loc,
        "category": cat,
        "source_kind": src,
        "source_label": SourceKind.LABELS.get(src, src),
        "start_date": start_d,
        "end_date": end_d,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "period_days": period_days,
        "period_label": f"{start_d.strftime('%d/%m/%Y')} – {end_d.strftime('%d/%m/%Y')} · {period_days} ngày",
        "anchor_end": anchor_end,
        "data_min": min_s,
    }


def _scoped_products_for_stores(
    db: Session,
    scoped_stores: list[DimStore],
    scoped_ids: list[int],
    active_only: bool = False,
    src: str = "",
) -> dict[int, DimProduct]:
    """Scope DimProduct strictly to the store(s) being viewed so each 1-to-1 store sees ONLY its own categories & SKUs."""
    q = select(DimProduct)
    if src == SourceKind.LIVE:
        q = q.where(DimProduct.id.in_(select(LiveItem.product_id).where(LiveItem.location_id.in_(scoped_ids))))
    if active_only:
        q = q.where(DimProduct.is_active.is_(True))
    all_prods = list(db.scalars(q.order_by(DimProduct.sku)))
    if not scoped_stores:
        return {}
    scoped_codes = [s.code for s in scoped_stores]
    has_legacy_chain = any(not c.startswith("POS_") for c in scoped_codes)
    if not has_legacy_chain:
        prefixes = tuple(f"{c}-" for c in scoped_codes)
        fact_pids = set(
            db.scalars(
                select(FactInventoryDaily.product_id)
                .where(FactInventoryDaily.location_id.in_(scoped_ids))
                .distinct()
            )
        ) | set(
            db.scalars(
                select(FactSalesDaily.product_id)
                .where(FactSalesDaily.location_id.in_(scoped_ids))
                .distinct()
            )
        )
        return {
            p.id: p
            for p in all_prods
            if p.sku.startswith(prefixes) or p.id in fact_pids
        }
    prefixes = tuple(f"{code}-" for code in scoped_codes if code.startswith("POS_"))
    return {p.id: p for p in all_prods if not p.sku.startswith("POS_") or p.sku.startswith(prefixes)}


def abc_result(db: Session, sc: dict[str, Any]) -> dict[str, Any]:
    params = get_or_create_system_params(db)
    scoped_stores = [s for s in sc["allowed_stores"] if s.id in sc["scoped_ids"]]
    products = _scoped_products_for_stores(db, scoped_stores, sc["scoped_ids"], active_only=sc["source_kind"] != SourceKind.LIVE, src=sc["source_kind"])

    start_90 = sc["anchor_end"] - timedelta(days=89)
    rev_by_pid: dict[int, float] = defaultdict(float)
    wk_by_pid: dict[int, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    for s in db.scalars(
        select(FactSalesDaily).where(
            FactSalesDaily.source_kind == sc["source_kind"],
            FactSalesDaily.location_id.in_(sc["scoped_ids"]),
            FactSalesDaily.date >= start_90,
            FactSalesDaily.date <= sc["anchor_end"],
        )
    ):
        rev_by_pid[s.product_id] += s.net_revenue
        wk_by_pid[s.product_id][s.date - timedelta(days=s.date.weekday())] += s.quantity_sold

    inv_u: dict[int, float] = defaultdict(float)
    inv_v: dict[int, float] = defaultdict(float)
    for i in latest_inventory(db, sc, sc["anchor_end"], set(products)):
        inv_u[i.product_id] += i.closing_stock
        inv_v[i.product_id] += i.inventory_value

    weekly_qty_by_sku = {
        p.sku: [wk_by_pid[pid][k] for k in sorted(wk_by_pid[pid].keys())]
        for pid, p in products.items()
    }
    inputs = [
        {
            "sku": p.sku,
            "product_name": p.name,
            "category": category_label(p.category_name),
            "net_revenue": rev_by_pid.get(pid, 0.0),
            "ending_units": inv_u.get(pid, 0.0),
            "ending_inventory_value": inv_v.get(pid, 0.0),
        }
        for pid, p in products.items()
    ]
    return classify_abc_xyz_matrix(
        inputs,
        weekly_qty_by_sku,
        abc_a_pct=params.abc_a_pct,
        abc_b_pct=params.abc_b_pct,
        xyz_x_cv=params.xyz_x_cv,
        xyz_y_cv=params.xyz_y_cv,
    )


def abc_codes(db: Session, sc: dict[str, Any]) -> dict[str, str]:
    return {item["sku"]: item["abc_xyz"] for item in abc_result(db, sc)["items"]}


def scoped_order_counts(db,sc,rows,allowed_pids):
    if sc["source_kind"] != SourceKind.LIVE or allowed_pids is None or not rows:
        return {r.id:r.orders_count for r in rows}
    # Count an invoice once within the selected categories, even if its first item was filtered out.
    from collections import Counter
    dates = [r.date for r in rows]
    invoices = db.execute(select(LiveInvoiceItem.sold_on,LiveInvoiceItem.location_id,func.min(LiveInvoiceItem.product_id))
        .where(LiveInvoiceItem.sold_on.between(min(dates),max(dates)),
               LiveInvoiceItem.location_id.in_(sc["scoped_ids"]),LiveInvoiceItem.product_id.in_(allowed_pids))
        .group_by(LiveInvoiceItem.invoice_id,LiveInvoiceItem.sold_on,LiveInvoiceItem.location_id))
    counts = Counter(tuple(row) for row in invoices)
    return {r.id:counts[r.date,r.location_id,r.product_id] for r in rows}


def inventory_history(db, sc, allowed_pids, stores, products):
    if sc["source_kind"] == SourceKind.LIVE and sc["end_date"] >= vn_today():
        active = set(db.scalars(select(LiveItem.product_id).where(LiveItem.active.is_(True))))
        allowed_pids = active if allowed_pids is None else active & allowed_pids
    inv_q = select(FactInventoryDaily).where(
        FactInventoryDaily.source_kind == sc["source_kind"],
        FactInventoryDaily.location_id.in_(sc["scoped_ids"]),
        FactInventoryDaily.date >= sc["start_date"],
        FactInventoryDaily.date <= sc["end_date"],
    )
    if allowed_pids is not None:
        inv_q = inv_q.where(FactInventoryDaily.product_id.in_(allowed_pids))
    # Each daily feed may contain updates for only some stores or items.
    balances = {
        (row.location_id, row.product_id): row
        for row in latest_inventory(db, sc, sc["start_date"] - timedelta(days=1), allowed_pids)
    }
    changes = defaultdict(list)
    inventory_gaps = []
    for row in db.scalars(inv_q):
        difference = row.closing_stock - (row.opening_stock + row.quantity_in - row.quantity_out)
        if abs(difference) > 0.0001:
            inventory_gaps.append(f"{row.date:%d/%m} {stores[row.location_id].code} {products[row.product_id].sku if row.product_id in products else row.product_id} ({difference:+g})")
        changes[row.date].append(row)

    inv_by_day = {}
    for offset in range(sc["period_days"]):
        day = sc["start_date"] + timedelta(days=offset)
        for row in changes.get(day, ()):
            balances[row.location_id, row.product_id] = row
        if balances:
            rows = balances.values()
            inv_by_day[day] = (
                sum(row.closing_stock for row in rows),
                sum(row.inventory_value for row in rows),
                len(rows),
                sum(row.closing_stock <= 0 for row in rows),
            )
    average = sum(day[1] for day in inv_by_day.values()) / len(inv_by_day) if inv_by_day else 0
    return balances, inv_by_day, inventory_gaps, average


def _collect_report_bundle(db: Session, user: AppUser, sc: dict[str, Any]) -> dict[str, Any]:
    caps = build_capabilities(db, user)
    hide_cp = caps["hide_cost_profit"]
    products = {p.id: p for p in db.scalars(select(DimProduct))}
    stores = {s.id: s for s in sc["allowed_stores"]}

    allowed_pids = (
        {pid for pid, p in products.items() if category_label(p.category_name).lower() == sc["category"].lower()}
        if sc["category"]
        else None
    )

    s_q = select(FactSalesDaily).where(
        FactSalesDaily.source_kind == sc["source_kind"],
        FactSalesDaily.location_id.in_(sc["scoped_ids"]),
        FactSalesDaily.date >= sc["start_date"],
        FactSalesDaily.date <= sc["end_date"],
    )
    if allowed_pids is not None:
        s_q = s_q.where(FactSalesDaily.product_id.in_(allowed_pids))
    sales_objs = list(db.scalars(s_q.order_by(FactSalesDaily.date, FactSalesDaily.id)))

    balances, _, gaps, average = inventory_history(db, sc, allowed_pids, stores, products)
    inv_objs = sorted(balances.values(), key=lambda row: (row.location_id, row.product_id))

    gross = sum(s.gross_revenue for s in sales_objs)
    disc = sum(s.discount_amount for s in sales_objs)
    net = sum(s.net_revenue for s in sales_objs)
    cogs = sum(s.cogs for s in sales_objs)
    gp = net - cogs
    order_counts = scoped_order_counts(db,sc,sales_objs,allowed_pids)
    ords = sum(order_counts.values())
    end_inv_val = sum(i.inventory_value for i in inv_objs)
    end_inv_u = sum(i.closing_stock for i in inv_objs)

    sku_sales: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for s in sales_objs:
        b = sku_sales[s.product_id]
        b[0] += s.quantity_sold
        b[1] += s.net_revenue
        b[2] += s.net_revenue - s.cogs

    inv_by_pid: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for i in inv_objs:
        inv_by_pid[i.product_id][0] += i.closing_stock
        inv_by_pid[i.product_id][1] += i.inventory_value

    codes = abc_codes(db, sc)
    sku_rows = []
    for pid, p in products.items():
        if allowed_pids is not None and pid not in allowed_pids:
            continue
        u_sold, n_rev, g_prof = sku_sales[pid]
        cl_u, cl_val = inv_by_pid[pid]
        if u_sold > 0 or cl_u > 0:
            sku_rows.append(
                {
                    "sku": p.sku,
                    "product_name": p.name,
                    "category": category_label(p.category_name),
                    "abc_xyz": codes.get(p.sku, "—"),
                    "units_sold": round(u_sold, 0),
                    "net_revenue": round(n_rev, 0),
                    "gross_profit": None if hide_cp else round(g_prof, 0),
                    "closing_stock": round(cl_u, 0),
                    "inventory_value": None if hide_cp else round(cl_val, 0),
                }
            )
    sku_rows.sort(key=lambda r: r["net_revenue"], reverse=True)

    kpis = {
        "gross_revenue": round(gross, 0),
        "discount_amount": round(disc, 0),
        "net_revenue": round(net, 0),
        "cogs": None if hide_cp else round(cogs, 0),
        "gross_profit": None if hide_cp else round(gp, 0),
        "gross_margin_pct": None if hide_cp or net <= 0 else round(gp / net * 100.0, 2),
        "valid_orders": ords,
        "aov": round(net / ords, 0) if ords > 0 else None,
        "ending_inventory_value": None if hide_cp else round(end_inv_val, 0),
        "ending_inventory_units": round(end_inv_u, 0),
        "inventory_turnover": round(cogs / average, 2) if average > 0 and not hide_cp else None,
    }

    refund = round(gross - disc - net)
    return_note = f" Ước tính đã trừ {refund:,.0f} đồng hoàn trả sau chiết khấu." if refund > 0 else ""
    stock_note = f" Có {len(gaps)} dòng lệch cân đối kho cần kiểm tra." if gaps else ""
    top_sku_txt = f"{sku_rows[0]['sku']} ({sku_rows[0]['product_name']})" if sku_rows else "Chưa có"
    report_obj = {
        "title": f"Báo cáo Tổng hợp Bán hàng & Tồn kho ({sc['period_label']})",
        "source_label": sc["source_label"],
        "disclaimer": "Số liệu tổng hợp trực tiếp từ kho dữ liệu phân tích MartVi Insight theo đúng phân quyền cửa hàng.",
        "sections": [
            {
                "heading": "1. Kết quả kinh doanh kỳ phân tích",
                "body": (
                    f"Trong kỳ {sc['period_label']}. Tổng doanh thu thuần đạt {net:,.0f} VNĐ trên {ords:,} đơn hoàn tất. "
                    f"Mặt hàng dẫn đầu doanh thu là {top_sku_txt}.{return_note}"
                ).replace(",", "."),
            },
            {
                "heading": "2. Hiện trạng tồn kho & luân chuyển hàng hóa",
                "body": (
                    f"Tổng lượng tồn cuối kỳ ghi nhận {end_inv_u:,.0f} đơn vị trên {sum(1 for units, _ in inv_by_pid.values() if units > 0)} mã hàng còn tồn. "
                    f"Tồn cuối kỳ được giữ theo nguồn.{stock_note}"
                ).replace(",", "."),
            },
        ],
        "recommendations": [
            {
                "priority": "HIGH",
                "category": "Bổ sung tồn kho",
                "title": "Rà soát và phê duyệt các đề xuất đặt hàng chạm ngưỡng đặt thêm",
                "evidence": f"Kỳ dữ liệu {sc['period_label']} tại {sc['selected_location'] or 'toàn chuỗi'}.",
                "boundary_note": "Áp dụng làm tròn theo số lượng đặt tối thiểu và bội số đóng gói của từng nhà cung cấp.",
            },
            {
                "priority": "MEDIUM",
                "category": "Tối ưu vốn tồn",
                "title": "Xử lý khuyến mãi xả tồn cho các mã không phát sinh doanh số trên 90 ngày",
                "evidence": "Giải phóng diện tích trưng bày cho nhóm chủ lực A.",
                "boundary_note": "Cần Quản lý chuỗi xác nhận mức chiết khấu trước khi áp dụng.",
            },
        ],
    }

    sales_export_rows = [
        {
            "date": s.date.isoformat(),
            "store_code": stores[s.location_id].code if s.location_id in stores else "",
            "product_name": products[s.product_id].name if s.product_id in products else "",
            "sku": products[s.product_id].sku if s.product_id in products else "",
            "quantity_sold": s.quantity_sold,
            "return_quantity": s.return_quantity or 0,
            "gross_revenue": s.gross_revenue,
            "discount_amount": s.discount_amount,
            "cogs": 0 if hide_cp else s.cogs,
            "orders_count": order_counts[s.id],
        }
        for s in sales_objs[:REPORT_DETAIL_LIMIT]
    ]
    inv_export_rows = [
        {
            "date": i.date.isoformat(),
            "location_code": stores[i.location_id].code if i.location_id in stores else "",
            "product_name": products[i.product_id].name if i.product_id in products else "",
            "sku": products[i.product_id].sku if i.product_id in products else "",
            "opening_stock": i.opening_stock,
            "quantity_in": i.quantity_in,
            "quantity_out": i.quantity_out,
            "closing_stock": i.closing_stock,
            "unit_cost": 0 if hide_cp else i.unit_cost,
            "expiring_soon_qty": i.expiring_soon_qty,
            "lots": i.lots or None, "unit_name": i.unit_name or None,
        }
        for i in inv_objs[:REPORT_DETAIL_LIMIT]
    ]

    return {
        "filters": {
            "selected_location": sc["selected_location"],
            "category": sc["category"],
            "source_kind": sc["source_kind"],
            "source_label": sc["source_label"],
            "start_date": sc["start_date"].isoformat(),
            "end_date": sc["end_date"].isoformat(),
            "period_days": sc["period_days"],
            "period_label": sc["period_label"],
        },
        "kpis": kpis,
        "report": report_obj,
        "sku_rows": sku_rows,
        "sales_rows": sales_export_rows,
        "inv_rows": inv_export_rows,
        "detail_counts": {"sales": len(sales_objs), "inventory": len(inv_objs)},
        "hide_cost_profit": hide_cp,
    }


def _preview_sheets(bundle: dict[str, Any]) -> dict[str, Any]:
    """Only expose workbook fields, with restricted columns omitted entirely."""
    hide = bundle["hide_cost_profit"]
    sales = []
    for row in bundle["sales_rows"]:
        price, cost = sales_unit_prices(row)
        item = {key: value for key, value in row.items() if key not in ("gross_revenue", "cogs")}
        item["unit_price"] = price
        if not hide:
            item["unit_cost"] = cost
        sales.append(item)

    return {
        "sku": [
            {k: v for k, v in row.items() if not hide or k not in ("gross_profit", "inventory_value")}
            for row in bundle["sku_rows"]
        ],
        "sales": sales,
        "inventory": [
            {k: v for k, v in row.items() if not hide or k != "unit_cost"}
            for row in bundle["inv_rows"]
        ],
        "counts": bundle["detail_counts"],
    }


@router.get("/reports/")
def analytics_reports(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
):
    sc = resolve_scope_dates_and_stores(db, user, request.query_params)
    bundle = _collect_report_bundle(db, user, sc)

    export_fmt = str(request.query_params.get("export") or "").strip().lower()
    section = str(request.query_params.get("section") or "").strip().lower()
    prefixes = {
        "overview": "MartVi_Insight_Tong_Quan",
        "sales": "MartVi_Insight_Ban_Hang",
        "inventory": "MartVi_Insight_Ton_Kho",
        "report": "MartVi_Insight_Bao_Cao_Tong_Hop",
    }
    base_prefix = prefixes.get(section, "MartVi_Insight_Bao_Cao_Tong_Hop")

    if export_fmt in ("xlsx", "excel"):
        xlsx_bytes = render_analytics_excel_workbook(
            period_label=sc["period_label"],
            source_label=sc["source_label"],
            sku_rows=bundle["sku_rows"],
            sales_rows=bundle["sales_rows"],
            inv_rows=bundle["inv_rows"],
        )
        fname = build_export_filename(
            base_prefix,
            start_date=sc["start_date"],
            end_date=sc["end_date"],
            location=sc["selected_location"],
            ext="xlsx",
        )
        db.add(ActivityLog(actor=user.username, action_type="EXPORT_REPORT", target_summary=fname, detail="Xuất sổ Excel phân tích"))
        db.commit()
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"},
        )

    if export_fmt:
        raise HTTPException(400, "Chỉ hỗ trợ xuất Excel (.xlsx).")

    return {
        **({"sheets": _preview_sheets(bundle)} if request.query_params.get("preview") == "1" else {}),
        "filters": bundle["filters"],
        "kpis": bundle["kpis"],
        "report": bundle["report"],
    }


@router.get("/data-sync/")
def get_data_sync_logs(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    if _user.role != SIARole.ADMIN:
        raise HTTPException(403, "Cần quyền quản trị để xem lịch sử đồng bộ.")
    undo_ids = set(db.scalars(select(CsvChangeSet.log_id)))
    logs = list(db.scalars(select(SyncLog).order_by(desc(SyncLog.started_at), desc(SyncLog.id)).limit(100)))
    return {
        "sync_logs": [
            {
                "id": lg.id,
                "source_name": lg.source_name,
                "can_undo": lg.id in undo_ids,
                "source_kind": lg.source_kind,
                "actor__username": lg.actor_username,
                "records_upserted": lg.records_upserted,
                "records_rejected": lg.records_rejected,
                "status": lg.status,
                "notes": json.loads(lg.notes_json or "[]"),
                "started_at": to_vn_dt(lg.started_at).isoformat(),
                "started_at_label": format_vn_dt(lg.started_at),
            }
            for lg in logs
        ],
    }


@router.post("/data-sync/")
async def post_data_sync(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    if user.role != SIARole.ADMIN:
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên (Admin) mới được nạp và đồng bộ dữ liệu.")

    ctype = request.headers.get("content-type", "")
    if "multipart/form-data" in ctype:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(status_code=400, detail="Chưa đính kèm tệp Excel (.xlsx).")
        if not (upload.filename or "").lower().endswith(".xlsx"):
            raise HTTPException(400, "Chỉ hỗ trợ tệp Excel (.xlsx).")
        raw_bytes = await upload.read()
        summary = import_excel_workbook_bytes(db, raw_bytes, actor_username=user.username, source_name="excel_upload", preview=form.get("preview") == "1")
        return {"status": "OK", "summary": summary}

    body = await request.json()
    mode = str(body.get("mode") or "").strip()

    if mode == "undo_import":
        from ..services.seed_service import rebuild_proposals_anomalies_and_alerts
        log_id = body.get("log_id")
        if type(log_id) is not int:
            raise HTTPException(400, "Mã lần nạp không hợp lệ.")
        log = db.get(SyncLog, log_id)
        batch = db.get(CsvChangeSet, log_id)
        if not batch or not log or log.status != "COMPLETED":
            raise HTTPException(409, "Không thể hoàn tác lần nạp này.")
        model = FactSalesDaily if log.source_name == "csv_sales" else FactInventoryDaily
        records = json.loads(batch.changes)
        for entry in records:
            row = db.get(model, entry["id"])
            if (not row or row.date.isoformat() != entry["date"] or row.location_id != entry["store"]
                    or row.product_id != entry["product"] or row.source_kind != log.source_kind
                    or any(getattr(row, field) != value for field, value in entry["after"].items())):
                db.rollback()
                raise HTTPException(409, "Dữ liệu đã được cập nhật sau lần nạp này. Chưa hoàn tác dòng nào.")
            if entry["before"] is None:
                db.delete(row)
            else:
                for field, value in entry["before"].items():
                    setattr(row, field, value)
        log.status = "REVERTED"
        db.delete(batch)
        db.add(ActivityLog(actor=user.username,action_type="UNDO_CSV",target_summary=str(log_id),detail=f"Hoàn tác {len(records)} dòng dữ liệu"))
        db.flush()
        rebuild_proposals_anomalies_and_alerts(db,source_kind=log.source_kind,actor_username=user.username,commit=False)
        db.commit()
        return {"status":"OK","reverted":len(records)}

    if mode == "sync_project_excel":
        if not DEFAULT_EXCEL_PATH.exists():
            sc = resolve_scope_dates_and_stores(db, user, {})
            bundle = _collect_report_bundle(db, user, sc)
            xlsx_bytes = render_analytics_excel_workbook(
                period_label=sc["period_label"],
                source_label=sc["source_label"],
                sku_rows=bundle["sku_rows"],
                sales_rows=bundle["sales_rows"],
                inv_rows=bundle["inv_rows"],
            )
            safe_write_project_excel(xlsx_bytes)
        summary = import_excel_workbook_bytes(
            db, DEFAULT_EXCEL_PATH.read_bytes(), actor_username=user.username, source_name="project_excel"
        )
        return {"status": "OK", "summary": summary}

    if mode == "export_project_excel":
        sc = resolve_scope_dates_and_stores(db, user, {})
        bundle = _collect_report_bundle(db, user, sc)
        xlsx_bytes = render_analytics_excel_workbook(
            period_label=sc["period_label"],
            source_label=sc["source_label"],
            sku_rows=bundle["sku_rows"],
            sales_rows=bundle["sales_rows"],
            inv_rows=bundle["inv_rows"],
        )
        out_path = safe_write_project_excel(xlsx_bytes)
        return {"status": "OK", "summary": {"saved": True}}

    if mode == "sync_operational":
        from ..services.live_store import enabled, sync_live
        if enabled():
            try:
                return {"status":"OK","summary":sync_live(db,force=True)}
            except Exception as exc:
                db.rollback()
                raise HTTPException(503,"Không thể đối soát quầy và kho. Dữ liệu cũ vẫn được giữ. Vui lòng thử lại.") from exc
        summary = sync_from_teammates(db, actor_username=user.username)
        return {"status": "OK", "summary": summary}

    if mode == "seed_demo":
        days = int(body.get("days") or 400)
        summary = seed_sialite_dataset(db, days=days, actor_username=user.username)
        return {"status": "OK", "summary": summary}

    raise HTTPException(status_code=400, detail=f"Chế độ đồng bộ không hợp lệ: {mode}")
