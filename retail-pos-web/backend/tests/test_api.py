import os
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402


def _auth_header(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"username": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_full_retail_workflow_and_multi_tenant_isolation():
    with TestClient(app) as client:
        # 1. Health & Gmail-only Auth
        assert client.get("/api/health").status_code == 200
        assert client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).status_code == 400

        headers_a = _auth_header(client, "alohapoker1992@gmail.com", "admin123")
        me = client.get("/api/auth/me", headers=headers_a)
        assert me.status_code == 200

        # 2. Store A has 20 seeded products
        dash_a = client.get("/api/dashboard/summary", headers=headers_a)
        assert dash_a.status_code == 200
        assert dash_a.json()["kpis"]["total_products"] == 20

        # 3. Create Store B (a brand-new Gmail user)
        db = SessionLocal()
        try:
            user_b = User(
                username="shopb",
                full_name="Chủ Shop B",
                email="shopb.test@gmail.com",
                password_hash=hash_password("shopb123"),
                role="ADMIN",
                is_active=True,
            )
            db.add(user_b)
            db.commit()
        finally:
            db.close()

        headers_b = _auth_header(client, "shopb.test@gmail.com", "shopb123")

        # 4. Verify Store B starts completely EMPTY (0 products, 0 categories, 0 invoices, 0 customers)
        assert client.get("/api/products", headers=headers_b).json() == []
        assert client.get("/api/categories", headers=headers_b).json() == []
        assert client.get("/api/invoices", headers=headers_b).json() == []
        assert client.get("/api/customers", headers=headers_b).json() == []
        assert client.get("/api/dashboard/summary", headers=headers_b).json()["kpis"]["total_products"] == 0

        # 5. Store B can create its own SP001 without conflicting with Store A's SP001
        prod_b = client.post(
            "/api/products",
            headers=headers_b,
            json={
                "sku": "SP001",
                "name": "Áo thun Cotton Shop B",
                "unit": "Cái",
                "cost_price": 80000,
                "sale_price": 150000,
                "stock_qty": 10,
                "min_stock": 2,
            },
        )
        assert prod_b.status_code == 201, prod_b.text
        prod_b_id = prod_b.json()["id"]

        # Store B sells 2 units -> stock becomes 8
        inv_b = client.post(
            "/api/invoices",
            headers=headers_b,
            json={
                "items": [{"product_id": prod_b_id, "quantity": 2}],
                "paid_amount": 300000,
                "payment_method": "CASH",
            },
        )
        assert inv_b.status_code == 201, inv_b.text
        assert client.get("/api/products", headers=headers_b).json()[0]["stock_qty"] == 8

        # Store A STILL has exactly 20 products and cannot see Store B's product or invoice
        prods_a = client.get("/api/products", headers=headers_a).json()
        assert len(prods_a) == 20
        assert all(p["name"] != "Áo thun Cotton Shop B" for p in prods_a)

        # Store B exports its own Excel report cleanly
        excel_b = client.get("/api/reports/export-excel", headers=headers_b)
        assert excel_b.status_code == 200
        assert "spreadsheetml" in excel_b.headers["content-type"]
