import json
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import inspect, text

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.routers import ai, auth, dashboard, inventory, invoices, partners, products, reports, staff
from app.seed import seed_database


def _ensure_extra_columns() -> None:
    insp = inspect(engine)
    if insp.has_table("products"):
        cols = {c["name"] for c in insp.get_columns("products")}
        with engine.begin() as conn:
            if "lead_time_days" not in cols:
                conn.execute(text("ALTER TABLE products ADD COLUMN lead_time_days INTEGER NOT NULL DEFAULT 5"))
            if "moq" not in cols:
                conn.execute(text("ALTER TABLE products ADD COLUMN moq INTEGER NOT NULL DEFAULT 10"))
            if "pack_size" not in cols:
                conn.execute(text("ALTER TABLE products ADD COLUMN pack_size INTEGER NOT NULL DEFAULT 6"))
    if insp.has_table("users"):
        ucols = {c["name"] for c in insp.get_columns("users")}
        with engine.begin() as conn:
            if "date_of_birth" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN date_of_birth VARCHAR(20)"))
            if "gender" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN gender VARCHAR(20)"))
            if "address" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN address VARCHAR(255)"))
            if "id_number" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN id_number VARCHAR(30)"))
            if "store_name" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN store_name VARCHAR(150)"))
            if "parent_owner_id" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN parent_owner_id INTEGER"))
            if "permissions_json" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN permissions_json TEXT"))
    if insp.has_table("invoices"):
        icols = {c["name"] for c in insp.get_columns("invoices")}
        with engine.begin() as conn:
            if "event_id" not in icols:
                conn.execute(text("ALTER TABLE invoices ADD COLUMN event_id VARCHAR(128)"))
            if "transfer_verified" not in icols:
                conn.execute(text("ALTER TABLE invoices ADD COLUMN transfer_verified BOOLEAN NOT NULL DEFAULT 0"))
    if insp.has_table("return_orders"):
        rcols = {c["name"] for c in insp.get_columns("return_orders")}
        with engine.begin() as conn:
            if "event_id" not in rcols:
                conn.execute(text("ALTER TABLE return_orders ADD COLUMN event_id VARCHAR(128)"))
            if "refund_status" not in rcols:
                conn.execute(text("ALTER TABLE return_orders ADD COLUMN refund_status VARCHAR(20) NOT NULL DEFAULT 'PENDING'"))
            if "refund_ref" not in rcols:
                conn.execute(text("ALTER TABLE return_orders ADD COLUMN refund_ref VARCHAR(80)"))
    if insp.has_table("return_items"):
        ricols = {c["name"] for c in insp.get_columns("return_items")}
        with engine.begin() as conn:
            if "condition" not in ricols:
                conn.execute(text("ALTER TABLE return_items ADD COLUMN condition VARCHAR(20) NOT NULL DEFAULT 'SELLABLE'"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_extra_columns()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="RetailPro All-in-One API (POS + Kho + SIA-Lite BI)",
    version="2.0.0",
    description="Hệ thống Web Quản lý Bán hàng, Kho & Phân tích Dự báo BI thống nhất cho Đồ án Tốt nghiệp",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?|capacitor://localhost|ionic://localhost)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(products.router)
app.include_router(inventory.router)
app.include_router(invoices.router)
app.include_router(partners.router)
app.include_router(staff.router)
app.include_router(reports.router)
app.include_router(ai.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "retailpro-all-in-one-api",
        "store_name": settings.store_name,
    }


def _read_app_version() -> dict:
    vpath = Path(__file__).resolve().parents[2] / "version.json"
    if vpath.exists():
        try:
            return json.loads(vpath.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"major": 1, "minor": 0, "patch": 1, "versionName": "1.0.001", "versionCode": 10001}


@app.get("/api/app-version")
def get_app_version():
    v = _read_app_version()
    return {
        "versionName": v.get("versionName", "1.0.001"),
        "versionCode": v.get("versionCode", 10001),
        "download_url": "/api/download-apk",
    }


@app.get("/api/download-apk")
def download_apk():
    apk_path = Path(__file__).resolve().parents[2] / "RetailPro-POS.apk"
    if not apk_path.exists():
        raise HTTPException(status_code=404, detail="Chưa có file RetailPro-POS.apk")
    vname = _read_app_version().get("versionName", "1.0.001")
    return FileResponse(
        path=str(apk_path),
        media_type="application/vnd.android.package-archive",
        filename=f"RetailPro-POS-v{vname}.apk",
    )


@app.post("/api/translate")
async def translate_ui(request: Request):
    from app.services.translate_service import translate_batch

    body = await request.json()
    texts = body.get("texts") if isinstance(body, dict) else []
    if not isinstance(texts, list):
        texts = []
    source = str(body.get("source") or "vi") if isinstance(body, dict) else "vi"
    target = str(body.get("target") or "en") if isinstance(body, dict) else "en"
    translations = translate_batch([str(x) for x in texts[:150]], source=source, target=target)
    return {"translations": translations}
