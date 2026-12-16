import json
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text

from app.bootstrap_pg import bootstrap_postgres_from_sqlite
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.routers import ai, auth, dashboard, inventory, invoices, partners, products, reports, staff, shifts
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
            if "session_key" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN session_key VARCHAR(32)"))
            if "permissions_json" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN permissions_json TEXT"))
    if insp.has_table("invoices"):
        icols = {c["name"] for c in insp.get_columns("invoices")}
        with engine.begin() as conn:
            if "redeemed_points" not in icols:
                conn.execute(text("ALTER TABLE invoices ADD COLUMN redeemed_points INTEGER NOT NULL DEFAULT 0"))
            if "earned_points" not in icols:
                conn.execute(text("ALTER TABLE invoices ADD COLUMN earned_points INTEGER"))
            if "event_id" not in icols:
                conn.execute(text("ALTER TABLE invoices ADD COLUMN event_id VARCHAR(128)"))
            if "transfer_verified" not in icols:
                conn.execute(text("ALTER TABLE invoices ADD COLUMN transfer_verified BOOLEAN NOT NULL DEFAULT FALSE"))
    if insp.has_table("return_orders"):
        rcols = {c["name"] for c in insp.get_columns("return_orders")}
        with engine.begin() as conn:
            if "event_id" not in rcols:
                conn.execute(text("ALTER TABLE return_orders ADD COLUMN event_id VARCHAR(128)"))
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_return_owner_event "
                "ON return_orders(owner_id, event_id) WHERE event_id IS NOT NULL AND event_id <> ''"
            ))
            if "completed_at" not in rcols:
                conn.execute(text("ALTER TABLE return_orders ADD COLUMN completed_at TIMESTAMP"))
            if "refund_status" not in rcols:
                conn.execute(text("ALTER TABLE return_orders ADD COLUMN refund_status VARCHAR(20) NOT NULL DEFAULT 'PENDING'"))
            if "refund_ref" not in rcols:
                conn.execute(text("ALTER TABLE return_orders ADD COLUMN refund_ref VARCHAR(80)"))
    if insp.has_table("return_items"):
        ricols = {c["name"] for c in insp.get_columns("return_items")}
        with engine.begin() as conn:
            if "sellable_qty" not in ricols:
                conn.execute(text("ALTER TABLE return_items ADD COLUMN sellable_qty INTEGER"))
            if "condition" not in ricols:
                conn.execute(text("ALTER TABLE return_items ADD COLUMN condition VARCHAR(20) NOT NULL DEFAULT 'SELLABLE'"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_extra_columns()
    bootstrap_postgres_from_sqlite(engine)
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
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?|https://[a-z0-9\-]+\.onrender\.com|capacitor://localhost|ionic://localhost)$",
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
from app.routers import tills
app.include_router(tills.router)
app.include_router(shifts.router)
app.include_router(reports.router)
app.include_router(ai.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "retailpro-all-in-one-api",
        "store_name": settings.store_name,
    }


def _find_project_file(filename: str) -> Path | None:
    here = Path(__file__).resolve()
    for candidate in (here.parents[1] / filename, here.parents[2] / filename):
        if candidate.exists():
            return candidate
    return None


def _read_app_version() -> dict:
    vpath = _find_project_file("version.json")
    if vpath:
        try:
            return json.loads(vpath.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"major": 1, "minor": 0, "patch": 1, "versionName": "1.0.001", "versionCode": 10001}


@app.get("/api/app-version")
def get_app_version():
    v = _read_app_version()
    vname = v.get("versionName", "1.0.004")
    return {
        "versionName": vname,
        "versionCode": v.get("versionCode", 10004),
        "download_url": "/api/download-apk",
        "github_download_url": (
            f"https://github.com/thinh3132005/doantotnghiep-demo-clone-v1/releases/download/"
            f"v{vname}/RetailPro-POS-v{vname}.apk"
        ),
    }


@app.get("/api/download-apk")
def download_apk():
    vname = _read_app_version().get("versionName", "1.0.004")
    apk_path = _find_project_file("RetailPro-POS.apk")
    if apk_path:
        return FileResponse(
            path=str(apk_path),
            media_type="application/vnd.android.package-archive",
            filename=f"RetailPro-POS-v{vname}.apk",
        )
    return RedirectResponse(
        url=(
            f"https://github.com/thinh3132005/doantotnghiep-demo-clone-v1/releases/download/"
            f"v{vname}/RetailPro-POS-v{vname}.apk"
        ),
        status_code=302,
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


# Unified single-service Web SPA hosting (used on Render / Docker cloud deploys)
_STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
if _STATIC_DIR.exists() and (_STATIC_DIR / "index.html").exists():
    _ASSETS_DIR = _STATIC_DIR / "assets"
    if _ASSETS_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="spa-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        target_file = (_STATIC_DIR / full_path).resolve()
        try:
            target_file.relative_to(_STATIC_DIR.resolve())
            if full_path and target_file.is_file():
                return FileResponse(str(target_file))
        except ValueError:
            pass
        return FileResponse(str(_STATIC_DIR / "index.html"))
