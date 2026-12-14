from datetime import datetime
from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.models import User, Invoice, InvoiceItem, ReturnOrder, ReturnItem, RefundEvent
from app.routers import reports, dashboard
from app.security import require_store_owner


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(reports.wh, "with_stock", lambda owner, products: products)
    engine = create_engine("sqlite:///" + str(tmp_path / "report.db"), connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(id=1, username="demo", full_name="Test", password_hash="unused")
        inv = Invoice(owner_id=1, code="A", subtotal=110000, discount_amount=10000,
                      total_amount=100000, paid_amount=100000, cogs_total=60000,
                      items=[InvoiceItem(product_name="Tea", sku="T", quantity=5, unit_price=24000,
                                         line_total=110000, discount=10000, cost_price=12000)])
        ret = ReturnOrder(owner_id=1, code="R", invoice=inv, refund_amount=40000,
                          items=[ReturnItem(product_name="Tea", sku="T", quantity=2,
                                            unit_price=20000, line_total=40000)])
        db.add_all([user, inv, ret])
        db.commit()
        yield db, user, inv, ret


def report(db, date):
    return reports._build_report_data(db, 1, *reports._parse_range(date, date))


@pytest.mark.parametrize("state", ["PENDING", "RECONCILE", "REFUNDED"])
def test_refund_states(data, state):
    db, user, inv, ret = data
    ret.refund_status = state
    db.commit()
    result = report(db, inv.created_at.date().isoformat())
    s = result["summary"]
    assert (s["gross_revenue"], s["total_discount"], s["actual_revenue"]) == (120000, 20000, 60000)
    assert s["total_refunds"] == (40000 if state == "REFUNDED" else 0)
    assert s["pending_refunds"] == (40000 if state == "PENDING" else 0)
    assert s["reconcile_refunds"] == (40000 if state == "RECONCILE" else 0)
    assert s["estimated_refund_dates"] == int(state == "REFUNDED")
    assert s["total_cogs"] == 36000 and s["gross_profit"] == 24000
    assert result["top_products"][0]["profit"] == 24000
    kpis = dashboard.get_dashboard_summary(db, user)["kpis"]
    assert kpis["today_profit"] == kpis["month_profit"] == 24000


def test_receipt_and_payment_in_different_periods(data):
    db, user, inv, ret = data
    inv.created_at = ret.created_at = datetime(2026, 1, 31, 23, 59, 59, 999999)
    ret.completed_at = datetime(2026, 2, 1)
    ret.items[0].condition = "MIXED"
    ret.items[0].sellable_qty = 1
    ret.refund_status = "REFUNDED"
    ret.refund_history.append(RefundEvent(actor_id=1, actor_name="Test", previous_status="PENDING",
        refund_status="REFUNDED", amount=40000, created_at=datetime(2026, 2, 2)))
    db.commit()
    assert report(db, "2026-01-31")["summary"]["actual_revenue"] == 100000
    day = report(db, "2026-02-01")["summary"]
    assert (day["actual_revenue"], day["gross_profit"], day["total_refunds"]) == (-40000, -28000, 0)
    paid = report(db, "2026-02-02")
    assert paid["summary"]["total_refunds"] == paid["daily"][0]["refunds"] == 40000
    assert paid["summary"]["actual_revenue"] == paid["summary"]["gross_profit"] == 0
    assert paid["summary"]["estimated_refund_dates"] == 0
    assert reports._build_report_data(db, 2, *reports._parse_range("2026-02-01","2026-02-02"))["daily"] == []


def test_excel_and_quarantine(data):
    db, user, inv, ret = data
    ret.items[0].condition = "QUARANTINED"
    db.commit()
    app = FastAPI()
    app.include_router(reports.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_store_owner] = lambda: user
    with TestClient(app) as client:
        summary = client.get("/api/reports/overview").json()["summary"]
        assert summary["recovered_cost"] == 0 and summary["gross_profit"] == 0
        wb = load_workbook(BytesIO(client.get("/api/reports/export-excel").content))
        values = dict(wb["TongQuan"].values)
        assert values["Lợi nhuận gộp (VND)"] == 0
        assert values["Tiền đã hoàn theo ngày xác nhận (VND)"] == 0
        assert wb["DoanhThuNgay"]["F2"].value == 40000
        assert wb["TopSanPham"]["C2"].value == 3
    ret.status = "PENDING_RECEIPT"
    db.commit()
    assert report(db, inv.created_at.date().isoformat())["summary"]["actual_revenue"] == 100000
