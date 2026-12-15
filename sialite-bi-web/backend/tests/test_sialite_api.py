"""End-to-end automated acceptance tests for the standalone SIA-Lite FastAPI Backend."""

from __future__ import annotations

from functools import partial

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app import database, main
from app.models import AppUser
from app.routers import sia_router


def test_full_standalone_sialite_backend(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}", connect_args={"check_same_thread": False})
    sessions = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    for module in (database, main):
        monkeypatch.setattr(module, "engine", engine)
        monkeypatch.setattr(module, "SessionLocal", sessions)
    monkeypatch.setattr(main, "_run_warehouse_sync_once", lambda: None)
    monkeypatch.setattr(sia_router, "execute_scoped_view_sql", partial(sia_router.execute_scoped_view_sql, target_engine=engine))
    monkeypatch.setattr(sia_router, "active_llm_provider", lambda: None)
    monkeypatch.setattr(sia_router, "try_llm_grounded_summary", lambda *args, **kwargs: None)
    try:
        with TestClient(main.app) as client:
            with sessions() as db:
                for user in db.scalars(select(AppUser)):
                    user.email = user.username + "@gmail.com"
                db.commit()
            run_scenarios(client)
    finally:
        engine.dispose()


def run_scenarios(client):
    def login(name):
        return client.post("/api/admin/login/", json={"portal": "owner" if name == "cht_ch01" else "system_admin", "username": name + "@gmail.com", "password": "SIALite@2026"})

    # 1. Health & OpenAPI
    h = client.get("/api/health/").json()
    assert h["status"] == "ok"
    assert h["service"] == "sialite-standalone-fastapi"

    # 2. Store Manager (cht_ch01) RBAC & Store-level RLS + Cost/Profit Masking
    r_login_sm = login("cht_ch01")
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

    # 3. Sales roles cannot sign into analytics. Admin: Replenishment + Forecast Override + 50-Question Benchmark
    client.cookies.clear()
    for name in ("planner01", "manager01"):
        assert login(name).status_code == 403
    assert login("admin01").status_code == 200

    from app.security import SESSION_COOKIE
    original = client.cookies.get(SESSION_COOKIE)
    assert login("admin01").status_code == 200
    current = client.cookies.get(SESSION_COOKIE)
    sessions = client.get("/api/admin/account/").json()["sessions"]
    assert len(sessions) == 2
    old = next(x for x in sessions if not x["current"])
    assert client.post("/api/admin/account/sessions/revoke/", json={"id":old["id"]}).status_code == 200
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, original)
    assert client.get("/api/admin/account/").status_code == 401
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, current)
    assert len(client.get("/api/admin/account/").json()["sessions"]) == 1

    fc = client.get("/api/sia/forecast/?sku=SP001&location=CH01").json()
    assert fc["forecast_bundle"]["status"] == "READY"
    assert len(fc["forecast_bundle"]["forecast"]) == 8
    evaluation = client.get("/api/sia/alerts/?source_kind=synthetic&preset=30d").json()["evaluation"]
    assert evaluation["planted_events"] == 4
    assert evaluation["precision_pct"] is None
    assert client.get("/api/sia/alerts/?source_kind=synthetic&location=CH01&preset=30d").json()["evaluation"]["planted_events"] == 1

    repl = client.get("/api/sia/replenishment/").json()
    sp001_ch01 = next(x for x in repl["proposals"] if x["sku"] == "SP001" and x["location_code"] == "CH01")
    assert sp001_ch01["final_qty"] == 216

    assert repl["policy_simulation"]["available"]
    assert repl["policy_simulation"]["evaluation_weeks"] == 13
    assert not repl["summary"]["held_count"]
    for question in ("Phân nhóm ABC XYZ SP003", "Phân nhóm SP003", "Dự báo SP001 CH01"):
        answer = client.post("/api/sia/assistant/", json={"question": question}).json()
        assert not answer["blocked"]
        if "SP003" in question:
            groups = client.get("/api/sia/abc-xyz/").json()["items"]
            assert answer["rows"][0]["abc_xyz"] == next(x["abc_xyz"] for x in groups if x["sku"]=="SP003")
        else:
            assert len(answer["rows"]) == 8
    # 50-question benchmark >= 80% accuracy & 100% attack block
    bench = client.post("/api/sia/assistant/", json={"action": "run_benchmark_50"}).json()
    assert bench["business_accuracy_pct"] >= 80.0
    assert bench["attack_block_rate_pct"] == 100.0

    # 4. Date-stamped Exports (XLSX, Supplier PO)
    exp_xlsx = client.get("/api/analytics/reports/?section=sales&start_date=2026-11-01&end_date=2026-11-15&export=xlsx")
    assert exp_xlsx.status_code == 200
    assert 'filename="MartVi_Insight_Ban_Hang_tu_01-11-2026_den_15-11-2026.xlsx"' in exp_xlsx.headers["content-disposition"]
    assert exp_xlsx.content.startswith(b"PK")

    for fmt in ("csv","pdf"):
        assert client.get("/api/analytics/reports/?export="+fmt).status_code == 400


    # Cross-page consistency, role-scoped workflow, and read-only import preview.
    dash = client.get("/api/sia/dashboard/").json()
    report = client.get("/api/analytics/reports/?preview=1").json()
    groups = {i["sku"]: i["abc_xyz"] for i in client.get("/api/sia/abc-xyz/").json()["items"]}
    for row in dash["sku_table"] + report["sheets"]["sku"]:
        assert row["abc_xyz"] == groups[row["sku"]]
    assert sum(c["net_revenue"] for row in dash["heatmap"]["rows"] for c in row["cells"]) == sum(x["net_revenue"] for x in dash["trend_series"])
    assert dash["inventory_kpis"]["low_stock_count"] == len(dash["low_stock_skus"])
    answer = client.post("/api/sia/assistant/",json={"question":"Top 3 sản phẩm doanh thu cao nhất 30 ngày gần nhất?"}).json()
    assert [(x["sku"],x["net_revenue"]) for x in answer["rows"]] == [(x["sku"],x["net_revenue"]) for x in dash["top_skus"][:3]]
    for q in ("CH01","zzzz9999"):
        assert client.post("/api/sia/assistant/",json={"question":q}).json()["blocked"]
    rank = client.post("/api/sia/assistant/",json={"question":"Cửa hàng nào hết hàng nhiều nhất và ưu tiên nhập mã nào?"}).json()
    assert "cách_tính" in rank["understood"]
    for endpoint in ("/api/analytics/data-sync/", "/api/integrations/overview/"):
        status = client.get(endpoint)
        assert status.status_code == 200
        assert not any(key in status.text for key in ("excel_file_path","webhook_secret","swagger_url","database_engine",":8000"))
    assert client.get("/docs").status_code == 404
    from io import BytesIO
    from openpyxl import Workbook, load_workbook
    sync="/api/analytics/data-sync/"
    def upload(headers, rows, preview=True):
        wb=Workbook()
        wb.active.append(headers)
        for row in rows:
            wb.active.append(row)
        buf=BytesIO()
        wb.save(buf)
        return client.post(sync, files={"file":("test.xlsx",buf.getvalue())},data={"preview":"1" if preview else "0"})
    assert client.post(sync,files={"file":("test.csv",b"abc")}).status_code==400
    assert client.post(sync,json={"mode":"csv_sales"}).status_code==400
    for kind in ("sales","inventory"):
        template=client.get("/api/sia/admin/?template="+kind+"_xlsx")
        assert load_workbook(BytesIO(template.content)).active["A1"].value=="date"
        result=client.post(sync,files={"file":("test.xlsx",template.content)},data={"preview":"1"})
        assert result.json()["summary"]["records_rejected"]==0
    sales=["date","store_code","sku","quantity_sold","orders_count"]
    row=["2026-01-01","CH01","SP001",4,2]
    preview=upload(sales,[row,row]).json()["summary"]
    assert preview["records_rejected"]==1
    for count in ["", "1.5"]:
        invalid=upload(sales,[row[:-1]+[count]]).json()["summary"]
        assert invalid["records_rejected"] == 1 and "orders_count" in invalid["notes"][0]
    url = "/api/sia/replenishment/"
    assert client.post(url,json={"action":"submit_approval"}).status_code == 400
    line = next(i for i in repl["proposals"] if i["status"]=="DRAFT")
    assert client.post(url,json={"action":"adjust_qty","id":line["id"],"qty":999999999,"reason":"test invalid quantity"}).status_code == 400
    scope = {"proposal_ids":[line["id"]], "location":line["location_code"], "supplier":line["supplier_code"]}
    assert client.post(url,json={**scope,"action":"submit_approval","supplier":"NONE"}).status_code == 409
    assert client.post(url,json={**scope,"action":"submit_approval"}).json()["submitted_count"] == 1
    assert client.post(url,json={**scope,"action":"approve"}).status_code == 200

    shipment={**scope,"code":line["code"],"reference":"TEST-001"}
    assert client.post(url,json={**shipment,"action":"mark_received"}).status_code == 409
    for event in ("mark_sent","mark_transit","mark_received"):
        assert client.post(url,json={**shipment,"action":event}).status_code == 200
        assert client.post(url,json={**shipment,"action":event}).status_code == 409
    sync="/api/analytics/data-sync/"
    def inventory(qty):
        return upload(["date","location_code","sku","closing_stock"],[["2026-01-01","CH01","SP001",qty]],False)
    assert inventory(99).json()["summary"]["inventory_rows"]==1
    def latest():
        return next(x for x in client.get(sync).json()["sync_logs"] if x["can_undo"])
    first=latest()
    assert inventory(25).status_code==200
    second=latest()
    def undo(log):
        return client.post(sync,json={"mode":"undo_import","log_id":log["id"]}).status_code
    assert undo(first)==409
    assert undo(second)==200
    assert undo(first)==200
    assert undo(first)==409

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
