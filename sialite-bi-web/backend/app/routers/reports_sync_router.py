"""Executive Reports (`/api/analytics/reports/`) with Date-Stamped Exports (XLSX, PDF, CSV)
and Data Sync / 2-Way Excel & CSV Import (`/api/analytics/data-sync/`).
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
    ActivityLog,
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
    build_export_filename,
    import_csv_rows,
    import_excel_workbook_bytes,
    render_analytics_excel_workbook,
    render_csv_export,
    render_pdf_report,
    safe_write_project_excel,
)
from ..services.seed_service import active_source_kind, seed_sialite_dataset

router = APIRouter(prefix="/api/analytics", tags=["Reports, Exports & Data Sync"])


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
    cat = str(params.get("category") or "").strip()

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
    anchor_end = max_s or vn_today()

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


def _collect_report_bundle(db: Session, user: AppUser, sc: dict[str, Any]) -> dict[str, Any]:
    caps = build_capabilities(db, user)
    hide_cp = caps["hide_cost_profit"]
    products = {p.id: p for p in db.scalars(select(DimProduct))}
    stores = {s.id: s for s in sc["allowed_stores"]}

    allowed_pids = (
        {pid for pid, p in products.items() if p.category_name.lower() == sc["category"].lower()}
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
    sales_objs = list(db.scalars(s_q.order_by(FactSalesDaily.date)))

    latest_inv_d = (
        db.scalar(
            select(func.max(FactInventoryDaily.date)).where(
                FactInventoryDaily.source_kind == sc["source_kind"],
                FactInventoryDaily.location_id.in_(sc["scoped_ids"]),
                FactInventoryDaily.date <= sc["end_date"],
            )
        )
        or sc["end_date"]
    )
    i_q = select(FactInventoryDaily).where(
        FactInventoryDaily.source_kind == sc["source_kind"],
        FactInventoryDaily.location_id.in_(sc["scoped_ids"]),
        FactInventoryDaily.date == latest_inv_d,
    )
    if allowed_pids is not None:
        i_q = i_q.where(FactInventoryDaily.product_id.in_(allowed_pids))
    inv_objs = list(db.scalars(i_q))

    gross = sum(s.gross_revenue for s in sales_objs)
    disc = sum(s.discount_amount for s in sales_objs)
    net = sum(s.net_revenue for s in sales_objs)
    cogs = sum(s.cogs for s in sales_objs)
    gp = net - cogs
    ords = sum(s.orders_count for s in sales_objs)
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
                    "category": p.category_name,
                    "abc_xyz": f"{p.abc_class}{p.xyz_class}",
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
        "inventory_turnover": round(cogs / max(1.0, end_inv_val), 2) if end_inv_val > 0 and not hide_cp else None,
    }

    top_sku_txt = f"{sku_rows[0]['sku']} ({sku_rows[0]['product_name']})" if sku_rows else "Chưa có"
    report_obj = {
        "title": f"Báo cáo Tổng hợp Bán hàng & Tồn kho ({sc['period_label']})",
        "source_label": sc["source_label"],
        "disclaimer": "Số liệu tổng hợp trực tiếp từ kho dữ liệu phân tích SIA-Lite theo đúng phân quyền cửa hàng.",
        "sections": [
            {
                "heading": "1. Kết quả kinh doanh kỳ phân tích",
                "body": (
                    f"Trong kỳ {sc['period_label']}, tổng doanh thu thuần đạt {net:,.0f} VNĐ trên {ords:,} đơn hoàn tất. "
                    f"Mặt hàng dẫn đầu doanh thu là {top_sku_txt}."
                ).replace(",", "."),
            },
            {
                "heading": "2. Hiện trạng tồn kho & luân chuyển hàng hóa",
                "body": (
                    f"Tổng lượng tồn cuối kỳ ghi nhận {end_inv_u:,.0f} đơn vị trên {len(sku_rows)} mã hàng đang theo dõi. "
                    "Các mã thuộc nhóm AX/AY được ưu tiên duy trì mức phục vụ 98% để phòng ngừa đứt gãy kệ hàng."
                ).replace(",", "."),
            },
        ],
        "recommendations": [
            {
                "priority": "HIGH",
                "category": "Bổ sung tồn kho",
                "title": "Rà soát và phê duyệt các đề xuất đặt hàng chạm ngưỡng ROP",
                "evidence": f"Kỳ dữ liệu {sc['period_label']} tại {sc['selected_location'] or 'toàn chuỗi'}.",
                "boundary_note": "Áp dụng làm tròn theo MOQ và bội số đóng gói của từng nhà cung cấp.",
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
            "sku": products[s.product_id].sku if s.product_id in products else "",
            "quantity_sold": s.quantity_sold,
            "gross_revenue": s.gross_revenue,
            "discount_amount": s.discount_amount,
            "cogs": 0 if hide_cp else s.cogs,
            "orders_count": s.orders_count,
        }
        for s in sales_objs
    ]
    inv_export_rows = [
        {
            "date": i.date.isoformat(),
            "location_code": stores[i.location_id].code if i.location_id in stores else "",
            "sku": products[i.product_id].sku if i.product_id in products else "",
            "opening_stock": i.opening_stock,
            "quantity_in": i.quantity_in,
            "quantity_out": i.quantity_out,
            "closing_stock": i.closing_stock,
            "unit_cost": 0 if hide_cp else i.unit_cost,
            "expiring_soon_qty": i.expiring_soon_qty,
        }
        for i in inv_objs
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
        "overview": "SIA_Lite_Tong_Quan",
        "sales": "SIA_Lite_Ban_Hang",
        "inventory": "SIA_Lite_Ton_Kho",
        "report": "SIA_Lite_Bao_Cao_Tong_Hop",
    }
    base_prefix = prefixes.get(section, "SIA_Lite_Bao_Cao_Tong_Hop")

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

    if export_fmt == "pdf":
        pdf_bytes = render_pdf_report(bundle["report"], bundle["kpis"], bundle["sku_rows"])
        fname = build_export_filename(
            base_prefix,
            start_date=sc["start_date"],
            end_date=sc["end_date"],
            location=sc["selected_location"],
            ext="pdf",
        )
        db.add(ActivityLog(actor=user.username, action_type="EXPORT_REPORT", target_summary=fname, detail="Xuất báo cáo PDF"))
        db.commit()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"},
        )

    if export_fmt == "csv":
        csv_bytes = render_csv_export(bundle["kpis"], bundle["sku_rows"], sc["period_label"], sc["source_label"])
        fname = build_export_filename(
            "SIA_Lite_Du_Lieu_KPI",
            start_date=sc["start_date"],
            end_date=sc["end_date"],
            location=sc["selected_location"],
            ext="csv",
        )
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"},
        )

    return {
        "filters": bundle["filters"],
        "kpis": bundle["kpis"],
        "report": bundle["report"],
    }


@router.get("/data-sync/")
def get_data_sync_logs(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    logs = list(db.scalars(select(SyncLog).order_by(desc(SyncLog.started_at), desc(SyncLog.id)).limit(100)))
    return {
        "excel_file_path": str(DEFAULT_EXCEL_PATH),
        "sync_logs": [
            {
                "id": lg.id,
                "source_name": lg.source_name,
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
        raw_bytes = await upload.read()
        summary = import_excel_workbook_bytes(db, raw_bytes, actor_username=user.username, source_name="excel_upload")
        return {"status": "OK", "summary": summary}

    body = await request.json()
    mode = str(body.get("mode") or "").strip()

    if mode in ("csv_sales", "csv_inventory"):
        csv_text = str(body.get("csv_text") or "")
        summary = import_csv_rows(db, mode=mode, csv_text=csv_text, actor_username=user.username)
        return {"status": "OK", "summary": summary}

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
        return {"status": "OK", "summary": {"path": str(out_path)}}

    if mode == "sync_operational":
        summary = sync_from_teammates(db, actor_username=user.username)
        return {"status": "OK", "summary": summary}

    if mode == "seed_demo":
        days = int(body.get("days") or 400)
        summary = seed_sialite_dataset(db, days=days, actor_username=user.username)
        return {"status": "OK", "summary": summary}

    raise HTTPException(status_code=400, detail=f"Chế độ đồng bộ không hợp lệ: {mode}")
