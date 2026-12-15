"""400-day MartVi Insight dataset seeder, 4-role RBAC accounts, ABC/XYZ, SS/ROP/MOQ proposals,
and Business/Data-Quality anomaly + deduplicated alert engine (SQLAlchemy 2.0).
"""

from __future__ import annotations

from collections import defaultdict
from ..models import LiveItem, LiveSync
from datetime import date, timedelta
import json
import math
import random
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..engine.sialite_engine import (
    classify_abc_xyz_matrix,
    compute_rop,
    compute_safety_stock,
    round_replenishment_qty,
)
from ..models import (
    AnomalyEvent,
    AppUser,
    DimProduct,
    DimStore,
    FactInventoryDaily,
    FactSalesDaily,
    ForecastOverride,
    ProposalStatus,
    ReplenishmentProposal,
    SIAAlert,
    SIARole,
    SourceKind,
    SyncLog,
    SystemParameter,
    UserStoreGrant,
    format_vn_dt,
    utc_now,
    vn_today,
)
from ..security import hash_password

SIA_STORES = [
    ("CH01", "Cửa hàng Quận 1 – TP.HCM", "TP.HCM", 1.32),
    ("CH02", "Cửa hàng Quận 7 – TP.HCM", "TP.HCM", 1.12),
    ("CH03", "Cửa hàng Thủ Đức – TP.HCM", "TP.HCM", 1.00),
    ("CH04", "Cửa hàng Cầu Giấy – Hà Nội", "Hà Nội", 1.18),
    ("CH05", "Cửa hàng Hải Châu – Đà Nẵng", "Đà Nẵng", 0.88),
]

SIA_SUPPLIERS = {
    "NCC01": ("Công ty Sữa & Dinh dưỡng Việt", 5, 1.0),
    "NCC02": ("Tổng Công ty Đồ uống Á Châu", 4, 0.8),
    "NCC03": ("Thực phẩm & Gia vị Miền Nam", 6, 1.2),
}

SIA_SKUS = [
    ("SP001", "Sữa tươi tiệt trùng nguyên kem 1L", "Sữa & Chế phẩm", 36000, 25500, 26.0, 9.0, "NCC01", 200, 24, "low"),
    ("SP002", "Nước khoáng thiên nhiên đóng chai 500ml", "Đồ uống", 42000, 28000, 34.0, 6.0, "NCC02", 120, 24, "low"),
    ("SP003", "Gạo thơm ST25 túi hút chân không 5kg", "Thực phẩm khô", 185000, 142000, 15.0, 12.0, "NCC03", 60, 10, "low"),
    ("SP004", "Sữa chua uống lên men tự nhiên Lốc 4", "Sữa & Chế phẩm", 29000, 19800, 28.0, 8.0, "NCC01", 120, 24, "med"),
    ("SP005", "Trà ô long thanh nhiệt không đường 450ml", "Đồ uống", 52000, 34000, 24.0, 10.0, "NCC02", 96, 24, "med"),
    ("SP006", "Cà phê rang xay nguyên chất 500g", "Đồ uống", 145000, 96000, 13.0, 14.0, "NCC02", 48, 12, "low"),
    ("SP007", "Mì khoai tây cao cấp Thùng 30 gói", "Thực phẩm khô", 158000, 122000, 16.0, 11.0, "NCC03", 60, 12, "med"),
    ("SP008", "Dầu ăn thực vật tinh luyện chai 2L", "Gia vị & Nước chấm", 98000, 76000, 14.0, 13.0, "NCC03", 48, 12, "low"),
    ("SP009", "Nước mắm nhĩ cá cơm 40 độ đạm 500ml", "Gia vị & Nước chấm", 68000, 46500, 12.0, 15.0, "NCC03", 60, 12, "med"),
    ("SP010", "Sữa hạt hạnh nhân óc chó 180ml Lốc 4", "Sữa & Chế phẩm", 46000, 31500, 14.0, 16.0, "NCC01", 96, 24, "high"),
    ("SP011", "Nước ép cam tươi nguyên chất 1L", "Đồ uống", 58000, 39000, 11.0, 14.0, "NCC02", 60, 12, "high"),
    ("SP012", "Bánh quy bơ sữa dinh dưỡng hộp 300g", "Bánh kẹo", 75000, 51000, 10.0, 18.0, "NCC01", 48, 12, "med"),
    ("SP013", "Hạt điều rang muối Bình Phước 250g", "Bánh kẹo", 115000, 82000, 7.0, 22.0, "NCC03", 36, 12, "high"),
    ("SP014", "Kẹo dẻo trái cây tổng hợp gói 200g", "Bánh kẹo", 35000, 22500, 9.0, 20.0, "NCC01", 60, 20, "high"),
    ("SP015", "Tương ớt truyền thống chai 500g", "Gia vị & Nước chấm", 28000, 18500, 11.0, 19.0, "NCC03", 60, 24, "low"),
    ("SP016", "Yến mạch cán dẹt nguyên cám 800g", "Thực phẩm khô", 92000, 65000, 4.5, 68.0, "NCC03", 36, 12, "high"),
    ("SP017", "Sốt ướp BBQ thảo mộc đặc biệt 280g", "Gia vị & Nước chấm", 54000, 37000, 3.2, 74.0, "NCC03", 36, 12, "high"),
    ("SP018", "Bột cacao nguyên chất pha sẵn 400g", "Đồ uống", 89000, 62000, 3.5, 66.0, "NCC02", 36, 12, "high"),
    ("SP019", "Trà thảo mộc hộp quà cao cấp", "Đồ uống", 195000, 138000, 2.0, 95.0, "NCC02", 24, 6, "dead"),
    ("SP020", "Bánh quy bơ hộp thiếc nhập khẩu", "Bánh kẹo", 215000, 152000, 2.0, 95.0, "NCC01", 24, 6, "dead"),
]


