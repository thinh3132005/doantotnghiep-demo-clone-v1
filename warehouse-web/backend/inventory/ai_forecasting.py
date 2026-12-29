"""Phase 1. No validated ML inference provider. Never reconstruct sales from physical stock."""
from typing import Any


def run_ai_demand_forecast(
    *,
    actor=None,
    scope_location_ids: list[int] | None = None,
) -> dict[str, Any]:
    return {'status': 'MISSING_FORECAST', 'detail': 'Mô hình thử nghiệm không dùng cho vận hành. Hãy xem dự báo POS đã xác minh.'}


def get_ai_forecast_analytics(
    *,
    scope_location_ids: list[int],
    series_id: int | None = None,
) -> dict[str, Any]:
    return {'status': 'MISSING_FORECAST', 'detail': 'Mô hình thử nghiệm không dùng cho vận hành. Hãy xem dự báo POS đã xác minh.'}


def generate_ai_replenishment_recommendations(
    *,
    scope_location_ids: list[int],
    urgency_filter: str = "",
    query_text: str = "",
) -> dict[str, Any]:
    return {'status': 'MISSING_FORECAST', 'detail': 'Mô hình thử nghiệm không dùng cho vận hành. Hãy xem dự báo POS đã xác minh.'}
