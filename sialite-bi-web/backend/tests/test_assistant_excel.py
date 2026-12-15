"""Excel contents and authorization tested against a disposable in-memory database."""

from datetime import datetime, timezone
from io import BytesIO
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import AIChatLog, AppUser, AssistantResult, DimStore, SIARole, UserStoreGrant
from app.routers import sia_router
from app.security import SESSION_COOKIE, create_signed_session_token
from app.services.assistant_export_service import render_assistant_excel


@pytest.fixture
def api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        owner = AppUser(username="owner", password_hash="unused", role=SIARole.ADMIN, is_active=True)
        other = AppUser(username="other", password_hash="unused", role=SIARole.ADMIN, is_active=True)
        db.add_all([owner, other, DimStore(code="CH01", name="Cửa hàng 1"), DimStore(code="CH02", name="Cửa hàng 2")])
        db.commit()
        app.dependency_overrides[get_db] = lambda: db
        monkeypatch.setattr(sia_router, "active_llm_provider", lambda: None)
        monkeypatch.setattr(sia_router, "try_llm_grounded_summary", lambda *args, **kwargs: None)
        monkeypatch.setattr(sia_router, "is_conceptual_or_general_question", lambda q: False)
        # No context manager: avoid running production startup/seeding in this isolated test.
        client = TestClient(app)
        client.cookies.set(SESSION_COOKIE, create_signed_session_token(owner.id, owner.username, owner.role, db))
        yield client, db, owner, other
        client.close()
        app.dependency_overrides.clear()
    engine.dispose()


def test_export_preserves_answer_all_rows_and_current_permissions(api, monkeypatch):
    client, db, owner, other = api
    rows = [{"store_code": "CH01", "net_revenue": 12000.5 + i} for i in range(63)]
    def scoped(sql, params, **kwargs):
        assert kwargs["allowed_location_ids"] == {1, 2}
        assert kwargs["hide_cost_profit"] is False
        return "SELECT authorized", rows
    monkeypatch.setattr(sia_router, "execute_scoped_view_sql", scoped)
    answer = client.post("/api/sia/assistant/", json={"question": "Doanh thu thuần hôm qua?"}).json()
    assert answer["export_available"] is True
    assert len(answer["rows"]) == 50
    monkeypatch.setattr(sia_router, "execute_scoped_view_sql", lambda *args, **kwargs: pytest.fail("Export must use the saved snapshot, never rerun SQL"))
    url = f"/api/sia/assistant/{answer['log_id']}/excel/"
    downloaded = client.get(url)
    assert downloaded.status_code == 200
    assert downloaded.headers["cache-control"] == "no-store"
    workbook = load_workbook(BytesIO(downloaded.content))
    assert workbook.sheetnames == ["Hỏi đáp", "Dữ liệu"]
    assert workbook["Hỏi đáp"]["C7"].value == answer["question"]
    assert workbook["Hỏi đáp"]["C8"].value == answer["answer"]
    assert workbook["Hỏi đáp"]["C9"].value == 63
    assert workbook["Dữ liệu"].max_row == 69
    assert sum(workbook["Dữ liệu"].cell(i, 3).value for i in range(7, 70)) == sum(r["net_revenue"] for r in rows)
    assert workbook["Dữ liệu"]["C7"].data_type == "n"
    assert workbook["Dữ liệu"].auto_filter.ref == "B6:C69"
    assert workbook["Dữ liệu"].freeze_panes == "C7"
    assert all(cell.data_type != "f" for sheet in workbook for row in sheet for cell in row)
    client.cookies.set(SESSION_COOKIE, create_signed_session_token(other.id, other.username, other.role, db))
    assert client.get(url).status_code == 404
    client.cookies.set(SESSION_COOKIE, create_signed_session_token(owner.id, owner.username, owner.role, db))
    db.get(DimStore, 2).is_active = False
    db.commit()
    assert client.get(url).status_code == 403
    client.cookies.clear()
    assert client.get(url).status_code == 401


