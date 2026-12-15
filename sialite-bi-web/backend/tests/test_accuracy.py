from datetime import date, timedelta
import pytest
from app.services.export_service import sale_amounts
from app.engine.sialite_engine import forecast_weekly_series_sia, compute_wape_and_bias


def test_sales_returns():
    assert sale_amounts(10, 100, 50, 70, 2) == (1000, 760, 560)
    assert sale_amounts(10, 100, 50, 70, 10) == (1000, 0, 0)
    assert sale_amounts(0, 100, 0, 70, 0) == (0, 0, 0)
    for bad in (-1, 11, float("nan")):
        with pytest.raises(ValueError):
            sale_amounts(10, 100, 50, 70, bad)


def weeks(n):
    return [dict(week_start=(date(2025,1,6)+timedelta(weeks=i)).isoformat(),
                 quantity_sold=20+i, avg_price=100+i) for i in range(n)]


def test_no_fake_accuracy():
    assert compute_wape_and_bias([0], [0]) == (None, None)
    assert compute_wape_and_bias([10,30], [12,24]) == (20, -10)
    for rows in [weeks(5), [dict(r, quantity_sold=0) for r in weeks(20)]]:
        assert not forecast_weekly_series_sia(rows)["model_comparison"]
    short = forecast_weekly_series_sia(weeks(6))
    assert all(m["backtest_weeks"] == 2 for m in short["model_comparison"])
    assert "ridge" not in {m["model_code"] for m in short["model_comparison"]}


def test_backtest_uses_only_past_data():
    rows = weeks(24)
    rows[11].update(quantity_sold=0, full_week_stockout=True)
    first = forecast_weekly_series_sia(rows)
    assert all(m["backtest_weeks"] == 12 for m in first["model_comparison"])
    rows[-1]["avg_price"] *= 100
    second = forecast_weekly_series_sia(rows)
    assert first["model_comparison"] == second["model_comparison"]
    rows[12]["quantity_sold"] = 9000
    assert forecast_weekly_series_sia(rows)["history"][11]["cleaned_qty"] == first["history"][11]["cleaned_qty"]


def test_isolated_sales_for_same_day():
    from sqlalchemy import create_engine
    from app.sql_views import execute_scoped_view_sql
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE v_sales_daily (location_id integer, source_kind text, sale_date text, net_revenue integer)")
        conn.exec_driver_sql("INSERT INTO v_sales_daily VALUES (1,'synthetic','2026-11-15',119537285),(1,'csv_import','2026-11-15',125367660),(2,'csv_import','2026-11-15',200)")
    for kind, total in [("csv_import",125367660),("synthetic",119537285)]:
        _, rows = execute_scoped_view_sql("SELECT sale_date, SUM(net_revenue) AS revenue FROM v_sales_daily GROUP BY sale_date LIMIT 10", [], source_kind=kind, allowed_location_ids={1}, target_engine=engine)
        assert rows == [{"sale_date": "2026-11-15", "revenue": total}]
    engine.dispose()


def test_empty_simulation_is_not_a_zero_result():
    from app.engine.sialite_engine import simulate_replenishment_policies_13w
    for series in ([], [3]*19, [0]*30):
        result = simulate_replenishment_policies_13w({("CH01","SP001"):series}, {})
        assert not result["available"]
        assert "stockout_reduction_pct_pt" not in result

def test_holiday_and_constrained_demand():
    from app.engine.sialite_engine import _is_holiday_week
    assert _is_holiday_week(date(2026,12,28))
    assert not _is_holiday_week(date(2027,1,4))
    rows=weeks(24)
    rows[15].update(quantity_sold=3, lost_days=6)
    data=forecast_weekly_series_sia(rows)
    entry=data["history"][15]
    assert entry["actual_qty"]==3 and entry["cleaned_qty"]==32.5
    assert data["warnings"] and data["insight"] and data["method_note"]
    assert all(m["backtest_weeks"]==13 for m in data["model_comparison"])
    rows[15]["lost_days"]=0
    assert forecast_weekly_series_sia(rows)["history"][15]["cleaned_qty"]==3


def test_eight_week_forecast_frozen_before_test_period():
    from app.engine.sialite_engine import evaluate_eight_weeks, holiday_label
    assert evaluate_eight_weeks(weeks(13)) is None
    rows=weeks(38)
    original=evaluate_eight_weeks(rows)
    for row in rows[-8:]:
        row.update(quantity_sold=1, avg_price=100000, lost_days=5)
    changed=evaluate_eight_weeks(rows)
    assert original["weeks"]==8 and original["method"]==changed["method"]
    for key in ("predicted","baseline","week"):
        assert [x[key] for x in original["points"]]==[x[key] for x in changed["points"]]
    assert original["wape"]!=changed["wape"] and changed["constrained"]==8
    assert "01/01" in holiday_label(date(2026,12,28))
    assert "06/02" in holiday_label(date(2027,2,1))


def test_pooled_error_is_volume_weighted():
    from app.engine.sialite_engine import _score_points
    rows=[dict(actual=a,predicted=0,baseline=10,covered=True,constrained=False) for a in (0,100)]
    assert _score_points(rows)["wape"]==100
    assert _score_points(rows)["baseline"]==100
    assert _score_points(rows[:1])["wape"] is None


def test_annual_forecast_uses_only_training_data():
    from app.engine.sialite_engine import _season_path, evaluate_eight_weeks
    import math
    assert _season_path([0]*30,8)==[0]*8
    assert _season_path([50]*52,8)==pytest.approx([50]*8)
    assert "annual" not in {r["model_code"] for r in forecast_weekly_series_sia(weeks(10))["model_comparison"]}
    rows=weeks(68)
    for i,row in enumerate(rows):
        row["quantity_sold"]=100+25*math.sin(i*2*math.pi/52)
    initial=evaluate_eight_weeks(rows)
    assert initial["wape"] < initial["baseline"]
    assert len(initial["points"])==8
    assert all(p["predicted"]>=0 for p in initial["points"])
    for row in rows[-8:]:
        row["quantity_sold"]=500
    changed=evaluate_eight_weeks(rows)
    assert [p["predicted"] for p in initial["points"]]==[p["predicted"] for p in changed["points"]]


def test_direct_policy_and_score_alignment():
    regular = weeks(48)
    for i, row in enumerate(regular):
        row["quantity_sold"] = 50 + i%4
    result = forecast_weekly_series_sia(regular)
    assert result["selected_model"] == "snaive"
    scores = {r["model_code"]: r["wape_pct"] for r in result["model_comparison"]}
    assert scores["snaive"] == 0
    assert scores["annual"] > 0
    assert len(result["forecast"]) == 8
    import math, random
    rng = random.Random(11)
    for i,row in enumerate(regular):
        row["quantity_sold"]=100+10*math.sin(i*2*math.pi/52)+rng.uniform(-10,10)
    result=forecast_weekly_series_sia(regular)
    assert result["selected_model"]=="annual"
    adjusted = forecast_weekly_series_sia(regular,overrides_by_week={
        result["forecast"][0]["week_start"]:{"adjusted_qty":1000,"reason":"test"}
    })
    assert adjusted["forecast"][1:]==result["forecast"][1:]
    short = forecast_weekly_series_sia(regular[:15])
    assert short["selected_model"] == short["model_comparison"][0]["model_code"]
