from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Product, User, StockLedger, ReturnOrder, Invoice, Customer
from app.routers import invoices as api
from app.schemas import InvoiceCreate, ReturnOrderCreate, ReturnRefundUpdate


@pytest.fixture
def store(tmp_path, monkeypatch):
    db_engine = create_engine("sqlite:///" + str(tmp_path / "returns.db"))
    Base.metadata.create_all(db_engine)
    for op in ("sale", "return"):
        for target in ("warehouse", "sialite"):
            monkeypatch.setattr(api, f"sync_{op}_to_{target}", Mock())
    with Session(db_engine) as db:
        user = User(username="owner", full_name="owner", password_hash="unused")
        db.add(user)
        db.flush()
        customer = Customer(owner_id=user.id, code="KH", name="Test")
        prod = Product(owner_id=user.id, sku="milk", name="Milk", stock_qty=20, sale_price=10000)
        db.add_all([prod, customer])
        db.commit()
        api.create_invoice(InvoiceCreate(customer_id=customer.id, items=[
            dict(product_id=prod.id, quantity=10)]), db, user)
    yield db_engine
    db_engine.dispose()


def request(event, count=0, qty=3, condition="SELLABLE"):
    return ReturnOrderCreate(invoice_id=1, event_id=event, expected_return_count=count,
                             items=[dict(product_id=1, quantity=qty, condition=condition)])


def test_no_cancel_even_for_owner(store):
    with Session(store) as db:
        for _ in range(2):
            with pytest.raises(HTTPException) as blocked:
                api.cancel_invoice(1, db, db.get(User, 1))
            assert blocked.value.status_code == 409
        assert db.get(Invoice, 1).status == "COMPLETED"
        assert db.get(Product, 1).stock_qty == 10
        assert db.get(Customer, 1).points == 10
        assert db.get(Customer, 1).total_spent == 100000
        assert db.scalars(select(StockLedger.ref_type)).all() == ["SALE"]


@pytest.mark.parametrize("same_key", [True, False])
def test_simultaneous_requests(store, same_key):
    start = Barrier(2)
    def submit(event):
        with Session(store) as db:
            user = db.get(User, 1)
            start.wait(timeout=5)
            try:
                return api.create_return_order(request(event), db, user).id
            except HTTPException as exc:
                return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = sorted(workers.map(submit, ["a", "a" if same_key else "b"]))
    assert results == ([1, 1] if same_key else [1, 409])
    api.sync_return_to_warehouse.assert_called_once()
    api.sync_return_to_sialite.assert_called_once()
    with Session(store) as db:
        assert len(db.scalars(select(ReturnOrder)).all()) == 1
        assert db.scalars(select(StockLedger.qty_change).where(StockLedger.ref_type == "RETURN")).all() == [3]
        assert db.get(Product, 1).stock_qty == 13
        assert db.get(Customer, 1).points == 7
        assert db.get(Customer, 1).total_spent == 70000


def test_return_limits_and_quarantine(store):
    with Session(store) as db:
        user = db.get(User, 1)
        first = api.create_return_order(request("a"), db, user)
        for body, status in [(request(" "), 422), (request("a", qty=2), 409),
                             (request("b"), 409), (request("c", 1, 8), 400)]:
            with pytest.raises(HTTPException) as exc:
                api.create_return_order(body, db, user)
            assert exc.value.status_code == status
            db.rollback()
        assert db.get(Product, 1).stock_qty == 13
        api.update_return_refund(first.id, ReturnRefundUpdate(refund_status="REFUNDED"), db, user)
        assert api.create_return_order(request("a"), db, user).id == first.id
        api.create_return_order(request("q", 1, 2, "QUARANTINED"), db, user)
        assert db.get(Product, 1).stock_qty == 13
        api.create_return_order(request("last", 2, 5), db, user)
        assert db.get(Product, 1).stock_qty == 18
        assert db.get(Customer, 1).points == 0
        with pytest.raises(HTTPException):
            api.cancel_invoice(1, db, user)
        assert db.get(Product, 1).stock_qty == 18
        assert db.get(Invoice, 1).status == "COMPLETED"
