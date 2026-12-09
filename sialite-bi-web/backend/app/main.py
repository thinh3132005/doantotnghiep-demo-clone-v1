"""SIA-Lite Standalone FastAPI Application Entrypoint (`uvicorn app.main:app --port 8000`)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, select, text

from .config import DATABASE_URL, FRONTEND_ORIGINS
from .database import Base, IS_POSTGRES, SessionLocal, engine
from .models import AppUser, FactSalesDaily, SIARole
from .routers import auth_router, integration_router, reports_sync_router, sia_router
from .services.seed_service import DEFAULT_USER_PROFILES, seed_sialite_dataset
from .sql_views import ensure_sql_views


def _ensure_user_profile_columns() -> None:
    insp = inspect(engine)
    if insp.has_table("app_user"):
        existing_cols = {c["name"] for c in insp.get_columns("app_user")}
        missing_specs = [
            ("full_name", "VARCHAR(140) NOT NULL DEFAULT ''"),
            ("email", "VARCHAR(160) NOT NULL DEFAULT ''"),
            ("phone", "VARCHAR(40) NOT NULL DEFAULT ''"),
            ("department", "VARCHAR(140) NOT NULL DEFAULT ''"),
        ]
        with engine.begin() as conn:
            for col_name, col_ddl in missing_specs:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE app_user ADD COLUMN {col_name} {col_ddl}"))

    if insp.has_table("system_parameter"):
        sys_cols = {c["name"] for c in insp.get_columns("system_parameter")}
        sys_specs = [
            ("smtp_host", "VARCHAR(120) NOT NULL DEFAULT 'smtp.gmail.com'"),
            ("smtp_port", "INTEGER NOT NULL DEFAULT 587"),
            ("smtp_user", "VARCHAR(160) NOT NULL DEFAULT ''"),
            ("smtp_password", "VARCHAR(160) NOT NULL DEFAULT ''"),
        ]
        with engine.begin() as conn:
            for col_name, col_ddl in sys_specs:
                if col_name not in sys_cols:
                    conn.execute(text(f"ALTER TABLE system_parameter ADD COLUMN {col_name} {col_ddl}"))

    if insp.has_table("password_reset_otp"):
        otp_cols = {c["name"] for c in insp.get_columns("password_reset_otp")}
        if "purpose" not in otp_cols:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE password_reset_otp ADD COLUMN purpose VARCHAR(32) NOT NULL DEFAULT 'PASSWORD_RESET'")
                )


def _backfill_user_profiles(db) -> None:
    dirty = False
    for u in db.scalars(select(AppUser)):
        defaults = DEFAULT_USER_PROFILES.get(
            u.username,
            (
                u.username,
                f"{u.username}@sialite-retail.vn",
                "",
                SIARole.LABELS.get(u.role, "Khối Vận hành"),
            ),
        )
        if not u.full_name:
            u.full_name = defaults[0]
            dirty = True
        if not u.email:
            u.email = defaults[1]
            dirty = True
        if not u.phone and defaults[2]:
            u.phone = defaults[2]
            dirty = True
        if not u.department:
            u.department = defaults[3]
            dirty = True
    if dirty:
        db.commit()


def bootstrap_database() -> None:
    """Create schema, 5 SQL Views (+ PostgreSQL RLS if on Postgres), and auto-seed 400-day dataset on first boot."""
    Base.metadata.create_all(bind=engine)
    _ensure_user_profile_columns()
    ensure_sql_views(engine)
    with SessionLocal() as db:
        if db.scalar(select(FactSalesDaily.id).limit(1)) is None:
            print("[SIA-Lite FastAPI] Khởi tạo lần đầu bộ dữ liệu chuẩn 400 ngày & 4 tài khoản phân quyền...")
            seed_sialite_dataset(db, days=400, actor_username="startup")
        _backfill_user_profiles(db)
        db.execute(text("UPDATE anomaly_event SET explanation = REPLACE(explanation, ' ₫', ' VNĐ') WHERE explanation LIKE '%₫%'"))
        db.execute(text("UPDATE ai_chat_log SET answer_text = REPLACE(answer_text, ' ₫', ' VNĐ') WHERE answer_text LIKE '%₫%'"))
        db.execute(text("DELETE FROM sia_alert WHERE dedup_key LIKE 'pwd-reset-%'"))
        db.execute(text("UPDATE activity_log SET detail = REPLACE(detail, 'vai trò STORE_MANAGER', 'vai trò Cửa hàng trưởng') WHERE detail LIKE '%STORE_MANAGER%'"))
        db.execute(text("UPDATE activity_log SET detail = REPLACE(detail, 'vai trò MANAGER', 'vai trò Quản lý chuỗi') WHERE detail LIKE '%vai trò MANAGER%'"))
        db.execute(text("UPDATE activity_log SET detail = REPLACE(detail, 'vai trò PLANNER', 'vai trò Nhân viên kế hoạch') WHERE detail LIKE '%vai trò PLANNER%'"))
        db.execute(text("UPDATE activity_log SET detail = REPLACE(detail, 'vai trò ADMIN', 'vai trò Quản trị hệ thống') WHERE detail LIKE '%vai trò ADMIN%'"))
        db.commit()


def _run_warehouse_sync_once() -> None:
    from .services.warehouse_sync_service import sync_warehouse_8000_to_sialite

    with SessionLocal() as db:
        try:
            sync_warehouse_8000_to_sialite(
                db,
                source_kind="synthetic",
                actor_username="auto_sync",
                write_audit_log=False,
            )
        except Exception:
            # Warehouse 8000 might be restarting; retry on next tick silently
            pass


async def _warehouse_auto_sync_loop(stop_event: asyncio.Event) -> None:
    # Initial short delay so server finishes booting before first pull
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=3.0)
        return
    except asyncio.TimeoutError:
        pass
    while not stop_event.is_set():
        await asyncio.to_thread(_run_warehouse_sync_once)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=15.0)
        except asyncio.TimeoutError:
            continue


@asynccontextmanager
async def lifespan(_app: FastAPI):
    bootstrap_database()
    stop_event = asyncio.Event()
    sync_task = asyncio.create_task(_warehouse_auto_sync_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        sync_task.cancel()
        try:
            await sync_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="SIA-Lite Standalone Backend API",
    description=(
        "Backend Phân tích Bán hàng – Tồn kho & Dự báo Nhu cầu độc lập (FastAPI + SQLAlchemy 2.0 + sqlglot AST). "
        "Sẵn sàng kết nối với đề tài Bán hàng & Kho của bạn cùng nhóm qua /api/integrations/*."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=512)
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_origin_regex=r"^https://[a-z0-9\-]+\.onrender\.com$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(auth_router.router)
app.include_router(sia_router.router)
app.include_router(reports_sync_router.router)
app.include_router(integration_router.router)


@app.get("/api/health", tags=["System Health"], include_in_schema=False)
@app.get("/api/health/", tags=["System Health"])
def health_check() -> dict:
    return {
        "status": "ok",
        "service": "sialite-standalone-fastapi",
        "database_engine": "postgresql" if IS_POSTGRES else "sqlite",
        "docs_url": "/docs",
    }


# Unified single-service Web SPA hosting (used on Render / Docker cloud deploys)
_STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
if _STATIC_DIR.exists() and (_STATIC_DIR / "index.html").exists():
    _ASSETS_DIR = _STATIC_DIR / "assets"
    if _ASSETS_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="sia-spa-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_sia_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        target = (_STATIC_DIR / full_path).resolve()
        try:
            target.relative_to(_STATIC_DIR.resolve())
            if full_path and target.is_file():
                return FileResponse(str(target))
        except ValueError:
            pass
        return FileResponse(str(_STATIC_DIR / "index.html"))