def test_history_scope_context_and_legacy_threads(api):
    client, db, owner, other = api
    for key in ["default", "default", "chat-a", "chat-b", "chat-a"]:
        log = AIChatLog(username=owner.username, conversation_key=key, question=key)
        db.add(log)
        db.flush()
        sia_router._save_assistant_result(db, owner, {1, 2}, False, {
            "log_id": log.id, "question": key, "answer": "saved", "context": {"step": log.id},
            "rows": [{"value": i} for i in range(67)],
        })
    path = "/api/sia/assistant/history/"
    resp = client.get(path)
    assert "no-store" in resp.headers["cache-control"]
    assert [t["key"] for t in resp.json()["threads"]] == ["chat-a", "chat-b", "legacy-2", "legacy-1"]
    turns = client.get(path+"?key=chat-a").json()["turns"]
    assert [t["context"]["step"] for t in turns] == [3, 5]
    assert len(turns[0]["rows"]) == 50
    assert len(client.get(path+"?key=legacy-2").json()["turns"]) == 1
    client.cookies.set(SESSION_COOKIE, create_signed_session_token(other.id, other.username, other.role, db))
    assert client.get(path).json()["threads"] == []
    assert client.get(path+"?key=chat-a").status_code == 404
    client.cookies.set(SESSION_COOKIE, create_signed_session_token(owner.id, owner.username, owner.role, db))
    db.get(DimStore, 2).is_active = False
    db.commit()
    assert client.get(path).json()["threads"] == []
    assert client.get(path+"?key=chat-a").status_code == 404


def test_role_change_and_missing_result(api):
    client, db, owner, _ = api
    log = AIChatLog(username=owner.username, question="Question", answer_text="Answer")
    db.add(log)
    db.flush()
    db.add(AssistantResult(log_id=log.id, user_id=owner.id, store_ids_json="[]", hide_cost_profit=False, payload_json=json.dumps({"log_id": log.id, "question": "Question", "answer": "Answer", "rows": []})))
    owner.role = SIARole.STORE_MANAGER
    db.commit()
    assert client.get(f"/api/sia/assistant/{log.id}/excel/").status_code == 401
    client.cookies.set(SESSION_COOKIE, create_signed_session_token(owner.id, owner.username, owner.role, db))
    assert client.get(f"/api/sia/assistant/{log.id}/excel/").status_code == 403
    assert client.get("/api/sia/assistant/99999/excel/").status_code == 404


def test_store_manager_scope_and_masking_are_preserved(api, monkeypatch):
    client, db, owner, _ = api
    owner.role = SIARole.STORE_MANAGER
    db.add(UserStoreGrant(user_id=owner.id, store_id=1))
    db.commit()
    client.cookies.set(SESSION_COOKIE, create_signed_session_token(owner.id, owner.username, owner.role, db))
    def scoped(sql, params, **kwargs):
        assert kwargs["allowed_location_ids"] == {1}
        assert kwargs["hide_cost_profit"] is True
        return "SELECT authorized", [{"store_code": "CH01", "net_revenue": 100}]
    monkeypatch.setattr(sia_router, "execute_scoped_view_sql", scoped)
    answer = client.post("/api/sia/assistant/", json={"question": "Doanh thu thuần hôm qua?"}).json()
    result = client.get(f"/api/sia/assistant/{answer['log_id']}/excel/")
    assert result.status_code == 200
    wb = load_workbook(BytesIO(result.content))
    assert wb["Dữ liệu"]["B7"].value == "CH01"
    assert wb["Dữ liệu"].max_column == 3


def test_conceptual_and_empty_answers_export(api, monkeypatch):
    client, _, _, _ = api
    monkeypatch.setattr(sia_router, "is_conceptual_or_general_question", lambda q: True)
    monkeypatch.setattr(sia_router, "answer_general_or_conceptual_question", lambda *args, **kwargs: ("Giải thích tồn kho", ""))
    answer = client.post("/api/sia/assistant/", json={"question": "Tồn kho là gì?"}).json()
    assert answer["export_available"] is False
    response = client.get(f"/api/sia/assistant/{answer['log_id']}/excel/")
    assert response.status_code == 200
    wb = load_workbook(BytesIO(response.content))
    assert wb["Hỏi đáp"]["C8"].value == "Giải thích tồn kho"
    assert "không có bảng số liệu" in wb["Dữ liệu"]["B6"].value


def test_literal_text_dates_and_numeric_types():
    payload = {"log_id": 7, "question": "=HYPERLINK(\"https://example.com\")", "answer": "#REF!", "rows": [{"sku": "00123", "product_name": "=1+1", "date": "2026-12-13", "units_sold": 0, "gross_margin_pct": 12.5}]}
    wb = load_workbook(BytesIO(render_assistant_excel(payload, username="Nhân viên", created_at=datetime.now(timezone.utc))))
    assert wb["Hỏi đáp"]["C7"].data_type == "s"
    assert wb["Hỏi đáp"]["C8"].data_type == "s"
    assert wb["Dữ liệu"]["B7"].value == "00123"
    assert wb["Dữ liệu"]["C7"].data_type == "s"
    assert wb["Dữ liệu"]["D7"].data_type == "d"
    assert wb["Dữ liệu"]["E7"].value == 0
    assert wb["Dữ liệu"]["F7"].value == 12.5
