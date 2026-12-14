"""HTTP tests against disposable POS data. No production credentials or warehouse writes."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import main
from app.database import Base, get_db
from app.models import Customer, Product, ReturnOrder, StockLedger, User
from app.routers import invoices
from app.security import get_current_user


@pytest.fixture
def counter(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "pos.db"),
                           connect_args={"check_same_thread": False, "timeout": 15})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    main._ensure_extra_columns()
    for action in ("sale", "return"):
        for service in ("warehouse", "sialite"):
            monkeypatch.setattr(invoices, f"sync_{action}_to_{service}", Mock())
    with Session(engine) as db:
        db.add(User(id=1, username="shop", full_name="Shop", password_hash="unused"))
        for uid in [2, 3]:
            db.add(User(id=uid, parent_owner_id=1, username=f"cashier{uid}", full_name="Test",
                        permissions_json='["invoices","pos"]', role="CASHIER", password_hash="unused"))
        db.add(Customer(id=1, owner_id=1, code="C", name="Demo"))
        for i in (1, 2):
            db.add(Product(id=i, owner_id=1, sku=str(i), name=str(i), sale_price=10000, stock_qty=100))
        db.commit()

    def sessions():
        with Session(engine) as db:
            yield db

    app = FastAPI()
    app.include_router(invoices.router)
    app.dependency_overrides[get_db] = sessions

    from fastapi import Request

    def cashier(request: Request):
        with Session(engine) as db:
            return db.get(User, int(request.headers.get("x-test-user", "2")))

    app.dependency_overrides[get_current_user] = cashier
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def item(pid, qty):
    return {"product_id": pid, "quantity": qty}


def sell(client, lines, discount=0):
    result = client.post("/api/invoices", json={"items": lines, "customer_id": 1,
                         "discount_amount": discount, "event_id": "sale"})
    assert result.status_code == 201, result.text
    return result.json()["id"]


def payload(inv, count, key, lines):
    return {"invoice_id": inv, "expected_return_count": count, "event_id": key, "items": lines}


def check(db_engine, tickets, qty, points, refund, stock2=100):
    with Session(db_engine) as db:
        orders = db.scalars(select(ReturnOrder)).all()
        assert len(orders) == tickets
        assert sum(o.refund_amount for o in orders) == refund
        assert db.get(Product, 1).stock_qty == qty
        assert db.get(Product, 2).stock_qty == stock2
        assert db.get(Customer, 1).points == points
        assert len(db.scalars(select(StockLedger).where(StockLedger.ref_type == "RETURN")).all()) == tickets
    assert invoices.sync_return_to_warehouse.call_count == tickets
    assert invoices.sync_return_to_sialite.call_count == tickets


@pytest.mark.parametrize("sizes", [[1]*10, [1]*25, [3, 2, 5]])
def test_partial_limit(counter, sizes):
    client, engine = counter
    sold = sum(sizes)
    inv = sell(client, [item(1, sold)])
    returned = 0
    for n, qty in enumerate(sizes):
        body = payload(inv, n, f"ret-{n}", [item(1, qty)])
        preview = client.post("/api/returns/preview", json=body)
        assert preview.status_code == 200 and preview.json()["refund_amount"] == qty*10000
        response = client.post("/api/returns", json=body)
        assert response.status_code == 201, response.text
        returned += qty
        check(engine, n+1, 100-sold+returned, sold-returned, returned*10000)
    extra = client.post("/api/returns", json=payload(inv, len(sizes), "extra", [item(1, 1)]))
    assert extra.status_code == 400
    check(engine, len(sizes), 100, 0, sold*10000)


def test_two_products_and_rounding(counter):
    client, engine = counter
    inv = sell(client, [item(1, 2), item(2, 3)], discount=3333)
    for n, pid in enumerate([1, 2, 1, 2, 2]):
        if n == 3:
            bad = payload(inv, n, "extra-a", [item(1, 1), item(2, 1)])
            assert client.post("/api/returns", json=bad).status_code == 400
        result = client.post("/api/returns", json=payload(inv, n, f"r{n}", [item(pid, 1)]))
        assert result.status_code == 201, result.text
    check(engine, 5, 100, 0, 46667)
    assert client.post("/api/returns", json=payload(inv, 5, "extra", [item(2, 1)])).status_code == 400


def test_replay_twenty_times(counter):
    client, engine = counter
    inv = sell(client, [item(1, 10)])
    body = payload(inv, 0, "receipt", [item(1, 3)])
    results = [client.post("/api/returns", json=body) for _ in range(20)]
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    for change, status in [({"items":[item(1, 2)]},409), ({"reason":"changed"},409),
                           ({"event_id":"another"},409), ({"event_id":None},422),
                           ({"event_id":"new","expected_return_count":1,"items":[item(1,0)]},422),
                           ({"event_id":"new","expected_return_count":1,"items":[item(1,1)]*2},400)]:
        assert client.post("/api/returns", json={**body, **change}).status_code == status
    check(engine, 1, 93, 7, 30000)
    # The same quantity with a fresh ID and current version is a NEW, valid physical return.
    again = client.post("/api/returns", json=payload(inv, 1, "fresh", [item(1, 3)]))
    assert again.status_code == 201 and again.json()["id"] != results[0].json()["id"]
    check(engine, 2, 96, 4, 60000)


@pytest.mark.parametrize("same_key", [True,False])
def test_two_cashiers_http(counter, same_key):
    client, engine = counter
    inv = sell(client, [item(1, 10)])
    barrier = Barrier(2)
    def send(uid):
        body = payload(inv, 0, "one" if same_key else f"r-{uid}", [item(1, 3)])
        barrier.wait(timeout=5)
        return client.post("/api/returns", json=body, headers={"x-test-user":str(uid)})
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(send, [2,3]))
    assert sorted(r.status_code for r in results) == ([201,201] if same_key else [201,409])
    assert len({r.json()["id"] for r in results if r.status_code==201}) == 1
    check(engine, 1, 93, 7, 30000)


@pytest.mark.parametrize("permission,can_sell,can_read,can_return", [
    ("pos", True, True, False),
    ("invoices", False, True, True),
    ("customers", False, False, False),
])
def test_staff_sales_permissions(counter, permission, can_sell, can_read, can_return):
    import json
    client, engine = counter
    with Session(engine) as db:
        db.get(User, 2).permissions_json = json.dumps([permission])
        db.commit()
    result = client.post("/api/invoices", json={"items": [item(1, 1)], "event_id": "check-role"})
    assert result.status_code == (201 if can_sell else 403)
    assert client.get("/api/invoices").status_code == (200 if can_read else 403)
    assert client.get("/api/returns").status_code == (200 if can_return else 403)
    assert client.get("/api/integration/v074/completed-sales").status_code == 403


def test_manual_refund_permissions_and_history(counter):
    client, engine = counter
    inv = sell(client, [item(1, 2)])
    data = payload(inv, 0, "return", [item(1, 1)])
    assert client.post("/api/returns", json={**data, "refund_status": "REFUNDED"}).status_code == 409
    ticket = client.post("/api/returns", json=data).json()
    url = f"/api/returns/{ticket['id']}/refund"
    paid = {"refund_status": "REFUNDED"}
    assert client.put(url, json=paid).status_code == 403
    with Session(engine) as db:
        db.get(User, 3).permissions_json = '["invoices","refunds"]'
        db.add(User(id=4, username="other", full_name="Other", password_hash="unused"))
        db.commit()
    assert client.put(url, json=paid, headers={"x-test-user":"4"}).status_code == 404
    result = client.put(url, headers={"x-test-user":"3"},
                        json={"refund_status":"RECONCILE","note":"Check","refund_ref":" TX "})
    assert result.status_code == 200, result.text
    owner = {"x-test-user":"1"}
    assert client.put(url, headers=owner, json={**paid, "expected_status":"PENDING"}).status_code == 409
    result = client.put(url, headers=owner, json=paid)
    assert result.status_code == 200, result.text
    assert client.put(url, headers=owner, json={"refund_status":"PENDING"}).status_code == 409
    history = client.get("/api/returns").json()[0]["refund_history"]
    assert [e["actor_id"] for e in history] == [3, 1]
    assert history[0]["note"] == "Check" and history[1]["refund_ref"] == "TX"


def test_racing_refund_and_cap(counter):
    client, engine = counter
    inv = sell(client, [item(1, 2)])
    urls = []
    for i in range(2):
        ticket = client.post("/api/returns", json=payload(inv, i, f"ret{i}", [item(1,1)])).json()
        urls.append(f"/api/returns/{ticket['id']}/refund")
    def pay(url):
        return client.put(url, headers={"x-test-user":"1"}, json={"refund_status":"REFUNDED"})
    barrier = Barrier(2)

    def submit(_):
        barrier.wait()
        return pay(urls[0]).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, range(2))) == [200, 409]
    with Session(engine) as db:
        db.get(ReturnOrder, ticket["id"]).refund_amount += 1
        db.commit()
    assert pay(urls[1]).status_code == 409
    assert len(client.get("/api/returns").json()[1]["refund_history"]) == 1
