"""Run POS and real Django counter handlers across loopback on isolated SQLite files."""
import json
import os
from pathlib import Path
import subprocess
import secrets

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import warehouse_sync as wh
from app.database import Base
from app.models import User, Invoice, Product, Customer, ReturnOrder, StockLedger
from app.routers import invoices as api
from app.schemas import InvoiceCreate, ReturnOrderCreate, ReturnRefundUpdate


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    fixture = Path(__file__).with_name("warehouse_http_fixture.py")
    venv = fixture.parents[3] / "warehouse-web" / "backend" / ".venv"
    python = Path(os.getenv("WAREHOUSE_TEST_PYTHON", venv / ("Scripts/python.exe" if os.name=="nt" else "bin/python")))
    if not python.is_file():
        pytest.skip("Set WAREHOUSE_TEST_PYTHON to the Django interpreter")
    password = secrets.token_hex(20)
    proc = subprocess.Popen([str(python),str(fixture),str(tmp_path/"warehouse.db")],
        env={**os.environ, "TEST_WAREHOUSE_PASSWORD":password},stdout=subprocess.PIPE,text=True)
    try:
        config = json.loads(proc.stdout.readline())
        monkeypatch.setattr(wh.settings, "warehouse_api_url", f"http://127.0.0.1:{config['port']}")
        monkeypatch.setattr(wh.settings, "warehouse_sync_user", config["actor"])
        monkeypatch.setattr(wh.settings, "warehouse_sync_password", password)
        monkeypatch.setattr(wh.settings, "warehouse_bindings", {1:("SHOP","C-P1")})
        monkeypatch.setattr(api,"sync_sale_to_sialite",lambda *a:None)
        monkeypatch.setattr(api,"sync_return_to_sialite",lambda *a:None)
        yield config
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_live_counter(warehouse, tmp_path, monkeypatch):
    pair = wh.binding(1)
    def stock():
        return wh.available(pair, ["COUNTER","SECOND"])
    assert stock() == {"counter":4,"second":1}
    with pytest.raises(HTTPException):
        wh.available(dict(pair,stock_location_code="OTHER"),["COUNTER"])


    engine = create_engine("sqlite:///" + str(tmp_path/"sales.db"))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(username="owner", full_name="owner", password_hash="unused")
        cust = Customer(owner_id=1, code="C", name="Test")
        db.add_all([user, cust] + [Product(owner_id=1, sku=k, name=k, stock_qty=99,
                    sale_price=10000) for k in ["COUNTER","SECOND"]])
        db.commit()
        body = InvoiceCreate(event_id="checkout", customer_id=1, paid_amount=50000,
            items=[dict(product_id=1, quantity=3),dict(product_id=2,quantity=2)])
        with pytest.raises(HTTPException):
            api.create_invoice(body, db, user)
        assert stock()["counter"] == 4 and not db.scalar(select(Invoice))
        body.items.pop()
        body.event_id="second-sale"
        # Drop a successful issue response after Django commits. Retry the same event.
        real = api.sync_sale_to_warehouse
        def lose_response(**kwargs):
            real(**kwargs)
            raise HTTPException(503,"lost confirmation")
        with monkeypatch.context() as m:
            m.setattr(api,"sync_sale_to_warehouse",lose_response)
            with pytest.raises(HTTPException):
                api.create_invoice(body,db,user)
        assert not db.scalar(select(Invoice)) and stock()["counter"] == 1
        inv = api.create_invoice(body, db, user)
        assert api.create_invoice(body,db,user).id == inv.id
        assert stock()["counter"] == 1 and cust.points == 3
        issue = wh.call("issues",dict(pair,sale_ref=inv.code),read=True)
        assert issue["lines"][0]["allocations"] == [
            dict(lot_id=warehouse["early"],quantity="2.000000"),
            dict(lot_id=warehouse["late"],quantity="1.000000")]
        with pytest.raises(HTTPException):
            api.create_invoice(body.model_copy(update={"customer_id":None}),db,user)
        req = ReturnOrderCreate(invoice_id=inv.id,event_id="open",expected_return_count=0,
                                items=[dict(product_id=1,quantity=2)])
        ret = api.create_return_order(req,db,user)
        assert api.create_return_order(req,db,user).id == ret.id
        assert ret.status == "PENDING_RECEIPT" and cust.points == 3 and stock()["counter"] == 1
        with pytest.raises(HTTPException):
            api.update_return_refund(ret.id, ReturnRefundUpdate(refund_status="REFUNDED"), db,user)
        with pytest.raises(HTTPException):
            api.reconcile_return(ret.id,db,user)
        portion = dict(line_ref=issue["lines"][0]["line_ref"],quantity="1",lot_id=warehouse["early"])
        command = dict(event_id="verify", return_ref=ret.code, stock_location_code="C-P1",reason="QC",
            portions=[dict(portion,checks=warehouse["checks"]),
                      dict(portion,checks=warehouse["checks"] | {"packaging":"FAIL"})])
        wh.call("return-receipts",command)
        wh.call("return-receipts",command)
        for _ in range(2):
            assert api.reconcile_return(ret.id,db,user).status == "COMPLETED"
            assert stock()["counter"] == 2 and cust.points == 1 and cust.total_spent == 10000
        assert db.get(Product,1).stock_qty == 99 and not db.scalar(select(StockLedger))
    engine.dispose()
