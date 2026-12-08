from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import get_store_owner_id, require_permission
from app.services.ai_sales_service import (
    detect_order_anomalies,
    recommend_cross_sell,
    segment_customers_rfm_kmeans,
)

router = APIRouter(prefix="/api/ai", tags=["AI Sales & Orders"])


class CrossSellRequest(BaseModel):
    cart_product_ids: list[int] = Field(default_factory=list)
    limit: int = Field(default=4, ge=1, le=8)


@router.post("/recommendations")
def api_cross_sell_recommendations(
    body: CrossSellRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("pos")),
):
    oid = get_store_owner_id(current_user)
    return recommend_cross_sell(db, oid, body.cart_product_ids, limit=body.limit)


@router.get("/customer-segments")
def api_customer_segments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customers", "pos")),
):
    oid = get_store_owner_id(current_user)
    return segment_customers_rfm_kmeans(db, oid)


@router.get("/order-anomalies")
def api_order_anomalies(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices", "pos")),
):
    oid = get_store_owner_id(current_user)
    return detect_order_anomalies(db, oid)
