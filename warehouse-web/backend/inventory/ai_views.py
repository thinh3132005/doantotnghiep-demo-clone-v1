"""REST API views for AI Demand Forecasting (ML + Backtest) & Smart Replenishment."""

from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffLocationGrant

from .ai_forecasting import (
    generate_ai_replenishment_recommendations,
    get_ai_forecast_analytics,
    run_ai_demand_forecast,
)
from .permissions import can_view_stock


def _user_stock_scope(user) -> list[int]:
    grants = StaffLocationGrant.objects.filter(user=user).select_related("location")
    return [g.location_id for g in grants if can_view_stock(user, g.location)]


class AiDemandForecastAnalyticsView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        scope = _user_stock_scope(request.user)
        if not scope:
            return Response({"detail": "Bạn chưa có quyền xem dữ liệu dự báo Kho."}, status=403)
        raw_id = request.query_params.get("series_id")
        series_id = None
        if raw_id is not None:
            if not raw_id.isascii() or not raw_id.isdecimal():
                return Response({"detail": "Mã chuỗi dự báo không hợp lệ."}, status=400)
            series_id = int(raw_id)
        payload = get_ai_forecast_analytics(scope_location_ids=scope, series_id=series_id)
        if "detail" in payload:
            return Response(payload, status=404)
        if payload.get('status') == 'MISSING_FORECAST':
            return Response(payload, status=404)
        return Response(payload, headers={"Cache-Control": "no-store"})


class AiDemandForecastRunView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        scope = _user_stock_scope(request.user)
        if not scope:
            return Response({"detail": "Bạn chưa có quyền chạy dự báo nhu cầu Kho."}, status=403)
        payload = run_ai_demand_forecast(actor=request.user, scope_location_ids=scope)
        if payload.get("status") in ("EMPTY", "MISSING_FORECAST"):
            return Response(payload, status=400)
        return Response(payload, status=201, headers={"Cache-Control": "no-store"})


class AiReplenishmentRecommendationsView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        scope = _user_stock_scope(request.user)
        if not scope:
            return Response({"detail": "Bạn chưa có quyền xem gợi ý nhập hàng Kho."}, status=403)
        urgency = request.query_params.get("urgency", "").strip()
        q = request.query_params.get("q", "").strip()
        payload = generate_ai_replenishment_recommendations(
            scope_location_ids=scope,
            urgency_filter=urgency,
            query_text=q,
        )
        if payload.get('status') == 'MISSING_FORECAST':
            return Response(payload, status=404)
        return Response(payload, headers={"Cache-Control": "no-store"})
