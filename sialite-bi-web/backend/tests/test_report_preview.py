from datetime import date
from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import AppUser, DimProduct, DimStore, FactSalesDaily, FactInventoryDaily, SIARole, UserStoreGrant
from app.routers.reports_sync_router import router
from app.security import require_user
from app.routers.sia_router import router as dashboard_router


def test_preview_matches_workbook_and_enforces_permissions():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.include_router(dashboard_router)
    with Session(engine, expire_on_commit=False) as db, TestClient(app) as client:
        user = AppUser(username="reports", password_hash="unused", role=SIARole.ADMIN)
        db.add_all([user, DimStore(id=1, code="A", name="Store A"), DimStore(id=2, code="B", name="Store B"),
                    DimProduct(id=1, sku="001", name="Milk", category_name="Food")])
        db.flush()
        for store in [1, 2]:
            db.add(FactSalesDaily(date=date(2026, 4, 8), product_id=1, location_id=store,
                                  quantity_sold=2, gross_revenue=501, net_revenue=490, discount_amount=11,
                                  cogs=203, orders_count=1))
            db.add(FactInventoryDaily(date=date(2026, 4, 7), product_id=1, location_id=store,
                                      opening_stock=7, quantity_out=2, closing_stock=5, unit_cost=101, inventory_value=505,
                                      lots="F:2026-05-09:1|E:2026-04-07:2|N:2026-05-08:2", unit_name="box"))
        db.add(UserStoreGrant(user_id=user.id, store_id=1))
        db.commit()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[require_user] = lambda: user
        url = "/api/analytics/reports/?start_date=2026-04-01&end_date=2026-04-08"
        assert "sheets" not in client.get(url).json()
        assert len(client.get(url + "&preview=1").json()["sheets"]["sales"]) == 2
        query = url + "&preview=1&location=A&category=Food"
        sheets = client.get(query).json()["sheets"]
        workbook = load_workbook(BytesIO(client.get(query + "&export=xlsx").content))
        assert sheets["sales"][0]["unit_price"] == 250.5
        assert sheets["inventory"][0]["date"] == "2026-04-07"
        assert list(workbook.worksheets[0].values)[4] == tuple(sheets["sku"][0].values())
        for key, name in [("sales", "Ban_Hang"), ("inventory", "Ton_Kho")]:
            headers, data = list(workbook[name].values)
            assert len(sheets[key]) == 1
            assert data == tuple(sheets[key][0][field] for field in headers)
        empty = client.get(url + "&preview=1&category=Other").json()["sheets"]
        assert not any(empty[k] for k in ("sku", "sales", "inventory"))
        # One store has an explicit stockout. Another has not sent a new balance.
        db.add_all([
            FactInventoryDaily(date=date(2026, 4, 8), location_id=2, product_id=1, closing_stock=0),
            FactInventoryDaily(date=date(2026, 4, 9), location_id=1, product_id=1, closing_stock=99),
        ])
        db.commit()
        rows = client.get(url + "&preview=1").json()["sheets"]["inventory"]
        assert {(r["location_code"], r["date"], r["closing_stock"]) for r in rows} == {
            ("A", "2026-04-07", 5), ("B", "2026-04-08", 0),
        }
        dashboard = "/api/sia/dashboard/?start_date=2026-04-08&end_date=2026-04-08"
        data = client.get(dashboard).json()
        assert data["expiry"]["expired"] == 2
        assert data["expiry"]["soon"] == 2
        assert [row["code"] for row in data["expiry"]["rows"]] == ["E", "N", "F"]
        assert data["inventory_kpis"]["ending_inventory_units"] == 5
        assert data["inventory_kpis"]["ending_inventory_value"] == 505
        assert data["trend_series"][-1]["inventory_units"] == 5
        assert client.get(dashboard + "&location=B").json()["inventory_kpis"]["ending_inventory_units"] == 0
        user.role = SIARole.STORE_MANAGER
        db.commit()
        assert client.get(url + "&preview=1&location=B").status_code == 403
        limited = client.get(url + "&preview=1").json()["sheets"]
        assert limited["counts"] == {"sales": 1, "inventory": 1}
        assert limited["sku"][0]["net_revenue"] == 490
        for key in ("sku", "sales", "inventory"):
            assert not {"gross_profit", "unit_cost", "inventory_value", "cogs"} & limited[key][0].keys()


def test_invalid_lot_breakdown():
    import pytest
    from app.services.export_service import parse_lots
    for raw in ("A:2026-02-29:5", "A:2026-04-01:4", "A:2026-04-01:2|a:2026-04-08:3",
                "A:2026-03-10:nan", "A:2026-04-07:0|B:2026-06-01:5"):
        with pytest.raises(ValueError):
            parse_lots(raw, 5)
