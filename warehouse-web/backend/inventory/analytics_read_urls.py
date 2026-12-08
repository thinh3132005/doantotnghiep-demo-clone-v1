"""Explicit GET-only integration surface for a scoped Analytics account."""

from django.urls import path

from .analytics_read_views import AnalyticsExpiryView, AnalyticsLedgerView, AnalyticsStockView, AnalyticsTransferView
from .demand_forecast_views import DemandForecastView


def _read(view):
    return view.as_view(http_method_names=['get', 'head', 'options'])


urlpatterns = [
    path('stock/', _read(AnalyticsStockView), name='analytics-stock'),
    path('ledger/', _read(AnalyticsLedgerView), name='analytics-ledger'),
    path('forecasts/', _read(DemandForecastView), name='analytics-forecasts'),
    path('expiry-alerts/', _read(AnalyticsExpiryView), name='analytics-expiry-alerts'),
    path('transfers/', _read(AnalyticsTransferView), name='analytics-transfers'),
]