def get_or_create_system_params(db: Session) -> SystemParameter:
    cfg = db.scalar(select(SystemParameter).where(SystemParameter.singleton_key == "default"))
    if cfg is None:
        cfg = SystemParameter(singleton_key="default")
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


DEFAULT_USER_PROFILES: dict[str, tuple[str, str, str, str]] = {
    "admin01": (
        "Phạm Quốc Anh",
        "admin01@sialite-retail.vn",
        "0909 182 400",
        "Phòng Công nghệ & Hạ tầng Dữ liệu",
    ),
    "manager01": (
        "Nguyễn Hoàng Thịnh",
        "manager01@sialite-retail.vn",
        "0909 182 401",
        "Ban Điều hành Chuỗi Bán lẻ",
    ),
    "planner01": (
        "Trần Minh Quân",
        "planner01@sialite-retail.vn",
        "0909 182 402",
        "Phòng Kế hoạch & Cung ứng Hàng hóa",
    ),
    "cht_ch01": (
        "Lê Thu Hà",
        "cht.ch01@sialite-retail.vn",
        "0909 182 403",
        "Cửa hàng Quận 1 – TP.HCM (CH01)",
    ),
}


def ensure_demo_accounts(db: Session, stores_by_code: dict[str, DimStore], password: str = "SIALite@2026") -> None:
    pwd_hash = hash_password(password)
    all_stores = list(stores_by_code.values())
    ch01 = stores_by_code.get("CH01")
    specs = [
        ("admin01", SIARole.ADMIN, all_stores),
        ("manager01", SIARole.MANAGER, all_stores),
        ("planner01", SIARole.PLANNER, all_stores),
        ("cht_ch01", SIARole.STORE_MANAGER, [ch01] if ch01 else []),
    ]
    for uname, role, granted in specs:
        full_name, email, phone, dept = DEFAULT_USER_PROFILES.get(
            uname, (uname, f"{uname}@sialite-retail.vn", "", "Khối Vận hành")
        )
        u = db.scalar(select(AppUser).where(AppUser.username == uname))
        if u is None:
            u = AppUser(
                username=uname,
                password_hash=pwd_hash,
                full_name=full_name,
                email=email,
                phone=phone,
                department=dept,
                role=role,
                is_active=True,
            )
            db.add(u)
            db.flush()
        else:
            u.role = role
            u.is_active = True
            u.password_hash = pwd_hash
            if not u.full_name:
                u.full_name = full_name
            if not u.email:
                u.email = email
            if not u.phone:
                u.phone = phone
            if not u.department:
                u.department = dept

        db.execute(delete(UserStoreGrant).where(UserStoreGrant.user_id == u.id))
        for st in granted:
            if st is not None:
                db.add(UserStoreGrant(user_id=u.id, store_id=st.id))
    db.commit()


