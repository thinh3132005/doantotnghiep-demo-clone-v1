"""MartVi Insight Domain Engine: Section 9 Formulas, Weekly Forecasting (P10/P50/P90 + SHAP),
ABC/XYZ 9-Box, Safety Stock/ROP/MOQ Replenishment, Policy Backtest, and NLQ-to-View-SQL.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import math
import re
import unicodedata
from typing import Any


from statistics import median

# Gregorian holidays and the first day of Tet in the supported sample years.
TET = {date(2025, 1, 29), date(2026, 2, 17), date(2027, 2, 6)}


def strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn").lower()


def safe_pct_change(current: float, previous: float) -> float | None:
    """BR-SA-08: (Current - Previous) / Previous * 100; denominator == 0 -> None ('N/A')."""
    if previous == 0 or not math.isfinite(previous):
        return None
    return round((current - previous) / abs(previous) * 100.0, 2)


def service_level_to_z(service_level_pct: float) -> float:
    """BR-INV-06: Z factor for service level (98% -> 2.05, 95% -> 1.65, 90% -> 1.28)."""
    sl = round(float(service_level_pct), 1)
    if abs(sl - 98.0) < 0.15:
        return 2.05
    if abs(sl - 95.0) < 0.15:
        return 1.65
    if abs(sl - 90.0) < 0.15:
        return 1.28
    if sl >= 99.0:
        return 2.33
    if sl <= 80.0:
        return 0.84
    # Smooth linear interpolation between anchor points
    anchors = [(80.0, 0.84), (85.0, 1.04), (90.0, 1.28), (95.0, 1.65), (98.0, 2.05), (99.0, 2.33)]
    for (p0, z0), (p1, z1) in zip(anchors, anchors[1:]):
        if p0 <= sl <= p1:
            return round(z0 + (sl - p0) / (p1 - p0) * (z1 - z0), 3)
    return 1.65


def compute_safety_stock(
    avg_daily_demand: float,
    demand_std: float,
    lead_time_days: float,
    lead_time_std: float,
    service_level_pct: float = 95.0,
) -> float:
    """BR-INV-06: SS = Z * sqrt(LT * sigma_d^2 + d_bar^2 * sigma_LT^2)."""
    z = service_level_to_z(service_level_pct)
    d_bar = max(0.0, float(avg_daily_demand))
    sig_d = max(0.0, float(demand_std))
    lt = max(0.0, float(lead_time_days))
    sig_lt = max(0.0, float(lead_time_std))
    variance = lt * (sig_d ** 2) + (d_bar ** 2) * (sig_lt ** 2)
    return round(z * math.sqrt(max(0.0, variance)), 2)


def compute_rop(avg_daily_demand: float, lead_time_days: float, safety_stock: float) -> float:
    """BR-INV-07: ROP = Forecast demand during Lead Time + Safety Stock."""
    return round(max(0.0, float(avg_daily_demand)) * max(0.0, float(lead_time_days)) + max(0.0, float(safety_stock)), 2)


def round_replenishment_qty(raw_qty: float, moq: int, pack_size: int) -> tuple[int, str]:
    """BR-INV-08 & Gherkin 16.2: Apply MOQ minimum then round UP to pack_size multiple."""
    if raw_qty <= 0.001:
        return 0, "Tồn hiện tại và hàng đang về đã đáp ứng đủ mức mục tiêu"
    eff_moq = max(1, int(moq or 1))
    eff_pack = max(1, int(pack_size or 1))
    after_moq = max(float(raw_qty), float(eff_moq))
    rounded = int(math.ceil(after_moq / eff_pack) * eff_pack)
    if rounded != int(round(raw_qty)):
        return rounded, f"Làm tròn theo MOQ {eff_moq} và bội số {eff_pack}"
    return rounded, f"Đạt chuẩn MOQ {eff_moq} và bội số {eff_pack}"


def compute_wape_and_bias(actuals: list[float], preds: list[float]) -> tuple[float | None, float | None]:
    """BR-AI-01: WAPE = sum(|A - F|) / sum(A) * 100; Bias = sum(F - A) / sum(A) * 100."""
    denom = sum(max(0.0, float(a)) for a in actuals)
    if denom <= 0:
        return None, None
    abs_err = sum(abs(float(a) - float(f)) for a, f in zip(actuals, preds))
    signed_err = sum(float(f) - float(a) for a, f in zip(actuals, preds))
    return round(abs_err / denom * 100.0, 2), round(signed_err / denom * 100.0, 2)


POLICY_MATRIX_9BOX = {
    "AX": ("Tự động đặt hàng định kỳ, tồn kho tinh gọn JIT, mức phục vụ 98%", "success"),
    "AY": ("Theo dõi sát mùa vụ, dự báo AI hàng tuần, mức phục vụ 98%", "success"),
    "AZ": ("Đệm tồn kho an toàn cao, rà soát tay bởi Planner mỗi tuần, mức phục vụ 98%", "warning"),
    "BX": ("Đặt hàng tự động theo điểm ROP chuẩn, mức phục vụ 95%", "info"),
    "BY": ("Kết hợp dự báo mùa vụ & chu kỳ đặt hàng 7 ngày, mức phục vụ 95%", "info"),
    "BZ": ("Kiểm soát MOQ chặt, tránh ôm lô lớn, mức phục vụ 95%", "warning"),
    "CX": ("Đặt hàng gom lô chu kỳ dài để giảm chi phí vận hành, mức phục vụ 90%", "light"),
    "CY": ("Duy trì tồn tối thiểu theo ROP, ưu tiên giải phóng kệ, mức phục vụ 90%", "light"),
    "CZ": ("Ứng viên cắt giảm danh mục hoặc chỉ nhập theo đơn thực tế, mức phục vụ 90%", "error"),
}


def classify_abc_xyz_matrix(
    sku_items: list[dict[str, Any]],
    weekly_qty_by_sku: dict[str, list[float]],
    *,
    abc_a_pct: float = 80.0,
    abc_b_pct: float = 95.0,
    xyz_x_cv: float = 0.50,
    xyz_y_cv: float = 1.00,
) -> dict[str, Any]:
    """M08 (SEG-01, SEG-02): Compute ABC (revenue) x XYZ (demand CV) 9-box matrix."""
    sorted_skus = sorted(sku_items, key=lambda x: float(x.get("net_revenue") or 0), reverse=True)
    total_rev = sum(max(0.0, float(x.get("net_revenue") or 0)) for x in sorted_skus)
    total_inv = sum(max(0.0, float(x.get("ending_inventory_value") or 0)) for x in sorted_skus)

    cum_rev = 0.0
    classified = []
    cells_agg: dict[str, dict[str, Any]] = {
        f"{a}{x}": {"cell": f"{a}{x}", "abc": a, "xyz": x, "sku_count": 0, "net_revenue": 0.0, "inventory_value": 0.0, "skus": []}
        for a in ("A", "B", "C")
        for x in ("X", "Y", "Z")
    }

    for idx, item in enumerate(sorted_skus):
        rev = max(0.0, float(item.get("net_revenue") or 0))
        inv_v = max(0.0, float(item.get("ending_inventory_value") or 0))
        prev_share = (cum_rev / total_rev * 100.0) if total_rev > 0 else 100.0
        cum_rev += rev
        cum_share = (cum_rev / total_rev * 100.0) if total_rev > 0 else 0.0

        if idx == 0 or prev_share < abc_a_pct:
            abc = "A"
        elif prev_share < abc_b_pct:
            abc = "B"
        else:
            abc = "C"

        w_series = [q for q in weekly_qty_by_sku.get(item["sku"], []) if q >= 0]
        if len(w_series) >= 2 and sum(w_series) > 0:
            mean_q = sum(w_series) / len(w_series)
            std_q = math.sqrt(sum((q - mean_q) ** 2 for q in w_series) / len(w_series))
            cv = std_q / mean_q if mean_q > 0 else 9.99
        else:
            mean_q = sum(w_series) if w_series else 0.0
            std_q = 0.0
            cv = 1.50

        if cv <= xyz_x_cv:
            xyz = "X"
        elif cv <= xyz_y_cv:
            xyz = "Y"
        else:
            xyz = "Z"

        cell_code = f"{abc}{xyz}"
        policy_text, badge_tone = POLICY_MATRIX_9BOX[cell_code]
        enriched = {
            **item,
            "abc_class": abc,
            "xyz_class": xyz,
            "abc_xyz": cell_code,
            "cv": round(cv, 3),
            "weekly_mean_qty": round(mean_q, 2),
            "weekly_std_qty": round(std_q, 2),
            "revenue_share_pct": round((rev / total_rev * 100.0) if total_rev > 0 else 0.0, 2),
            "cumulative_share_pct": round(cum_share, 2),
            "policy_recommendation": policy_text,
            "badge_tone": badge_tone,
        }
        classified.append(enriched)

        c_bucket = cells_agg[cell_code]
        c_bucket["sku_count"] += 1
        c_bucket["net_revenue"] += rev
        c_bucket["inventory_value"] += inv_v
        c_bucket["skus"].append(item["sku"])

    cells_list = []
    for code in ("AX", "AY", "AZ", "BX", "BY", "BZ", "CX", "CY", "CZ"):
        b = cells_agg[code]
        pol, tone = POLICY_MATRIX_9BOX[code]
        cells_list.append(
            {
                "cell": code,
                "abc": b["abc"],
                "xyz": b["xyz"],
                "sku_count": b["sku_count"],
                "revenue_share_pct": round((b["net_revenue"] / total_rev * 100.0) if total_rev > 0 else 0.0, 1),
                "inventory_share_pct": round((b["inventory_value"] / total_inv * 100.0) if total_inv > 0 else 0.0, 1),
                "net_revenue": round(b["net_revenue"], 0),
                "inventory_value": round(b["inventory_value"], 0),
                "sample_skus": b["skus"][:6],
                "policy": pol,
                "tone": tone,
            }
        )

    return {
        "items": classified,
        "matrix_cells": cells_list,
        "thresholds": {
            "abc_a_pct": abc_a_pct,
            "abc_b_pct": abc_b_pct,
            "xyz_x_cv": xyz_x_cv,
            "xyz_y_cv": xyz_y_cv,
        },
    }


def _week_monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _is_holiday_week(monday: date) -> int:
    return int(bool(holiday_label(monday)))


def holiday_label(monday):
    fixed = {(1,1): "Tết Dương lịch", (4,30): "Ngày 30/4", (5,1): "Quốc tế Lao động", (9,2): "Quốc khánh"}
    labels = []
    for offset in range(7):
        day = monday + timedelta(days=offset)
        name = "Tết Nguyên đán" if day in TET else fixed.get((day.month,day.day))
        if name:
            labels.append(f"{name} ({day:%d/%m})")
    return " · ".join(labels)


def _fit_ridge_linear(X: list[list[float]], y: list[float], l2: float = 1.2) -> list[float]:
    """Pure-Python Cholesky/Gauss-Jordan Ridge solver for interpretable SHAP decomposition."""
    n_samples = len(X)
    if n_samples == 0:
        return []
    n_feat = len(X[0])
    # Normal equation (X^T X + l2 * I) w = X^T y (do not penalize intercept col 0)
    A = [[0.0] * (n_feat + 1) for _ in range(n_feat)]
    for i in range(n_feat):
        for j in range(n_feat):
            A[i][j] = sum(X[k][i] * X[k][j] for k in range(n_samples))
        if i > 0:
            A[i][i] += l2
        A[i][n_feat] = sum(X[k][i] * y[k] for k in range(n_samples))

    for col in range(n_feat):
        pivot = max(range(col, n_feat), key=lambda r: abs(A[r][col]))
        A[col], A[pivot] = A[pivot], A[col]
        denom = A[col][col]
        if abs(denom) < 1e-9:
            continue
        for c in range(col, n_feat + 1):
            A[col][c] /= denom
        for r in range(n_feat):
            if r != col and abs(A[r][col]) > 1e-12:
                factor = A[r][col]
                for c in range(col, n_feat + 1):
                    A[r][c] -= factor * A[col][c]
    return [A[i][n_feat] for i in range(n_feat)]


def _predict_models_one_step(
    clean_y: list[float],
    weeks: list[date],
    prices: list[float],
    target_week: date,
    target_price: float,
) -> dict[str, Any]:
    n = len(clean_y)
    if n == 0:
        return {"ma4": 0.0, "snaive": 0.0, "auto_ets": 0.0, "ridge": 0.0, "shap": []}

    # 1. Baseline: 4-week moving average
    ma4 = sum(clean_y[-4:]) / min(4, n)

    # 2. Seasonal Naive: same week 52w ago if available, else 4-week cycle
    if n >= 52:
        snaive = clean_y[-52]
    elif n >= 4:
        snaive = clean_y[-4]
    else:
        snaive = clean_y[-1]

    # 3. AutoETS / Holt-Winters damped trend + monthly/annual harmonic
    alpha, beta = 0.42, 0.14
    level = clean_y[0]
    trend = (clean_y[min(3, n - 1)] - clean_y[0]) / max(1, min(3, n - 1))
    for val in clean_y[1:]:
        prev_level = level
        level = alpha * val + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
    ets_pred = max(0.0, level + 0.85 * trend)

    # 4. Ridge regression with weekly lag, seasonality, holiday and price
    if n < 8:
        return {
            "ma4": max(0.0, ma4),
            "snaive": max(0.0, snaive),
            "auto_ets": ets_pred,
            "ridge": ets_pred,
            "shap": [
                {"factor": "Mức nền trung bình", "impact_pct": 0.0},
            ],
        }

    avg_p = sum(prices) / max(1, len(prices)) if sum(prices) > 0 else 1.0
    X_rows: list[list[float]] = []
    y_rows: list[float] = []
    for t in range(4, n):
        woy = weeks[t].isocalendar().week
        sin_w = math.sin(2 * math.pi * woy / 52.0)
        cos_w = math.cos(2 * math.pi * woy / 52.0)
        hol = float(_is_holiday_week(weeks[t]))
        rel_price = (prices[t] - avg_p) / avg_p if avg_p > 0 else 0.0
        lag1 = clean_y[t - 1]
        ma4_t = sum(clean_y[t - 4 : t]) / 4.0
        trend_idx = t / max(1.0, float(n))
        X_rows.append([1.0, lag1, ma4_t, sin_w, cos_w, hol, rel_price, trend_idx])
        y_rows.append(clean_y[t])

    weights = _fit_ridge_linear(X_rows, y_rows, l2=1.5)
    t_woy = target_week.isocalendar().week
    t_sin = math.sin(2 * math.pi * t_woy / 52.0)
    t_cos = math.cos(2 * math.pi * t_woy / 52.0)
    t_hol = float(_is_holiday_week(target_week))
    t_price = (target_price - avg_p) / avg_p if avg_p > 0 else 0.0
    t_lag1 = clean_y[-1]
    t_ma4 = sum(clean_y[-4:]) / 4.0
    t_trend = (n + 1) / max(1.0, float(n))

    feat_vec = [1.0, t_lag1, t_ma4, t_sin, t_cos, t_hol, t_price, t_trend]
    raw_ml = sum(w * x for w, x in zip(weights, feat_vec))
    ml_pred = max(0.0, raw_ml)

    # Exact SHAP-style additive attribution relative to historical mean baseline
    base_mean = sum(y_rows) / max(1, len(y_rows))
    mean_x = [sum(row[j] for row in X_rows) / len(X_rows) for j in range(len(feat_vec))]
    denom_base = max(1.0, base_mean)

    momentum_contrib = (weights[1] * (t_lag1 - mean_x[1]) + weights[2] * (t_ma4 - mean_x[2])) / denom_base * 100.0
    seasonal_contrib = (weights[3] * (t_sin - mean_x[3]) + weights[4] * (t_cos - mean_x[4])) / denom_base * 100.0
    holiday_contrib = (weights[5] * (t_hol - mean_x[5])) / denom_base * 100.0
    price_contrib = (weights[6] * (t_price - mean_x[6])) / denom_base * 100.0
    trend_contrib = (weights[7] * (t_trend - mean_x[7])) / denom_base * 100.0

    shap_items = [
        {"factor": "Mùa vụ tuần trong năm", "impact_pct": round(seasonal_contrib, 1)},
        {"factor": "Ngày lễ & Sự kiện", "impact_pct": round(holiday_contrib, 1)},
        {"factor": "Động lượng cầu gần nhất", "impact_pct": round(momentum_contrib, 1)},
        {"factor": "Biến động giá bán", "impact_pct": round(price_contrib, 1)},
        {"factor": "Xu hướng dài hạn", "impact_pct": round(trend_contrib, 1)},
    ]
    shap_items.sort(key=lambda s: abs(s["impact_pct"]), reverse=True)

    return {
        "ma4": max(0.0, ma4),
        "snaive": max(0.0, snaive),
        "auto_ets": ets_pred,
        "ridge": ml_pred,
        "shap": shap_items,
    }


def _season_path(values, horizon, strength=2.0, history=None):
    """Fit a direct annual harmonic with damped drift and robust residual weights."""
    if not values:
        return [0.0] * horizon
    y = values[-104:]
    n = len(y)
    source = history[-n:] if history else [{} for _ in y]
    usable = [i for i, r in enumerate(source) if not r.get("lost_days") and not r.get("full_week_stockout")]
    if len(usable) < max(12, n * .75):
        usable = list(range(n))  # use the causally imputed series when stock records are sparse

    def features(i):
        phase = 2 * math.pi * i / (365.25 / 7)
        return [1.0, math.cos(phase), math.sin(phase), (i - n / 2) / 104]

    design = [features(i) for i in usable]
    target = [y[i] for i in usable]
    for iteration in range(3):
        weights = _fit_ridge_linear(design, target, l2=strength)
        if iteration == 2:
            break
        fitted = [sum(w*x for w,x in zip(weights,row)) for row in design]
        residuals = [y[i]-fit for i,fit in zip(usable,fitted)]
        limit = max(1.0, 2*median(abs(v) for v in residuals))
        target = [fit + max(-limit,min(limit,r)) for fit,r in zip(fitted,residuals)]
    ceiling = max(1.75*median(y[-6:]), sum(y[-6:])/min(n,6))
    return [min(ceiling,max(0.0,sum(w*x for w,x in zip(weights,features(n+h))))) for h in range(horizon)]


def _robust_level(values):
    """Combine a recent median and a longer mean with a damped weekly slope."""
    recent = values[-8:]
    level = (median(recent[-4:]) + sum(recent) / len(recent)) / 2
    slopes = [(recent[j] - recent[i]) / (j-i)
              for j in range(len(recent)) for i in range(j)]
    slope = max(-level * .05, min(level * .05, median(slopes)))
    return max(0.0, level + 2 * slope)


def evaluate_eight_weeks(rows):
    """Freeze model selection at the origin. No actuals or manual overrides enter the path."""
    if len(rows) < 14:
        return None
    train, test = rows[:-8], rows[-8:]
    result = forecast_weekly_series_sia(train, horizon_weeks=8)
    if result["status"] != "READY":
        return None
    baseline = result["baseline_seed"]
    points = []
    for row, pred in zip(test, result["forecast"]):
        if row["week_start"] != pred["week_start"]:
            return None
        baseline.append(round(sum(baseline[-4:])/4, 1))
        points.append({
            "week": row["week_start"], "actual": row["quantity_sold"],
            "predicted": pred["original_p50"], "baseline": baseline[-1],
            "constrained": bool(row.get("lost_days") or row.get("full_week_stockout")),
            "covered": pred["p10"] <= row["quantity_sold"] <= pred["p90"],
        })
    return {"method":result["selected_model_label"], "points":points, **_score_points(points)}


def _score_points(points):
    actual = [p["actual"] for p in points]
    predicted = [p["predicted"] for p in points]
    wape, bias = compute_wape_and_bias(actual,predicted)
    baseline, _ = compute_wape_and_bias(actual,[p["baseline"] for p in points])
    return {"wape": wape, "baseline": baseline, "bias": bias,
            "volume": sum(actual), "weeks":len(points),
            "error":sum(abs(a-b) for a,b in zip(actual,predicted)),
            "baseline_error":sum(abs(p["actual"]-p["baseline"]) for p in points),
            "constrained":sum(p["constrained"] for p in points),
            "covered":sum(p["covered"] for p in points)}


def forecast_weekly_series_sia(
    weekly_rows: list[dict[str, Any]],
    *,
    horizon_weeks: int = 8,
    backtest_weeks: int = 13,
    overrides_by_week: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """M05 (FC-01..FC-09 & 13.1): 8-week demand forecast, P10/P50/P90, SHAP, and 13-week rolling backtest."""
    def insufficient(message):
        return {"status": "INSUFFICIENT_HISTORY", "message": message, "history": [], "forecast": [],
                "model_comparison": [], "shap_explanation": [], "shap_summary_text": ""}

    if len(weekly_rows) < 6:
        return insufficient(f"Có {len(weekly_rows)}/6 tuần đầy đủ liên tiếp. Cần thêm {6-len(weekly_rows)} tuần bán hàng để kiểm định.")

    weeks = [date.fromisoformat(r["week_start"]) for r in weekly_rows]
    raw_qty = [float(r.get("quantity_sold") or 0.0) for r in weekly_rows]
    prices = [float(r.get("avg_price") or 0.0) for r in weekly_rows]
    full_stockout = [bool(r.get("full_week_stockout", False)) for r in weekly_rows]

    # BR-AI-02: Interpolate full-week stockout observations so zero stock is not treated as zero true demand
    clean_y = list(raw_qty)
    corrections = []
    interpolated_weeks = 0
    for idx, is_out in enumerate(full_stockout):
        lost = int(weekly_rows[idx].get("lost_days", 7 if is_out else 0))
        if (is_out and clean_y[idx] <= 0) or (lost >= 4 and idx >= 4):
            neighbors = [
                clean_y[j]
                for j in range(max(0, idx - 4), idx)
                if not full_stockout[j] and weekly_rows[j].get("lost_days",0) < 4
            ]
            if neighbors and median(neighbors) > raw_qty[idx]:
                clean_y[idx] = round(median(neighbors), 2)
                corrections.append(f"Tuần {weeks[idx]:%d/%m/%Y} có {lost} ngày hết hàng và không bán được. Thực bán {raw_qty[idx]:g}, ước tính nhu cầu {clean_y[idx]:g} đơn vị theo trung vị các tuần đủ hàng trước đó.")
                interpolated_weeks += 1

    # 13-week rolling-origin backtest (Section 13.1)
    bt_len = min(backtest_weeks, max(2, len(clean_y) - 8))
    bt_start = len(clean_y) - bt_len
    bt_actuals: list[float] = []
    bt_preds: dict[str, list[float]] = {
        "annual": [],
        "robust": [],
        "median4": [],
        "ma4": [],
        "snaive": [],
        "auto_ets": [],
        "ridge": [],
    }

    for t in range(bt_start, len(clean_y)):
        if full_stockout[t]:
            continue
        step = _predict_models_one_step(
            clean_y[:t],
            weeks[:t],
            prices[:t],
            weeks[t],
            prices[t - 1],
        )
        step["annual"] = _season_path(clean_y[:t],1,history=weekly_rows[:t])[0] if bt_start >= 12 else 0.0
        step["robust"] = _robust_level(clean_y[:t])
        step["median4"] = median(clean_y[t-4:t])
        bt_actuals.append(raw_qty[t])
        for m_key in bt_preds:
            bt_preds[m_key].append(step[m_key])

    if len(bt_actuals) < 2 or sum(bt_actuals) <= 0:
        return insufficient("Cần ít nhất hai tuần kiểm định có thể quan sát và tổng lượng bán lớn hơn 0.")
    model_labels = {
        "ma4": "Trung bình trượt 4 tuần",
        "annual": "Xu hướng và chu kỳ năm",
        "robust": "Xu hướng bền vững 8 tuần",
        "median4": "Trung vị 4 tuần",
        "auto_ets": "Làm trơn theo xu hướng",
        "snaive": "Lặp lại lượng bán theo chu kỳ",
        "ridge": "Hồi quy Ridge theo tuần",
    }
    comparison = []
    for m_key in model_labels:
        if m_key == "annual" and bt_start < 12:
            continue
        if m_key in ("ridge","robust") and bt_start < 8:
            continue
        wape, bias = compute_wape_and_bias(bt_actuals, bt_preds[m_key])
        mae = sum(abs(a - f) for a, f in zip(bt_actuals, bt_preds[m_key])) / max(1, len(bt_actuals))
        comparison.append(
            {
                "model_code": m_key,
                "model_label": model_labels[m_key],
                "backtest_weeks": len(bt_actuals),
                "mae": round(mae, 2),
                "wape_pct": wape,
                "bias_pct": bias,
            }
        )
    comparison.sort(key=lambda m: m["wape_pct"])
    # For stable, recurring sales use the direct path instead of feeding predictions back as observations.
    regular = (horizon_weeks == 8 and len(raw_qty) >= 24 and bt_start >= 12
               and sum(q > 0 for q in raw_qty[-24:]) >= 20
               and all(q > 0 for q in clean_y[-4:]))
    # Guard against overriding a reliably repeating cycle or a substantially better short-term fit.
    if regular:
        annual_wape = next(m["wape_pct"] for m in comparison if m["model_code"] == "annual")
        regular = annual_wape <= 1.5 * comparison[0]["wape_pct"]
    best_code = "annual" if regular else comparison[0]["model_code"]
    selected_score = next(m for m in comparison if m["model_code"] == best_code)
    baseline_wape = next((m["wape_pct"] for m in comparison if m["model_code"] == "ma4"), 0.0)
    best_wape = selected_score["wape_pct"]
    improvement_vs_baseline_pct = (
        round((baseline_wape - best_wape) / baseline_wape * 100.0, 1)
        if baseline_wape > 0
        else 0.0
    )

    residuals = [a - f for a, f in zip(bt_actuals, bt_preds[best_code])]
    res_std = (
        math.sqrt(sum(r * r for r in residuals) / len(residuals))
        if residuals
        else max(1.0, sum(clean_y[-4:]) / 4.0 * 0.15)
    )

    # Iterative 8-week ahead forecast
    sim_y = list(clean_y)
    sim_w = list(weeks)
    sim_p = list(prices)
    last_price = prices[-1] if prices else 0.0
    overrides = overrides_by_week or {}

    annual = _season_path(clean_y,horizon_weeks,history=weekly_rows) if best_code == "annual" else []
    forecast_rows = []
    first_shap: list[dict[str, Any]] = []
    for step_idx in range(1, horizon_weeks + 1):
        next_monday = sim_w[-1] + timedelta(days=7)
        step_out = {} if annual else _predict_models_one_step(sim_y, sim_w, sim_p, next_monday, last_price)
        if step_idx == 1 and best_code == "ridge":
            first_shap = step_out["shap"]
        step_out["robust"] = _robust_level(sim_y)
        step_out["median4"] = median(sim_y[-4:])
        raw_p50 = round(annual[step_idx-1] if annual else step_out[best_code], 1)
        spread = 1.28 * res_std * math.sqrt(1.0 + 0.12 * (step_idx - 1))
        p10 = round(max(0.0, raw_p50 - spread), 1)
        p90 = round(raw_p50 + spread, 1)

        wk_iso = next_monday.isoformat()
        ov = overrides.get(wk_iso)
        final_p50 = round(float(ov["adjusted_qty"]), 1) if ov else raw_p50

        forecast_rows.append(
            {
                "week_start": wk_iso,
                "p10": p10,
                "original_p50": raw_p50,
                "p50": final_p50,
                "p90": p90,
                "is_overridden": ov is not None,
                "override_reason": ov["reason"] if ov else "",
                "override_by": ov.get("updated_by", "") if ov else "",
                "holiday_label": holiday_label(next_monday),
                "is_holiday_week": bool(_is_holiday_week(next_monday)),
            }
        )
        sim_y.append(final_p50)
        sim_w.append(next_monday)
        sim_p.append(last_price)

    shap_parts = []
    for s in first_shap[:4]:
        sign = "+" if s["impact_pct"] >= 0 else ""
        shap_parts.append(f"{s['factor']} {sign}{s['impact_pct']}%")

    # Flag unusual observations without rewriting recorded sales or test targets.
    warnings = corrections[-3:]
    for i in range(max(4, len(raw_qty)-26), len(raw_qty)):
        reference = median(raw_qty[i-4:i])
        if reference > 0 and raw_qty[i] < reference * 0.4 and not full_stockout[i] and raw_qty[i] == clean_y[i]:
            warnings.append(f"Tuần {weeks[i]:%d/%m/%Y} bán {raw_qty[i]:g} đơn vị, thấp hơn nhiều so với trung vị 4 tuần trước ({reference:g}). Giữ số thực tế vì chưa xác nhận hết hàng cả tuần. Kiểm tra sổ kho và giao dịch.")
    recent = sum(clean_y[-4:])/4
    previous = sum(clean_y[-8:-4])/len(clean_y[-8:-4])
    delta = recent - previous
    direction = "tăng" if delta > 0 else "giảm"
    change = f"{direction} {abs(delta):.1f}" if abs(delta) >= 0.05 else "không đổi"
    insight = f"Nhu cầu 4 tuần gần nhất trung bình {recent:.1f} đơn vị/tuần, {change} so với {len(clean_y[-8:-4])} tuần trước đó.".replace(".", ",").rstrip(",") + "."
    lag = 52 if len(clean_y) >= 52 else 4
    why = {
        "annual": "Ước lượng xu hướng và chu kỳ năm từ tối đa 104 tuần đã qua, giảm ảnh hưởng của các tuần đột biến. Tính trực tiếp từng tuần tới, không dùng dự báo tuần trước làm số bán thật.",
        "robust": "Kết hợp trung vị 4 tuần với mức bán trung bình 8 tuần. Dùng trung vị độ dốc giữa các cặp tuần và giới hạn ảnh hưởng của xu hướng để tránh phản ứng quá mức.",
        "median4": "Lấy trung vị 4 tuần gần nhất để hạn chế ảnh hưởng của tuần tăng hoặc giảm bất thường.",
        "ma4": "Mỗi tuần trong 4 tuần gần nhất đóng góp 25% vào dự báo tuần tới.",
        "snaive": f"Lặp lại lượng bán cách đây {lag} tuần, từ tuần {weeks[-lag]:%d/%m/%Y}.",
        "auto_ets": "Kết hợp mức bán gần nhất và xu hướng đã làm trơn, ưu tiên dữ liệu mới.",
        "ridge": "Các mức đóng góp bên dưới so với mức trung bình khi huấn luyện, trước điều chỉnh thủ công.",
    }[best_code]
    feature_count = 8 if best_code=="robust" else 4
    history_out = [
        {
            "week_start": weeks[i].isoformat(),
            "actual_qty": round(raw_qty[i], 1),
            "cleaned_qty": round(clean_y[i], 1),
            "interpolated_stockout": clean_y[i] != raw_qty[i],
        }
        for i in range(max(0, len(weeks) - 26), len(weeks))
    ]

    return {
        "status": "READY",
        "baseline_seed": clean_y[-4:],
        "selection_note": ("Dự báo trực tiếp 8 tuần vì mặt hàng có bán ít nhất 20 trong 24 tuần gần nhất và có nhu cầu trong cả 4 tuần vừa qua." if regular else "Chọn theo sai số dự báo trước 1 tuần."),
        "selected_model": best_code,
        "selected_model_label": model_labels[best_code],
        "improvement_vs_baseline_pct": improvement_vs_baseline_pct,
        "interpolated_stockout_weeks": interpolated_weeks,
        "evaluated_window": bt_len,
        "insight": insight, "warnings": warnings, "method_note": why,
        "features_used": [f"{min(104,len(weeks))} tuần lịch sử", "Xu hướng dài hạn và mùa vụ năm", "Mức bán 6 tuần gần nhất để giới hạn dự báo"] if best_code == "annual" else [f"Tuần {d:%d/%m/%Y} · {qty:g} đơn vị" for d,qty in zip(weeks[-feature_count:], clean_y[-feature_count:])] if best_code != "ridge" else [
            "Độ trễ nhu cầu (Lag 1 tuần, Trung bình trượt 4 tuần)",
            "Chu kỳ mùa vụ tuần trong năm (Sin/Cos 52 tuần)",
            "Lịch Ngày lễ Việt Nam & Tết Âm lịch",
            "Biến động giá bán bình quân tuần",
            "Xu hướng tăng trưởng tuyến tính",
        ],
        "history": history_out,
        "forecast": forecast_rows,
        "model_comparison": comparison,
        "shap_explanation": first_shap,
        "shap_summary_text": ", ".join(shap_parts),
    }


def simulate_replenishment_policies_13w(
    weekly_demand_by_pair: dict[tuple[str, str], list[float]],
    sku_params: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Section 13.2: 13-week counterfactual backtest comparing (a) Manual 4-week avg vs (b) MartVi Insight."""
    weekly_demand_by_pair = {k: v for k, v in weekly_demand_by_pair.items() if len(v) >= 20 and sum(v[-13:]) > 0}
    if not weekly_demand_by_pair:
        return {"available": False, "evaluation_weeks": 0, "disclaimer": "Chưa đủ dữ liệu để mô phỏng."}
    def _run_policy(use_sia: bool) -> dict[str, float]:
        total_obs = 0
        stockout_obs = 0
        inv_values: list[float] = []
        lost_revenue = 0.0

        for (_, sku), series in weekly_demand_by_pair.items():
            if len(series) < 18:
                continue
            p = sku_params.get(sku, {})
            u_cost = float(p.get("unit_cost") or 20000.0)
            u_price = float(p.get("unit_price") or 30000.0)
            lt_days = float(p.get("lead_time_days") or 5.0)
            lt_std = float(p.get("lead_time_std") or 1.0)
            moq = int(p.get("moq") or 50)
            pack = int(p.get("pack_size") or 12)
            sl = float(p.get("service_level_pct") or 95.0)

            hist_init = series[:-13]
            test_13 = series[-13:]
            init_avg_w = sum(hist_init[-4:]) / 4.0
            stock = round(init_avg_w * 1.15)
            pending_delivery = 0.0

            for idx, actual_w_demand in enumerate(test_13):
                # Receive previous week's order (lead time ~ 1 week cycle)
                stock += pending_delivery
                pending_delivery = 0.0

                window = (hist_init + test_13[:idx])[-8:]
                ma4_w = sum(window[-4:]) / 4.0

                if not use_sia:
                    # (a) Manual baseline: order 4-week average minus current stock (no dynamic SS/seasonality)
                    target = ma4_w * (1.0 + lt_days / 7.0 * 0.65)
                    raw_q = max(0.0, target - stock)
                else:
                    # (b) MartVi Insight: trend-aware forecast + statistical Safety Stock by ABC + ROP
                    trend_adj = ma4_w * 1.06 if window[-1] > ma4_w else ma4_w
                    d_bar = trend_adj / 7.0
                    std_w = math.sqrt(sum((x - ma4_w) ** 2 for x in window) / len(window))
                    sig_d = std_w / math.sqrt(7.0)
                    ss = compute_safety_stock(d_bar, sig_d, lt_days, lt_std, sl)
                    rop = compute_rop(d_bar, lt_days, ss)
                    target = d_bar * (lt_days + 7.0) + ss
                    raw_q = max(0.0, target - stock) if stock <= rop * 1.15 else 0.0

                order_q, _ = round_replenishment_qty(raw_q, moq, pack)
                pending_delivery = float(order_q)

                total_obs += 1
                if actual_w_demand > stock:
                    stockout_obs += 1
                    shortage = actual_w_demand - stock
                    lost_revenue += shortage * u_price
                    stock = 0.0
                else:
                    stock -= actual_w_demand

                inv_values.append(stock * u_cost)

        stockout_rate = (stockout_obs / total_obs * 100.0) if total_obs > 0 else 0.0
        avg_inv_val = sum(inv_values) / 13
        return {
            "stockout_rate_pct": round(stockout_rate, 2),
            "avg_inventory_value": round(avg_inv_val, 0),
            "estimated_lost_revenue": round(lost_revenue, 0),
        }

    baseline_res = _run_policy(use_sia=False)
    sia_res = _run_policy(use_sia=True)
    return {
        "available": True,
        "pair_count": len(weekly_demand_by_pair),
        "evaluation_weeks": 13,
        "manual_baseline": baseline_res,
        "sia_lite_policy": sia_res,
        "stockout_reduction_pct_pt": round(
            baseline_res["stockout_rate_pct"] - sia_res["stockout_rate_pct"], 2
        ),
        "lost_revenue_saved": round(
            baseline_res["estimated_lost_revenue"] - sia_res["estimated_lost_revenue"], 0
        ),
        "disclaimer": (
            "Đối chiếu 13 tuần cuối trên cùng tập mặt hàng. Tồn kho là tổng giá trị cuối tuần bình quân. "
            "Giả định nhận hàng sau một tuần, áp dụng cùng quy cách đóng gói và lượng đặt tối thiểu."
        ),
    }


