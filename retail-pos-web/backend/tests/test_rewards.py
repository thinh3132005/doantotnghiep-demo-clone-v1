from types import SimpleNamespace as Row

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Customer, Product, User
from app.routers import invoices as api
from app.schemas import InvoiceCreate, ReturnOrderCreate
from app.services.rewards import reward_limit


@pytest.mark.parametrize("cost,balance,limit", [
    (0, 100, 0), (100000, 100, 0), (105000, 100, 0),
    (99000, 100, 0), (90000, 100, 20), (60000, 100, 50),
    (60000, 9, 0), (60000, 10, 10), (60000, 19, 10),
])
def test_limit(cost, balance, limit):
    p = Product(id=1, is_active=True, cost_price=cost, sale_price=100000, stock_qty=10)
    item = Row(product_id=1, quantity=1, discount=0, unit_price=None)
    assert reward_limit(balance, {1: p}, [item])["max_points"] == limit


@pytest.fixture
def shop(monkeypatch):
    for prefix in ("sale", "return"):
        for target in ("warehouse", "sialite"):
            monkeypatch.setattr(api, f"sync_{prefix}_to_{target}", lambda *a, **k: None)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(username="test", full_name="test", password_hash="unused")
        db.add(user)
        db.flush()
        prod = Product(owner_id=user.id, name="tea", sku="tea", sale_price=50000, cost_price=45000, stock_qty=20)
        c = Customer(owner_id=user.id, name="test", code="KH", points=20)
        db.add_all([prod, c])
        db.commit()
        body = InvoiceCreate(customer_id=c.id, event_id="sale1", items=[dict(product_id=prod.id, quantity=2)],
                             redeem_points=20, paid_amount=100000)
        yield db, user, c, body


def test_sale_and_split_return(shop):
    db, user, c, body = shop
    assert api.quote_rewards(body, db, user)["max_points"] == 20
    inv = api.create_invoice(body, db, user)
    assert (inv.total_amount, inv.change_amount, inv.earned_points, c.points) == (98000, 2000, 9, 9)
    assert api.create_invoice(body, db, user).id == inv.id and c.points == 9
    for event, expected in [("ret1", 14), ("ret2", 20)]:
        req = ReturnOrderCreate(invoice_id=inv.id, event_id=event, expected_return_count=int(event == "ret2"),
                                items=[dict(product_id=body.items[0].product_id, quantity=1)])
        quote = api.preview_return(req, db, user)
        assert quote["refund_amount"] == 49000 and c.points + quote["points_change"] == expected
        assert api.create_return_order(req, db, user, 49000).refund_amount == 49000
        assert c.points == expected
    assert c.total_spent == 0


def test_cancel(shop):
    db, user, c, body = shop
    inv = api.create_invoice(body, db, user)
    with pytest.raises(HTTPException) as denied:
        api.cancel_invoice(inv.id, db, user)
    assert denied.value.status_code == 409
    assert c.points == 9 and c.total_spent == 98000
    assert db.get(Product, body.items[0].product_id).stock_qty == 18


@pytest.mark.parametrize("change", [dict(discount_amount=100), dict(redeem_points=5),
    dict(redeem_points=30), dict(paid_amount=50000), dict(customer_id=None), dict(payment_method="DEBT")])
def test_reject(shop, change):
    db, user, c, body = shop
    with pytest.raises(HTTPException):
        api.create_invoice(body.model_copy(update=change), db, user)
    assert c.points == 20


def test_earn_only(shop):
    db, user, c, body = shop
    body.redeem_points = 0
    inv = api.create_invoice(body, db, user)
    assert c.points == 30 and inv.earned_points == 10
