import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.models import User, Invoice
from app.routers import auth, staff, invoices, reports, partners, inventory, ai, products
from app.security import create_access_token, get_user_permissions


@pytest.mark.parametrize("raw", [None, "", "bad", "{}", "[]", '["inventory"]',
                                '["refunds"]', '["pos", "admin"]', '["pos", null]'])
def test_invalid_grants_are_empty(raw):
    assert get_user_permissions(User(role="CASHIER", parent_owner_id=1, permissions_json=raw)) == []


def test_staff_session(tmp_path, monkeypatch):
    monkeypatch.setattr(auth.settings, "sialite_sync_secret", "test-only")
    engine = create_engine("sqlite:///" + str(tmp_path / "permissions.db"),
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    for router in (auth, staff, invoices, reports, partners, inventory, ai, products):
        app.include_router(router.router)

    def sessions():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = sessions
    owners = []
    with Session(engine) as db:
        for name in ["owner", "other"]:
            user = User(username=name, full_name=name, password_hash="unused")
            db.add(user)
            db.flush()
            token = create_access_token(user.id, user.username, user.role, user.session_key)
            owners.append({"Authorization": "Bearer " + token})
        db.commit()
    owner, other = owners
    with TestClient(app) as c:
        form = dict(username="worker", full_name="Staff", password="example-only")
        for invalid in [None, [], ["refunds"], ["warehouse"], ["pos", "staff"]]:
            assert c.post("/api/staff", headers=owner, json=dict(form, permissions=invalid)).status_code == 422
        result = c.post("/api/staff", headers=owner, json=dict(form, permissions=["pos"]))
        assert result.status_code == 201, result.text
        uid = result.json()["id"]
        url = f"/api/staff/{uid}"
        login = c.post("/api/auth/login", json=dict(form, login_role="staff"))
        assert login.status_code == 200, login.text
        employee = {"Authorization": "Bearer " + login.json()["access_token"]}
        with Session(engine) as db:
            db.add_all([Invoice(owner_id=1, code="own", cashier_id=uid),
                        Invoice(owner_id=1, code="peer", cashier_id=1),
                        Invoice(owner_id=2, code="other", cashier_id=2)])
            db.commit()
        assert [x["code"] for x in c.get("/api/invoices", headers=employee).json()] == ["own"]
        assert c.get("/api/invoices/2", headers=employee).status_code == 404
        for path in ["staff", "staff/access-history", "reports/overview", "returns", "ai/order-anomalies"]:
            assert c.get("/api/" + path, headers=employee).status_code == 403
        assert c.put("/api/customers/1", headers=employee, json={"name":"Test"}).status_code == 403
        assert c.put(url, headers=employee, json={"permissions":["invoices"]}).status_code == 403
        assert c.put(url, headers=other, json={"permissions":[]}).status_code == 404
        assert c.put(url, headers=owner, json={"role":"ADMIN"}).status_code == 422
        assert c.put(url, headers=owner, json={"permissions":["refunds"]}).status_code == 422
        assert c.put(url, headers=owner, json={"permissions":["invoices","refunds"]}).status_code == 200
        assert len(c.get("/api/invoices", headers=employee).json()) == 2
        assert c.get("/api/products", headers=employee).status_code == 403
        assert c.put(url, headers=owner, json={"permissions":["pos"], "expected_permissions":["pos"]}).status_code == 409
        assert c.put(url, headers=owner, json={"permissions":[]}).status_code == 200
        assert c.get("/api/auth/me", headers=employee).json()["permissions"] == []
        assert c.get("/api/invoices", headers=employee).status_code == 403
        assert c.put(url, headers=owner, json={"is_active":False}).status_code == 200
        assert c.get("/api/auth/me", headers=employee).status_code == 401
        assert c.post("/api/auth/sync-from-sialite", headers={"X-Sync-Secret":"test-only"},
                      json={"username":"worker","password_hash":"unused"}).status_code == 409
        assert c.put(url, headers=owner, json={"is_active":True}).status_code == 200
        assert c.get("/api/auth/me", headers=employee).status_code == 401
        assert c.get("/api/staff/access-history", headers=other).json() == []
        history = c.get("/api/staff/access-history", headers=owner).json()
        assert len(history) == 5 and form["password"] not in str(history)
        assert history[2]["before"]["permissions"] == ["invoices","refunds"]
        assert history[2]["after"]["permissions"] == []
