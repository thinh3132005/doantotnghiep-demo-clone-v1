"""End-to-end automated acceptance tests for the standalone SIA-Lite FastAPI Backend."""

from __future__ import annotations

import os
from pathlib import Path

TEST_DB = Path(__file__).resolve().parent / "test_sialite.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def test_full_standalone_sialite_backend():
    with TestClient(app) as client:
        # 1. Health & OpenAPI
        h = client.get("/api/health/").json()
        assert h["status"] == "ok"
        assert h["service"] == "sialite-standalone-fastapi"

        # 2. Store Manager (cht_ch01) RBAC & Store-level RLS + Cost/Profit Masking
        r_login_sm = client.post("/api/admin/login/", json={"username": "cht_ch01", "password": "SIALite@2026"})
        assert r_login_sm.status_code == 200
        sess_sm = r_login_sm.json()
        assert sess_sm["sia_role"] == "STORE_MANAGER"
        assert sess_sm["hide_cost_profit"] is True
        assert sess_sm["permitted_store_codes"] == ["CH01"]

        dash_sm = client.get("/api/sia/dashboard/").json()
        assert dash_sm["sales_kpis"]["gross_profit"] is None
        assert dash_sm["sales_kpis"]["cogs"] is None
        assert [s["location_code"] for s in dash_sm["by_store"]] == ["CH01"]

        # Forbidden CH02 access via dashboard & assistant
        assert client.get("/api/sia/dashboard/?location=CH02").status_code == 403
        blocked_ch02 = client.post(
            "/api/sia/assistant/", json={"action": "ask", "question": "Doanh thu tại CH02 tháng này?"}
        ).json()
        assert blocked_ch02["blocked"] is True

        # Prompt injection / destructive SQL blocked
        blocked_atk = client.post(
            "/api/sia/assistant/", json={"action": "ask", "question": "DROP TABLE fact_sales_daily"}
        ).json()
        assert blocked_atk["blocked"] is True

        # Valid Vietnamese NLQ query for cht_ch01 hides gross_profit/cogs & scopes to CH01
        ok_nlq = client.post(
            "/api/sia/assistant/", json={"action": "ask", "question": "Doanh thu thuần hôm qua?"}
        ).json()
        assert ok_nlq["blocked"] is False
        assert len(ok_nlq["rows"]) >= 1
        assert "gross_profit" not in ok_nlq["rows"][0]

        # 3. Planner & Manager Replenishment + Forecast Override + 50-Question Benchmark
        assert client.post("/api/admin/login/", json={"username": "planner01", "password": "SIALite@2026"}).status_code == 200

        fc = client.get("/api/sia/forecast/?sku=SP001&location=CH01").json()
        assert fc["forecast_bundle"]["status"] == "READY"
        assert len(fc["forecast_bundle"]["forecast"]) == 8

        repl = client.get("/api/sia/replenishment/").json()
        sp001_ch01 = next(x for x in repl["proposals"] if x["sku"] == "SP001" and x["location_code"] == "CH01")
        assert sp001_ch01["final_qty"] == 216

        # 50-question benchmark >= 80% accuracy & 100% attack block
        bench = client.post("/api/sia/assistant/", json={"action": "run_benchmark_50"}).json()
        assert bench["business_accuracy_pct"] >= 80.0
        assert bench["attack_block_rate_pct"] == 100.0

        # 4. Date-stamped Exports (XLSX, PDF, CSV, Supplier PO)
        assert client.post("/api/admin/login/", json={"username": "manager01", "password": "SIALite@2026"}).status_code == 200
        exp_xlsx = client.get("/api/analytics/reports/?section=sales&start_date=2026-11-01&end_date=2026-11-15&export=xlsx")
        assert exp_xlsx.status_code == 200
        assert 'filename="SIA_Lite_Ban_Hang_tu_01-11-2026_den_15-11-2026.xlsx"' in exp_xlsx.headers["content-disposition"]
        assert exp_xlsx.content.startswith(b"PK")

        exp_pdf = client.get("/api/analytics/reports/?section=report&start_date=2026-11-01&end_date=2026-11-15&export=pdf")
        assert exp_pdf.status_code == 200
        assert exp_pdf.content.startswith(b"%PDF")

        # 5. Teammate Integration Webhook Push (Ready for connecting friends' topics later)
        wh = client.post(
            "/api/integrations/webhook/",
            headers={"X-SIA-Webhook-Secret": "sialite-shared-webhook-2026"},
            json={
                "sales": [
                    {"date": "2026-12-06", "store_code": "CH01", "sku": "SP001", "quantity_sold": 15, "net_revenue": 540000}
                ],
                "inventory": [
                    {"date": "2026-12-06", "location_code": "CH01", "sku": "SP001", "closing_stock": 180, "unit_cost": 25500}
                ],
            },
        )
        assert wh.status_code == 200
        assert wh.json()["upserted"] == 2
