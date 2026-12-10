"""Dedicated Backend Inspector & External Teammate Integration Router (`/api/integrations/*`).

Allows SIA-Lite to inspect its own Backend database/views directly inside the Web UI,
run 100% standalone today, and later integrate with teammates' POS/Sales and Warehouse/Inventory
backends via REST Pull, Webhook Push, or Shared PostgreSQL DB.
"""

from __future__ import annotations

from datetime import date
import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import (
    TEAMMATE_DATABASE_URL,
    TEAMMATE_INVENTORY_API_URL,
    TEAMMATE_SALES_API_URL,
    TEAMMATE_WEBHOOK_SECRET,
)
from ..database import IS_POSTGRES, get_db
from ..integrations.teammate_connector import (
    get_integration_status,
    ingest_teammate_payload,
    sync_from_teammates,
)
from ..models import (
    AnomalyEvent,
    AppUser,
    DimProduct,
    DimStore,
    FactInventoryDaily,
    FactSalesDaily,
    ForecastOverride,
    ReplenishmentProposal,
    SIAAlert,
    SIARole,
    vn_today,
)
from ..security import require_user
from ..services.llm_service import active_llm_provider
from ..sql_views import ALLOWED_VIEWS

router = APIRouter(prefix="/api/integrations", tags=["Cross-Topic Integrations"])


@router.get("/status/")
def integration_status(_user: AppUser = Depends(require_user)) -> dict[str, Any]:
    return get_integration_status()


@router.get("/overview/")
def backend_overview(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    if user.role != SIARole.ADMIN:
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên mới được xem cấu hình tích hợp hệ thống.")

    table_specs = [
        ("dim_store", "Danh mục Cửa hàng / Kho", DimStore),
        ("dim_product", "Danh mục Sản phẩm (SKU & Tham số)", DimProduct),
        ("fact_sales_daily", "Bảng dữ liệu Bán hàng ngày", FactSalesDaily),
        ("fact_inventory_daily", "Bảng dữ liệu Chốt tồn kho ngày", FactInventoryDaily),
        ("forecast_override", "Bản điều chỉnh Dự báo tuần", ForecastOverride),
        ("replenishment_proposal", "Đề xuất Đặt hàng NCC", ReplenishmentProposal),
        ("anomaly_event", "Sự kiện Bất thường doanh số", AnomalyEvent),
        ("sia_alert", "Cảnh báo vận hành kho", SIAAlert),
        ("app_user", "Tài khoản phân quyền nội bộ", AppUser),
    ]
    tables = [
        {
            "table_name": t_name,
            "label": t_lbl,
            "row_count": int(db.scalar(select(func.count(model_cls.id))) or 0),
        }
        for t_name, t_lbl, model_cls in table_specs
    ]

    base_url = str(request.base_url).rstrip("/")
    llm_prov = active_llm_provider()
    return {
        "service_name": "SIA-Lite Analytics Service (FastAPI)",
        "framework": "Python FastAPI + SQLAlchemy 2.0 + sqlglot AST",
        "database_engine": "PostgreSQL 17 (Row-Level Security)" if IS_POSTGRES else "SQLite WAL nội bộ (sialite.db)",
        "llm_mode": f"Hybrid Cloud ({llm_prov.upper()})" if llm_prov else "Bộ máy NLQ Tiếng Việt nội bộ (Offline sẵn sàng)",
        "swagger_url": f"{base_url}/docs",
        "health_url": f"{base_url}/api/health/",
        "tables": tables,
        "sql_views": sorted(ALLOWED_VIEWS),
        "integration": {
            "standalone_mode": not bool(TEAMMATE_SALES_API_URL or TEAMMATE_INVENTORY_API_URL or TEAMMATE_DATABASE_URL),
            "sales_api_url": TEAMMATE_SALES_API_URL or "Đồng bộ thời gian thực qua Webhook POS",
            "inventory_api_url": TEAMMATE_INVENTORY_API_URL or "Đồng bộ qua API Kho Trung Tâm (:8000)",
            "shared_db_configured": bool(TEAMMATE_DATABASE_URL),
            "webhook_url": f"{base_url}/api/integrations/webhook/",
            "webhook_header": "X-SIA-Webhook-Secret",
            "webhook_secret": "•••••••••••• (đã cấu hình bảo mật)" if TEAMMATE_WEBHOOK_SECRET else "Chưa cấu hình",
            "sample_payload": {
                "sales": [
                    {
                        "date": vn_today().isoformat(),
                        "store_code": "CH01",
                        "sku": "SP001",
                        "quantity_sold": 24,
                        "net_revenue": 864000,
                        "orders_count": 9,
                    }
                ],
                "inventory": [
                    {
                        "date": vn_today().isoformat(),
                        "location_code": "CH01",
                        "sku": "SP001",
                        "closing_stock": 182,
                        "unit_cost": 25500,
                    }
                ],
            },
        },
    }


@router.post("/sync/")
def trigger_teammate_sync(
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    if user.role not in (SIARole.ADMIN, SIARole.MANAGER):
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên hoặc Quản lý mới được kích hoạt đồng bộ dữ liệu POS / Kho.")
    summary = sync_from_teammates(db, actor_username=user.username)
    return {"status": "OK", "summary": summary}


@router.post("/test-push/")
def simulate_teammate_push(
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    if user.role != SIARole.ADMIN:
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên mới được chạy kiểm tra cổng Webhook.")
    sample = {
        "sales": [
            {
                "date": vn_today().isoformat(),
                "store_code": "CH01",
                "sku": "SP001",
                "quantity_sold": 24,
                "net_revenue": 864000,
                "orders_count": 9,
            }
        ],
        "inventory": [
            {
                "date": vn_today().isoformat(),
                "location_code": "CH01",
                "sku": "SP001",
                "closing_stock": 182,
                "unit_cost": 25500,
            }
        ],
    }
    res = ingest_teammate_payload(
        db,
        sample,
        actor_username=user.username,
        source_name="webhook_test_push",
    )
    return {
        "status": "OK",
        "message": f"Đã kiểm tra nhận thành công {res['upserted']} bản ghi qua cổng tích hợp POS / Kho.",
        **res,
    }


@router.post("/webhook/")
async def receive_teammate_webhook(
    request: Request,
    db: Session = Depends(get_db),
    x_sia_webhook_secret: str = Header(default=""),
) -> dict[str, Any]:
    if not hmac.compare_digest(x_sia_webhook_secret or "", TEAMMATE_WEBHOOK_SECRET):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Khóa xác thực X-SIA-Webhook-Secret không hợp lệ.",
        )
    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Payload JSON không hợp lệ.")
    res = ingest_teammate_payload(
        db,
        payload,
        actor_username="teammate_webhook",
        source_name="webhook_push",
    )
    return {"status": "OK", **res}