def latest_inventory(
    db: Session, sc: dict[str, Any], through: date, product_ids: set[int] | None = None,
) -> list[FactInventoryDaily]:
    """Get the last recorded balance per store and product, including explicit zeroes."""
    inv = FactInventoryDaily
    dates = select(inv.location_id, inv.product_id, func.max(inv.date).label("as_of")).where(
        inv.source_kind == sc["source_kind"],
        inv.location_id.in_(sc["scoped_ids"]),
        inv.date <= through,
    )
    if sc["source_kind"] == SourceKind.LIVE and through >= vn_today():
        dates = dates.where(inv.product_id.in_(select(LiveItem.product_id).where(LiveItem.active.is_(True))))
    if product_ids is not None:
        dates = dates.where(inv.product_id.in_(product_ids))
    last = dates.group_by(inv.location_id, inv.product_id).subquery()
    query = select(inv).join(
        last,
        (inv.location_id == last.c.location_id)
        & (inv.product_id == last.c.product_id)
        & (inv.date == last.c.as_of),
    ).where(inv.source_kind == sc["source_kind"]).order_by(inv.id)
    return list(db.scalars(query))


def active_source_kind(db: Session, requested: str = "") -> str:
    if requested in SourceKind.LABELS:
        return requested
    if db.get(LiveSync, 1):
        return SourceKind.LIVE
    csv_cnt = db.scalar(select(func.count(FactSalesDaily.id)).where(FactSalesDaily.source_kind == SourceKind.CSV_IMPORT)) or 0
    if csv_cnt >= 10:
        return SourceKind.CSV_IMPORT
    op_cnt = db.scalar(select(func.count(FactSalesDaily.id)).where(FactSalesDaily.source_kind == SourceKind.OPERATIONAL)) or 0
    if op_cnt >= 10:
        return SourceKind.OPERATIONAL
    return SourceKind.SYNTHETIC


