from types import SimpleNamespace as Row
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Product, User
from app.routers import invoices as api
from app.schemas import InvoiceCreate, ReturnOrderCreate
from app.services.refunds import calculate_return, allocate_net


def line(i, value, qty=1):
    return Row(id=i, product_id=i, product_name=str(i), line_total=value, quantity=qty)


def sale(total, *items):
    return Row(total_amount=total, paid_amount=total, change_amount=0, items=items)


def request(i, qty=1):
    return Row(product_id=i, quantity=qty, condition="SELLABLE")


def test_proportional():
    inv = sale(400000, line(1, 300000), line(2, 200000))
    assert allocate_net(inv) == {1: 240000, 2: 160000}
    assert calculate_return(inv, [], [request(2)])[0] == 160000
    assert calculate_return(inv, [], [request(1), request(2)])[0] == 400000


@pytest.mark.parametrize("total", [0, 1, 2, 100, 101, 299, 300])
def test_rounding(total):
    inv = sale(total, line(1, 100, 3), line(2, 100, 3), line(3, 100, 3))
    previous = []
    for pid in [3, 1, 2] * 3:
        amount, _ = calculate_return(inv, previous, [request(pid)])
        previous.append(Row(refund_amount=amount, items=[line(pid, amount)]))
    assert sum(r.refund_amount for r in previous) == total


def test_reject():
    inv = sale(50, line(1, 100, 2))
    for items in [[request(1), request(1)], [request(1, 3)], [request(2)]]:
        with pytest.raises(HTTPException):
            calculate_return(inv, [], items)
    inv.paid_amount = 20
    with pytest.raises(HTTPException):
        calculate_return(inv, [], [request(1)])
    inv.paid_amount = 50
    old = Row(refund_amount=50, items=[line(1, 50)])
    assert calculate_return(inv, [old], [request(1)])[0] == 0


def test_return_transaction(monkeypatch):
    for prefix in ("sale", "return"):
        for target in ("warehouse", "sialite"):
            monkeypatch.setattr(api, f"sync_{prefix}_to_{target}", lambda *a, **k: None)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        user = User(username="test", full_name="demo", password_hash="unused")
        db.add(user)
        db.flush()
        prod = Product(owner_id=user.id, sku="demo", name="demo", stock_qty=10, sale_price=110)
        db.add(prod)
        db.commit()
        inv = api.create_invoice(InvoiceCreate(items=[dict(product_id=prod.id, quantity=3, discount=30)],
                                                discount_amount=100, paid_amount=500), db, user)
        def body(event, qty):
            return ReturnOrderCreate(invoice_id=inv.id, event_id=event, expected_return_count={"a":0,"b":1,"c":2}[event],
                                     items=[dict(product_id=prod.id, quantity=qty)])
        assert api.preview_return(body("a", 1), db, user)["refund_amount"] == 67
        assert prod.stock_qty == 7
        first = api.create_return_order(body("a", 1), db, user)
        assert first.refund_amount == 67
        assert api.create_return_order(body("a", 1), db, user).id == first.id
        assert prod.stock_qty == 8
        assert api.create_return_order(body("b", 2), db, user).refund_amount == 133
        assert prod.stock_qty == 10
        with pytest.raises(HTTPException):
            api.cancel_invoice(inv.id, db, user)
        with pytest.raises(HTTPException):
            api.create_return_order(body("c", 1), db, user)
        assert prod.stock_qty == 10