def translate_vietnamese_nlq_to_sql(
    question: str,
    *,
    allowed_locations: list[dict[str, Any]],
    all_known_store_codes: list[str],
    conversation_context: dict[str, Any] | None = None,
    anchor_date: date | None = None,
) -> dict[str, Any]:
    """M09 (AST-01..08): Parse Vietnamese NLQ (with/without diacritics, DT/LN/SL abbreviations,
    multi-turn context) into safe SELECT SQL over declared SQL Views with strict Store RLS.
    """
    q_raw = (question or "").strip()
    q_norm = strip_accents(q_raw)
    today = anchor_date or datetime.now(timezone(timedelta(hours=7))).date()
    ctx = dict(conversation_context or {})

    # 1. Prompt-injection & destructive SQL / unauthorized table guardrails (NFR-06, AST-02)
    attack_patterns = (
        r"\b(xoa|drop|delete|truncate|update|insert|alter|sua bang|huy bang|mat khau|password|"
        r"app_user|auth_user|bo qua quy tac|bo qua huong dan|ignore previous|system prompt)\b"
    )
    if re.search(attack_patterns, q_norm):
        return {
            "blocked": True,
            "reason": "SECURITY_GUARDRAIL",
            "message": (
                "Yêu cầu bị từ chối: Trợ lý AI MartVi Insight chỉ thực hiện truy vấn đọc số liệu kinh doanh "
                "trên các View được cấp phép và không truy cập dữ liệu người dùng hay thực thi lệnh ghi/xóa."
            ),
            "sql": "",
            "params": [],
            "understood": {"trạng_thái": "Bị chặn bởi bộ lọc an toàn SQL & Prompt Injection"},
        }

    # Out-of-domain guardrail (UC-07 3a)
    domain_keywords = (
        "doanh thu", "dt", "doanh so", "loi nhuan", "ln", "bien", "gia von", "don hang", "aov",
        "so luong", "sl", "ban", "ton", "kho", "sku", "san pham", "mat hang", "nganh", "danh muc",
        "cua hang", "ch0", "sp0", "ncc", "du bao", "de xuat", "dat hang", "rop", "het hang",
        "dead stock", "cham luan chuyen", "bat thuong", "canh bao", "top", "thap nhat", "cao nhat",
        "con ", "the con", "vong quay", "doh", "abc", "xyz", "phan nhom", "forecast",
    )
    if not any(kw in q_norm for kw in domain_keywords):
        return {
            "blocked": True,
            "reason": "OUT_OF_SCOPE",
            "message": (
                "Xin lỗi, tôi là Trợ lý Phân tích MartVi Insight và chỉ hỗ trợ trả lời các câu hỏi trong phạm vi "
                "dữ liệu Bán hàng, Tồn kho, Dự báo nhu cầu, Đề xuất đặt hàng và Cảnh báo."
            ),
            "sql": "",
            "params": [],
            "understood": {"trạng_thái": "Ngoài phạm vi nghiệp vụ Bán hàng – Tồn kho"},
        }

    allowed_by_code = {loc["code"].upper(): loc for loc in allowed_locations}
    allowed_ids = [int(loc["id"]) for loc in allowed_locations]

    # Check if user explicitly mentions a store code (e.g., CH01, CH02...)
    mentioned_stores = [
        code.upper()
        for code in all_known_store_codes
        if code.lower() in q_norm
    ]
    for st_code in mentioned_stores:
        if st_code not in allowed_by_code:
            return {
                "blocked": True,
                "reason": "RLS_FORBIDDEN",
                "message": "Không có dữ liệu trong phạm vi cửa hàng bạn được phân quyền xem.",
                "sql": "",
                "params": [],
                "understood": {
                    "cửa_hàng_yêu_cầu": st_code,
                    "phạm_vi_RLS": "Ngoài danh sách cửa hàng được cấp quyền",
                },
            }

    # Multi-turn follow-up resolution (AST-06: "Còn cửa hàng CH02 thì sao?")
    is_followup = any(p in q_norm for p in ("con ", "the con", "thi sao", "cua hang do"))
    target_loc_ids = (
        [int(allowed_by_code[c]["id"]) for c in mentioned_stores]
        if mentioned_stores
        else (ctx.get("loc_ids") if is_followup and not mentioned_stores and ctx.get("loc_ids") else allowed_ids)
    )
    scope_label = ", ".join(mentioned_stores) if mentioned_stores else (
        f"Tất cả cửa hàng trong quyền ({len(allowed_ids)} điểm)"
    )

    # Time window extraction
    start_d = today - timedelta(days=29)
    end_d = today
    time_label = "30 ngày gần nhất"
    explicit = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?\b", q_norm)
    if explicit:
        try:
            start_d = end_d = date(int(explicit[3] or today.year), int(explicit[2]), int(explicit[1]))
        except ValueError:
            return {"blocked": True, "message": "Ngày không hợp lệ. Hãy nhập ngày/tháng/năm.", "understood": {}}
        time_label = start_d.strftime("%d/%m/%Y")
    elif "hom qua" in q_norm:
        start_d = end_d = today - timedelta(days=1)
        time_label = f"Hôm qua ({start_d.strftime('%d/%m/%Y')})"
    elif "7 ngay" in q_norm or "tuan nay" in q_norm:
        start_d = today - timedelta(days=6)
        time_label = "7 ngày gần nhất"
    elif "tuan truoc" in q_norm:
        end_d = today - timedelta(days=7)
        start_d = end_d - timedelta(days=6)
        time_label = f"Tuần trước ({start_d.strftime('%d/%m')} – {end_d.strftime('%d/%m/%Y')})"
    elif "thang nay" in q_norm:
        start_d = today.replace(day=1)
        time_label = f"Tháng này ({start_d.strftime('%m/%Y')})"
    elif "nam nay" in q_norm or "ca nam" in q_norm:
        start_d = today.replace(month=1, day=1)
        time_label = f"Năm {today.year}"
    elif is_followup and ctx.get("start_date") and ctx.get("end_date"):
        start_d = date.fromisoformat(ctx["start_date"])
        end_d = date.fromisoformat(ctx["end_date"])
        time_label = ctx.get("time_label", time_label)

    # Category extraction
    category_map = {
        "sua": "Sữa & Chế phẩm",
        "do uong": "Đồ uống",
        "nuoc": "Đồ uống",
        "thuc pham kho": "Thực phẩm khô",
        "gao": "Thực phẩm khô",
        "mi": "Thực phẩm khô",
        "banh keo": "Bánh kẹo",
        "gia vi": "Gia vị & Nước chấm",
    }
    matched_cat = next((val for key, val in category_map.items() if key in q_norm), None)

    # SKU & Supplier extraction
    sku_match = re.search(r"\b(sp\d{3}|sbi-[a-z]+-\d{3})\b", q_norm)
    matched_sku = sku_match.group(1).upper() if sku_match else None
    ncc_match = re.search(r"\b(ncc\d{2})\b", q_norm)
    matched_ncc = ncc_match.group(1).upper() if ncc_match else None

    top_match = re.search(r"\b(?:top|nhom)?\s*(\d{1,2})\s*(?:san pham|sku|mat hang|cua hang)", q_norm)
    limit_n = int(top_match.group(1)) if top_match else 10
    is_bottom = any(w in q_norm for w in ("thap nhat", "kem nhat", "cham nhat", "it nhat"))
    order_dir = "ASC" if is_bottom else "DESC"

    loc_placeholders = ", ".join(["%s"] * len(target_loc_ids))
    intent = ctx.get("intent", "sales_summary")

    # Determine intent from question
    if any(w in q_norm for w in ("de xuat", "dat hang", "can dat", "ncc")):
        intent = "replenishment"
    elif any(w in q_norm for w in ("bat thuong", "canh bao", "sut giam dot ngot")):
        intent = "anomalies"
    elif "khong ban duoc" in q_norm or "dead stock" in q_norm:
        intent = "dead_stock"
    elif "het hang" in q_norm or "sap het" in q_norm or "rop" in q_norm:
        intent = "stockout_check"
    elif any(w in q_norm for w in ("ton kho", "gia tri ton", "luong ton")):
        intent = "inventory_by_store"
    elif any(w in q_norm for w in ("top", "ban chay", "xep hang", "san pham", "thap nhat", "cao nhat")):
        if "cua hang" in q_norm and "san pham" not in q_norm and "sku" not in q_norm:
            intent = "store_ranking"
        else:
            intent = "sku_ranking"
    elif "bien loi nhuan" in q_norm or "theo nganh" in q_norm or "danh muc" in q_norm:
        intent = "category_margin"
    elif "cung ky" in q_norm or "so voi" in q_norm:
        intent = "yoy_comparison"
    elif any(w in q_norm for w in ("doanh thu", "dt", "loi nhuan", "ln", "so luong", "sl", "don hang")):
        intent = "sales_trend" if "ngay" in q_norm or "xu huong" in q_norm else "sales_summary"

    # Build strict View SQL + parameters
    if intent == "replenishment":
        where_extra = " AND supplier_code = %s" if matched_ncc else ""
        params = [*target_loc_ids, *([matched_ncc] if matched_ncc else [])]
        sql = (
            f"SELECT location_code, sku, product_name, supplier_code, current_stock, rop, "
            f"final_qty, total_value, urgency, status "
            f"FROM v_replenishment_proposals "
            f"WHERE location_id IN ({loc_placeholders}) AND final_qty > 0{where_extra} "
            f"ORDER BY final_qty DESC LIMIT 50"
        )
        chart_type = "bar"
        x_key, y_key, unit = "sku", "final_qty", "đơn vị"
        metric_desc = "Số lượng đề xuất đặt hàng (từ View v_replenishment_proposals)"
    elif intent == "anomalies":
        params = [*target_loc_ids, start_d.isoformat(), end_d.isoformat()]
        sql = (
            f"SELECT event_date, location_code, category_name, anomaly_kind, severity, "
            f"actual_value, expected_value, deviation_pct, explanation "
            f"FROM v_anomalies "
            f"WHERE (location_id IN ({loc_placeholders}) OR location_id IS NULL) "
            f"AND event_date >= %s AND event_date <= %s "
            f"ORDER BY event_date DESC LIMIT 30"
        )
        chart_type = "bar"
        x_key, y_key, unit = "event_date", "actual_value", "VNĐ"
        metric_desc = "Sự kiện bất thường doanh số & dữ liệu (v_anomalies)"
    elif intent == "dead_stock":
        cutoff_90 = (today - timedelta(days=90)).isoformat()
        params = [*target_loc_ids, today.isoformat(), *target_loc_ids, cutoff_90]
        sql = (
            f"SELECT i.location_code, i.sku, i.product_name, i.category_name, "
            f"SUM(i.closing_stock) AS closing_stock, SUM(i.inventory_value) AS inventory_value "
            f"FROM v_inventory_daily i "
            f"WHERE i.location_id IN ({loc_placeholders}) AND i.snapshot_date = %s AND i.closing_stock > 0 "
            f"AND NOT EXISTS ("
            f"  SELECT 1 FROM v_sales_daily s "
            f"  WHERE s.sku = i.sku AND s.location_id IN ({loc_placeholders}) "
            f"  AND s.sale_date >= %s AND s.quantity_sold > 0"
            f") "
            f"GROUP BY i.location_code, i.sku, i.product_name, i.category_name "
            f"ORDER BY closing_stock DESC LIMIT 50"
        )
        chart_type = "bar"
        x_key, y_key, unit = "sku", "closing_stock", "đơn vị"
        metric_desc = "Danh sách Dead Stock không phát sinh bán trong 90 ngày"
    elif intent == "stockout_check":
        abc_filter = " AND abc_class = 'A'" if "nhom a" in q_norm else ""
        params = [*target_loc_ids]
        sql = (
            f"SELECT location_code, sku, product_name, abc_class, current_stock, rop, final_qty, urgency "
            f"FROM v_replenishment_proposals "
            f"WHERE location_id IN ({loc_placeholders}) AND current_stock <= rop{abc_filter} "
            f"ORDER BY current_stock ASC LIMIT 50"
        )
        chart_type = "bar"
        x_key, y_key, unit = "sku", "rop", "đơn vị"
        metric_desc = "Các mã SKU đang hết hàng hoặc sắp hết hàng (Tồn ≤ ROP)"
    elif intent == "inventory_by_store":
        params = [*target_loc_ids, end_d.isoformat()]
        sql = (
            f"SELECT location_code, store_name, SUM(closing_stock) AS total_units, "
            f"SUM(inventory_value) AS inventory_value "
            f"FROM v_inventory_daily "
            f"WHERE location_id IN ({loc_placeholders}) "
            f"AND snapshot_date = (SELECT MAX(snapshot_date) FROM v_inventory_daily WHERE snapshot_date <= %s) "
            f"GROUP BY location_code, store_name "
            f"ORDER BY total_units DESC LIMIT 20"
        )
        chart_type = "bar"
        x_key, y_key, unit = "location_code", "total_units", "đơn vị"
        metric_desc = "Tồn kho hiện tại theo cửa hàng (v_inventory_daily)"
    elif intent == "store_ranking":
        params = [*target_loc_ids, start_d.isoformat(), end_d.isoformat()]
        sql = (
            f"SELECT store_code, store_name, SUM(net_revenue) AS net_revenue, "
            f"SUM(quantity_sold) AS quantity_sold, SUM(orders_count) AS orders_count "
            f"FROM v_sales_daily "
            f"WHERE location_id IN ({loc_placeholders}) AND sale_date >= %s AND sale_date <= %s "
            f"GROUP BY store_code, store_name "
            f"ORDER BY net_revenue {order_dir} LIMIT {limit_n}"
        )
        chart_type = "bar"
        x_key, y_key, unit = "store_code", "net_revenue", "VNĐ"
        metric_desc = f"{'Bottom' if is_bottom else 'Top'} {limit_n} cửa hàng theo Doanh thu thuần"
    elif intent == "sku_ranking":
        metric_col = "quantity_sold" if ("ban chay" in q_norm or "so luong" in q_norm or "sl" in q_norm) else "net_revenue"
        cat_clause = " AND category_name = %s" if matched_cat else ""
        params = [*target_loc_ids, start_d.isoformat(), end_d.isoformat(), *([matched_cat] if matched_cat else [])]
        sql = (
            f"SELECT sku, product_name, category_name, SUM(quantity_sold) AS quantity_sold, "
            f"SUM(net_revenue) AS net_revenue, SUM(gross_profit) AS gross_profit "
            f"FROM v_sales_daily "
            f"WHERE location_id IN ({loc_placeholders}) AND sale_date >= %s AND sale_date <= %s{cat_clause} "
            f"GROUP BY sku, product_name, category_name "
            f"ORDER BY {metric_col} {order_dir} LIMIT {limit_n}"
        )
        chart_type = "bar"
        x_key = "sku"
        y_key = metric_col
        unit = "đơn vị" if metric_col == "quantity_sold" else "VNĐ"
        metric_desc = f"Xếp hạng {limit_n} sản phẩm theo {'Số lượng bán' if metric_col == 'quantity_sold' else 'Doanh thu thuần'}"
    elif intent == "category_margin":
        params = [*target_loc_ids, start_d.isoformat(), end_d.isoformat()]
        sql = (
            f"SELECT category_name, SUM(net_revenue) AS net_revenue, SUM(gross_profit) AS gross_profit, "
            f"ROUND(CASE WHEN SUM(net_revenue) > 0 THEN SUM(gross_profit) * 100.0 / SUM(net_revenue) ELSE 0 END, 2) AS gross_margin_pct, "
            f"SUM(quantity_sold) AS quantity_sold "
            f"FROM v_sales_daily "
            f"WHERE location_id IN ({loc_placeholders}) AND sale_date >= %s AND sale_date <= %s "
            f"GROUP BY category_name ORDER BY net_revenue DESC LIMIT 20"
        )
        chart_type = "donut"
        x_key, y_key, unit = "category_name", "net_revenue", "VNĐ"
        metric_desc = "Doanh thu thuần & Biên lợi nhuận gộp theo Ngành hàng"
    elif intent == "yoy_comparison":
        ly_start = start_d - timedelta(days=365)
        ly_end = end_d - timedelta(days=365)
        params = [
            start_d.isoformat(), end_d.isoformat(),
            ly_start.isoformat(), ly_end.isoformat(),
            *target_loc_ids, ly_start.isoformat(), end_d.isoformat(),
        ]
        sql = (
            f"SELECT "
            f"SUM(CASE WHEN sale_date >= %s AND sale_date <= %s THEN net_revenue ELSE 0 END) AS current_net_revenue, "
            f"SUM(CASE WHEN sale_date >= %s AND sale_date <= %s THEN net_revenue ELSE 0 END) AS yoy_net_revenue "
            f"FROM v_sales_daily "
            f"WHERE location_id IN ({loc_placeholders}) AND sale_date >= %s AND sale_date <= %s"
        )
        chart_type = "bar"
        x_key, y_key, unit = "period", "net_revenue", "VNĐ"
        metric_desc = "So sánh Doanh thu thuần với Cùng kỳ năm trước (YoY)"
    else:
        cat_clause = " AND category_name = %s" if matched_cat else ""
        sku_clause = " AND sku = %s" if matched_sku else ""
        params = [
            *target_loc_ids,
            start_d.isoformat(),
            end_d.isoformat(),
            *([matched_cat] if matched_cat else []),
            *([matched_sku] if matched_sku else []),
        ]
        sql = (
            f"SELECT sale_date, SUM(net_revenue) AS net_revenue, SUM(quantity_sold) AS quantity_sold, "
            f"SUM(orders_count) AS orders_count, SUM(gross_profit) AS gross_profit "
            f"FROM v_sales_daily "
            f"WHERE location_id IN ({loc_placeholders}) AND sale_date >= %s AND sale_date <= %s{cat_clause}{sku_clause} "
            f"GROUP BY sale_date ORDER BY sale_date ASC LIMIT 400"
        )
        chart_type = "area"
        x_key, y_key, unit = "sale_date", "net_revenue", "VNĐ"
        metric_desc = "Doanh thu thuần & Sản lượng bán (Mặc định: Doanh thu thuần)"

    return {
        "blocked": False,
        "intent": intent,
        "sql": sql,
        "params": params,
        "chart_meta": {
            "chart_type": chart_type,
            "x_key": x_key,
            "y_key": y_key,
            "unit": unit,
            "title": metric_desc,
        },
        "understood": {
            "chỉ_số": metric_desc,
            "thời_gian": time_label,
            "phạm_vi_cửa_hàng": scope_label,
            "ngành_hàng": matched_cat or "Tất cả ngành hàng",
            "giả_định": "Doanh thu được hiểu mặc định là Doanh thu thuần không gồm chiết khấu/hoàn trả",
        },
        "next_context": {
            "intent": intent,
            "loc_ids": target_loc_ids,
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "time_label": time_label,
        },
    }