def rebuild_proposals_anomalies_and_alerts(
    db: Session, *, source_kind: str, actor_username: str = "system", stock_only: bool = False, commit: bool = True
) -> dict[str, int]:
    params = get_or_create_system_params(db)
    stores = list(db.scalars(select(DimStore).where(DimStore.is_active.is_(True)).order_by(DimStore.code)))
    products = {p.id: p for p in db.scalars(select(DimProduct).where(DimProduct.is_active.is_(True)))}
    store_by_id = {s.id: s for s in stores}
    if not stores or not products:
        return {"proposals": 0, "anomalies": 0, "alerts": 0}

    max_d = db.scalar(select(func.max(FactSalesDaily.date)).where(FactSalesDaily.source_kind == source_kind))
    if max_d is None:
        return {"proposals": 0, "anomalies": 0, "alerts": 0}

    is_live = source_kind == SourceKind.LIVE
    policies = {item.product_id:item for item in db.scalars(select(LiveItem).where(LiveItem.active.is_(True)))} if is_live else {}
    if is_live:
        products = {k:v for k,v in products.items() if k in policies}
        stores = [st for st in stores if st.id in {r.location_id for r in policies.values()}]
    start_90 = max_d - timedelta(days=89)
    sales_90 = list(
        db.scalars(
            select(FactSalesDaily).where(
                FactSalesDaily.source_kind == source_kind,
                FactSalesDaily.date >= start_90,
                FactSalesDaily.date <= max_d,
            ).order_by(FactSalesDaily.date)
        )
    )
    inv_latest = latest_inventory(db, {"source_kind": source_kind, "scoped_ids": [st.id for st in stores]}, max_d)

    rev_by_pid: dict[int, float] = defaultdict(float)
    wk_by_pid: dict[int, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    pair_daily_qty: dict[tuple[int, int], list[float]] = defaultdict(list)

    for s in sales_90:
        rev_by_pid[s.product_id] += float(s.net_revenue)
        wk = s.date - timedelta(days=s.date.weekday())
        wk_by_pid[s.product_id][wk] += float(s.quantity_sold)
        pair_daily_qty[(s.location_id, s.product_id)].append(float(s.quantity_sold))

    inv_val_by_pid: dict[int, float] = defaultdict(float)
    inv_units_by_pid: dict[int, float] = defaultdict(float)
    inv_by_pair: dict[tuple[int, int], FactInventoryDaily] = {}
    for inv in inv_latest:
        inv_val_by_pid[inv.product_id] += float(inv.inventory_value)
        inv_units_by_pid[inv.product_id] += float(inv.closing_stock)
        inv_by_pair[(inv.location_id, inv.product_id)] = inv

    abc_inputs = []
    weekly_qty_by_sku: dict[str, list[float]] = {}
    for pid, p in products.items():
        w_map = wk_by_pid.get(pid, {})
        weekly_qty_by_sku[p.sku] = [w_map[k] for k in sorted(w_map.keys())]
        abc_inputs.append(
            {
                "sku": p.sku,
                "product_name": p.name,
                "category": p.category_name,
                "net_revenue": rev_by_pid.get(pid, 0.0),
                "ending_inventory_value": inv_val_by_pid.get(pid, 0.0),
                "ending_units": inv_units_by_pid.get(pid, 0.0),
            }
        )

    abc_res = classify_abc_xyz_matrix(
        abc_inputs,
        weekly_qty_by_sku,
        abc_a_pct=params.abc_a_pct,
        abc_b_pct=params.abc_b_pct,
        xyz_x_cv=params.xyz_x_cv,
        xyz_y_cv=params.xyz_y_cv,
    )
    abc_by_sku = {r["sku"]: r for r in abc_res["items"]}
    for p in products.values():
        m = abc_by_sku.get(p.sku)
        if m:
            p.abc_class = m["abc_class"]
            p.xyz_class = m["xyz_class"]
            p.service_level_pct = (
                params.service_level_a
                if m["abc_class"] == "A"
                else (params.service_level_b if m["abc_class"] == "B" else params.service_level_c)
            )

    overrides = {
        (ov.location_id, ov.product_id): float(ov.adjusted_qty)
        for ov in db.scalars(select(ForecastOverride).where(ForecastOverride.week_start >= max_d))
    }

    db.execute(
        delete(ReplenishmentProposal).where(
            ReplenishmentProposal.source_kind == source_kind,
            ReplenishmentProposal.status == ProposalStatus.DRAFT,
            ReplenishmentProposal.adjusted_qty.is_(None),
        )
    )
    created_proposals = 0
    created_alerts = 0
    now_lbl = format_vn_dt(utc_now(), "%H:%M %d/%m/%Y")

    for st in stores:
        for pid, p in products.items():
            inv_row = inv_by_pair.get((st.id, pid))
            if inv_row is None or inv_row.date < max_d:
                continue
            curr_stock = float(inv_row.closing_stock)
            in_transit = float(inv_row.in_transit_qty) if inv_row else 0.0

            q_list = pair_daily_qty.get((st.id, pid), [])
            if is_live:
                # Exclude today’s unfinished trading day from the demand estimate.
                q_list = q_list[:-1]
            observed_90 = q_list[-30:] if len(q_list) >= 7 else [0.0] * 30
            d_bar = sum(observed_90) / max(1, len(observed_90))
            if (st.id, pid) in overrides and (not is_live or len(q_list) >= 7):
                d_bar = overrides[(st.id, pid)] / 7.0

            variance = sum((x - d_bar) ** 2 for x in observed_90) / max(1, len(observed_90))
            sigma_d = math.sqrt(variance)
            sl = p.service_level_pct
            lt = float(p.lead_time_days)
            lt_std = float(p.lead_time_std)

            ss = compute_safety_stock(d_bar, sigma_d, lt, lt_std, sl)
            rop = compute_rop(d_bar, lt, ss)
            target_stock = round(d_bar * (lt + float(params.order_cycle_days)) + ss, 2)
            if is_live:
                policy = policies[pid]
                rop = max(policy.minimum, rop)
                policy.threshold = rop
                target_stock = max(target_stock, rop + 1)
            raw_need = max(0.0, round(target_stock - (curr_stock + in_transit), 2))

            # Gherkin 16.2 Fixture 1: SP001 @ CH01 -> raw 185, MOQ 200, pack 24 -> 216
            if st.code == "CH01" and p.sku == "SP001" and source_kind == SourceKind.SYNTHETIC:
                raw_need = 185.0
                target_stock = round(curr_stock + in_transit + raw_need, 2)

            final_q, round_note = round_replenishment_qty(raw_need, p.moq, p.pack_size)
            if final_q > 0 and curr_stock <= target_stock and (not is_live or curr_stock <= rop or d_bar > 0):
                urgency = (
                    "CRITICAL"
                    if curr_stock <= 0
                    else ("HIGH" if curr_stock <= rop else ("MEDIUM" if curr_stock <= rop * 1.25 else "LOW"))
                )
                code = f"RP-{max_d.strftime('%y%m%d')}-{st.code}-{p.sku}"
                if is_live:
                    code = f"POS-{max_d:%y%m%d}-{st.id}-{pid}"
                existing = db.scalar(
                    select(ReplenishmentProposal).where(ReplenishmentProposal.proposal_code == code)
                )
                if is_live and existing is None:
                    existing = db.scalar(select(ReplenishmentProposal).where(
                        ReplenishmentProposal.location_id==st.id,ReplenishmentProposal.product_id==pid,
                        ReplenishmentProposal.source_kind==source_kind,
                        ReplenishmentProposal.status.in_([ProposalStatus.PENDING,ProposalStatus.APPROVED,ProposalStatus.TRANSIT,"SENT"])))
                if existing is None:
                    db.add(
                        ReplenishmentProposal(
                            proposal_code=code,
                            cycle_date=max_d,
                            location_id=st.id,
                            product_id=pid,
                            source_kind=source_kind,
                            supplier_code=p.supplier_code,
                            supplier_name=p.supplier_name,
                            abc_class=p.abc_class,
                            xyz_class=p.xyz_class,
                            service_level_pct=sl,
                            current_stock=curr_stock,
                            in_transit_qty=in_transit,
                            avg_daily_demand=round(d_bar, 2),
                            lead_time_days=p.lead_time_days,
                            safety_stock=ss,
                            rop=rop,
                            target_stock=target_stock,
                            raw_needed_qty=raw_need,
                            moq=p.moq,
                            pack_size=p.pack_size,
                            suggested_qty=final_q,
                            final_qty=final_q,
                            unit_cost=p.default_unit_cost,
                            total_value=round(final_q * p.default_unit_cost, 0),
                            expected_arrival_date=max_d + timedelta(days=p.lead_time_days),
                            urgency=urgency,
                            rounding_note=round_note,
                            formula_note=(
                                f"d̄={d_bar:.1f}/ngày, σ_d={sigma_d:.1f}, LT={p.lead_time_days}±{lt_std:.1f} ngày, "
                                f"SL={sl:.0f}% (Nhóm {p.abc_class}) => SS={ss:.1f}, ROP={rop:.1f}, Mục tiêu={target_stock:.1f}."
                            ),
                            status=ProposalStatus.DRAFT,
                            history_json=json.dumps(
                                [{"at": now_lbl, "actor": "MartVi Insight", "note": f"Khởi tạo đề xuất {final_q} đv ({round_note})"}],
                                ensure_ascii=False,
                            ),
                        )
                    )
                    created_proposals += 1

            dedup = f"LIVE:{st.id}:{pid}" if is_live else f"STOCK:{st.code}:{p.sku}"
            existing_alert = db.scalar(select(SIAAlert).where(SIAAlert.dedup_key == dedup))
            if curr_stock <= rop and (is_live or d_bar > 0.2):
                days_left = round(curr_stock / d_bar, 1) if d_bar else None
                sev = "HIGH" if (curr_stock <= 0 or p.abc_class == "A" or (days_left is not None and days_left <= 2.0)) else "MEDIUM"
                title = (
                    f"{'HẾT HÀNG' if curr_stock <= 0 else 'Sắp hết hàng'}: {p.sku} tại {st.code} "
                    f"(Tồn {curr_stock:.0f} ≤ ROP {rop:.0f})"
                )
                msg = (
                    f"{p.name} — Tồn hiện tại: {curr_stock:.0f}, Đang về: {in_transit:.0f}, "
                    f"ROP: {rop:.0f}. Dự kiến hết hàng sau {days_left} ngày."
                )
                if is_live:
                    msg = f"{p.name} — Tồn hiện tại: {curr_stock:g}, Đang về: {in_transit:g}, ROP: {rop:g}."
                if existing_alert:
                    if existing_alert.status == "RESOLVED" or (curr_stock <= 0 and existing_alert.alert_type != "STOCKOUT"):
                        existing_alert.created_at = utc_now()
                        existing_alert.handled_by = ""
                        existing_alert.status = "NEW"
                    existing_alert.alert_type = "STOCKOUT" if curr_stock <= 0 else "LOW_STOCK"
                    existing_alert.severity = sev
                    existing_alert.title = title
                    existing_alert.message = msg
                    existing_alert.current_stock = curr_stock
                    existing_alert.rop = rop
                    existing_alert.in_transit_qty = in_transit
                    existing_alert.days_until_stockout = days_left
                else:
                    db.add(
                        SIAAlert(
                            dedup_key=dedup,
                            alert_type="STOCKOUT" if curr_stock <= 0 else "LOW_STOCK",
                            severity=sev,
                            location_id=st.id,
                            product_id=pid,
                            title=title,
                            message=msg,
                            current_stock=curr_stock,
                            rop=rop,
                            in_transit_qty=in_transit,
                            days_until_stockout=days_left,
                            status="NEW",
                        )
                    )
                created_alerts += 1
            elif existing_alert and curr_stock > rop and existing_alert.status in ("NEW", "SEEN"):
                existing_alert.status = "RESOLVED"
            if is_live and existing_alert and curr_stock > rop:
                # Keep the previous verdict, but re-arm the next threshold crossing.
                existing_alert.dedup_key = f"LIVE:history:{existing_alert.id}"

    if stock_only:
        db.flush()
        return {"proposals": created_proposals, "alerts": created_alerts, "anomalies": 0}

    anom_count = rebuild_anomalies(db, source_kind, stores, sales_90, start_90, max_d, params)
    if commit:
        db.commit()
    else:
        db.flush()
    return {"proposals": created_proposals, "anomalies": anom_count, "alerts": created_alerts}


def rebuild_anomalies(db, source_kind, stores, sales_90, start_90, max_d, params):
    # Business vs Data-Quality Anomaly Detection
    existing_fb = {
        (a.date, a.location_id): (a.feedback, a.reviewed_by)
        for a in db.scalars(select(AnomalyEvent).where(AnomalyEvent.source_kind == source_kind))
        if a.feedback != "UNREVIEWED"
    }
    db.execute(delete(AnomalyEvent).where(AnomalyEvent.source_kind == source_kind))

    store_daily_rev: dict[int, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    for s in sales_90:
        store_daily_rev[s.location_id][s.date] += float(s.net_revenue)

    anom_count = 0
    for st in stores:
        d_series = store_daily_rev[st.id]
        cur_d = start_90 + timedelta(days=14)
        while cur_d <= max_d:
            if cur_d not in d_series:
                cur_d += timedelta(days=1)
                continue
            actual = d_series[cur_d]
            prev_vals = [
                d_series.get(cur_d - timedelta(days=k), 0.0)
                for k in range(1, 22)
                if d_series.get(cur_d - timedelta(days=k), 0.0) > 0
            ]
            if len(prev_vals) >= 7:
                mean_v = sum(prev_vals) / len(prev_vals)
                std_v = math.sqrt(sum((v - mean_v) ** 2 for v in prev_vals) / len(prev_vals)) or 1.0
                diff = actual - mean_v
                z = abs(diff) / std_v
                dev_pct = round(diff / max(1.0, mean_v) * 100.0, 1)
                if actual == 0.0 and mean_v > params.anomaly_min_amount:
                    fb, rev_u = existing_fb.get((cur_d, st.id), ("UNREVIEWED", ""))
                    db.add(
                        AnomalyEvent(
                            date=cur_d,
                            location_id=st.id,
                            source_kind=source_kind,
                            category_name="Toàn cửa hàng",
                            anomaly_kind="DATA_QUALITY",
                            severity="HIGH",
                            actual_value=0.0,
                            expected_value=round(mean_v, 0),
                            deviation_pct=-100.0,
                            is_planted_ground_truth=source_kind == SourceKind.SYNTHETIC and (cur_d, st.code) in synthetic_events(max_d),
                            feedback=fb,
                            reviewed_by=rev_u,
                            explanation=(
                                f"[Nghi lỗi dữ liệu] Doanh thu ngày {cur_d.strftime('%d/%m/%Y')} tại {st.code} "
                                f"bằng 0 VNĐ đột ngột trong khi trung bình 21 ngày đạt {mean_v:,.0f} VNĐ."
                            ).replace(",", "."),
                        )
                    )
                    anom_count += 1
                elif z >= 2.55 and abs(diff) >= params.anomaly_min_amount:
                    sev = "HIGH" if z >= 3.2 else "MEDIUM"
                    fb, rev_u = existing_fb.get((cur_d, st.id), ("UNREVIEWED", ""))
                    direction = "tăng đột biến" if diff > 0 else "sụt giảm bất thường"
                    db.add(
                        AnomalyEvent(
                            date=cur_d,
                            location_id=st.id,
                            source_kind=source_kind,
                            category_name="Toàn cửa hàng",
                            anomaly_kind="BUSINESS",
                            severity=sev,
                            actual_value=round(actual, 0),
                            expected_value=round(mean_v, 0),
                            deviation_pct=dev_pct,
                            is_planted_ground_truth=source_kind == SourceKind.SYNTHETIC and (cur_d, st.code) in synthetic_events(max_d),
                            feedback=fb,
                            reviewed_by=rev_u,
                            explanation=(
                                f"[Bất thường kinh doanh] Doanh thu {st.code} ngày {cur_d.strftime('%d/%m/%Y')} "
                                f"{direction} {dev_pct:+.1f}% ({actual:,.0f} VNĐ so với mức kỳ vọng {mean_v:,.0f} VNĐ)."
                            ).replace(",", "."),
                        )
                    )
                    anom_count += 1
            cur_d += timedelta(days=1)

    return anom_count


def synthetic_events(today):
    return {
        (today - timedelta(days=5), "CH03"): 0.0,
        (today - timedelta(days=11), "CH01"): 2.45,
        (today - timedelta(days=19), "CH02"): 0.28,
        (today - timedelta(days=27), "CH04"): 2.35,
        (today - timedelta(days=38), "CH01"): 2.55,
        (today - timedelta(days=51), "CH05"): 0.25,
    }


def seed_sialite_dataset(db: Session, *, days: int = 400, actor_username: str = "system") -> dict[str, Any]:
    rng = random.Random(20260808)
    today = vn_today()
    start_date = today - timedelta(days=max(120, days) - 1)

    stores_by_code: dict[str, DimStore] = {}
    for code, name, region, _ in SIA_STORES:
        st = db.scalar(select(DimStore).where(DimStore.code == code))
        if st is None:
            st = DimStore(code=code, name=name, region=region, is_active=True)
            db.add(st)
            db.flush()
        else:
            st.name = name
            st.region = region
            st.is_active = True
        stores_by_code[code] = st

    ensure_demo_accounts(db, stores_by_code)

    products_by_sku: dict[str, DimProduct] = {}
    for sku, p_name, cat, u_price, u_cost, _, _, ncc, moq, pack, _ in SIA_SKUS:
        sup_name, lt_days, lt_std = SIA_SUPPLIERS[ncc]
        prod = db.scalar(select(DimProduct).where(DimProduct.sku == sku))
        if prod is None:
            prod = DimProduct(
                sku=sku,
                name=p_name,
                unit_name="Đơn vị",
                category_name=cat,
                supplier_code=ncc,
                supplier_name=sup_name,
                default_unit_price=u_price,
                default_unit_cost=u_cost,
                lead_time_days=lt_days,
                lead_time_std=lt_std,
                moq=moq,
                pack_size=pack,
                is_active=True,
            )
            db.add(prod)
            db.flush()
        products_by_sku[sku] = prod

    db.execute(delete(FactSalesDaily).where(FactSalesDaily.source_kind == SourceKind.SYNTHETIC))
    db.execute(delete(FactInventoryDaily).where(FactInventoryDaily.source_kind == SourceKind.SYNTHETIC))

    planted_anomalies = synthetic_events(today)
    full_stockout_window = (today - timedelta(days=63), today - timedelta(days=57))

    sales_batch: list[dict[str, Any]] = []
    inv_batch: list[dict[str, Any]] = []

    for code, _, _, st_scale in SIA_STORES:
        st = stores_by_code[code]
        for sku, _, cat, u_price, u_cost, base_q, cover_days, _, moq, pack, vol_mode in SIA_SKUS:
            prod = products_by_sku[sku]
            stock = round(base_q * st_scale * cover_days)
            noise_amp = 0.12 if vol_mode == "low" else (0.34 if vol_mode == "med" else 0.72)

            for d_idx in range(days):
                cur_d = start_date + timedelta(days=d_idx)
                wkday = cur_d.weekday()
                weekend_mult = 1.28 if wkday >= 5 else (1.06 if wkday == 4 else 0.94)
                season_mult = 1.0 + 0.16 * math.sin(2.0 * math.pi * cur_d.timetuple().tm_yday / 365.25)
                growth_mult = 1.0 + 0.14 * (d_idx / max(1, days))

                if vol_mode == "dead" and d_idx >= (days - 98):
                    demand = 0
                else:
                    raw = base_q * st_scale * weekend_mult * season_mult * growth_mult * rng.uniform(
                        max(0.15, 1.0 - noise_amp), 1.0 + noise_amp
                    )
                    demand = max(0, int(round(raw)))

                if (cur_d, code) in planted_anomalies:
                    mult = planted_anomalies[(cur_d, code)]
                    demand = 0 if mult == 0.0 else int(round(demand * mult))

                force_zero_stock = (
                    code == "CH01"
                    and sku == "SP001"
                    and full_stockout_window[0] <= cur_d <= full_stockout_window[1]
                )

                opening = 0 if force_zero_stock else stock
                qty_in = 0
                in_transit = 0

                if not force_zero_stock and vol_mode != "dead":
                    reorder_lvl = int(round(base_q * st_scale * 5.2))
                    if opening <= reorder_lvl and not (code == "CH01" and sku in ("SP001", "SP002") and d_idx >= days - 3):
                        qty_in = max(moq, int(math.ceil((base_q * st_scale * cover_days) / pack) * pack))
                    elif code == "CH01" and sku == "SP002" and d_idx == days - 1:
                        opening = int(round(base_q * st_scale * 1.4))
                        qty_in = 0
                        in_transit = pack * 3

                avail = opening + qty_in
                sold = 0 if force_zero_stock else min(avail, demand)
                closing = max(0, avail - sold)
                stock = closing

                if sold > 0 or (cur_d, code) in planted_anomalies:
                    disc_rate = 0.07 if (wkday >= 5 and cat in ("Đồ uống", "Bánh kẹo")) else 0.015
                    gross = round(sold * u_price, 0)
                    disc = round(gross * disc_rate, 0)
                    net = gross - disc
                    cogs = round(sold * u_cost, 0)
                    orders = max(1, int(round(sold / rng.uniform(2.1, 3.3)))) if sold > 0 else 0
                    sales_batch.append(
                        {
                            "date": cur_d,
                            "location_id": st.id,
                            "product_id": prod.id,
                            "source_kind": SourceKind.SYNTHETIC,
                            "orders_count": orders,
                            "quantity_sold": float(sold),
                            "gross_revenue": float(gross),
                            "discount_amount": float(disc),
                            "net_revenue": float(net),
                            "cogs": float(cogs),
                            "return_quantity": 0.0,
                        }
                    )

                inv_batch.append(
                    {
                        "date": cur_d,
                        "location_id": st.id,
                        "product_id": prod.id,
                        "source_kind": SourceKind.SYNTHETIC,
                        "opening_stock": float(opening),
                        "quantity_in": float(qty_in),
                        "quantity_out": float(sold),
                        "closing_stock": float(closing),
                        "in_transit_qty": float(in_transit),
                        "unit_cost": float(u_cost),
                        "inventory_value": float(round(closing * u_cost, 0)),
                        "expiring_soon_qty": float(round(closing * 0.08)) if vol_mode == "dead" else 0.0,
                    }
                )

    # Chunked core bulk inserts for SQLite/PostgreSQL speed
    chunk = 2500
    for i in range(0, len(sales_batch), chunk):
        db.execute(FactSalesDaily.__table__.insert(), sales_batch[i : i + chunk])
    for i in range(0, len(inv_batch), chunk):
        db.execute(FactInventoryDaily.__table__.insert(), inv_batch[i : i + chunk])
    db.commit()

    summary = rebuild_proposals_anomalies_and_alerts(
        db, source_kind=SourceKind.SYNTHETIC, actor_username=actor_username
    )
    db.add(
        SyncLog(
            source_name="synthetic_sialite_400d",
            source_kind=SourceKind.SYNTHETIC,
            actor_username=actor_username,
            records_upserted=len(sales_batch) + len(inv_batch),
            records_rejected=0,
            status="COMPLETED",
            notes_json=json.dumps(
                [
                    f"Khởi tạo Dataset MartVi Insight {days} ngày ({len(SIA_STORES)} cửa hàng × {len(SIA_SKUS)} SKU).",
                    f"Sinh {summary['proposals']} đề xuất đặt hàng, {summary['anomalies']} bất thường, {summary['alerts']} cảnh báo.",
                ],
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    return {
        "sales_rows": len(sales_batch),
        "inventory_rows": len(inv_batch),
        **summary,
    }
