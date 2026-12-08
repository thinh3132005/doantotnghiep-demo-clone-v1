"""Warehouse-owned routes, mounted at /api/inventory/counter/ by the host."""

from django.urls import path

from .counter_integration_views import CounterCartView, CounterIssueView, CounterOpenReturnView, CounterReceiveReturnView


urlpatterns = [
    path('availability/', CounterCartView.as_view(), name='counter-availability'),
    path('issues/', CounterIssueView.as_view(), name='counter-issues'),
    path('returns/', CounterOpenReturnView.as_view(), name='counter-open-return'),
    path('return-receipts/', CounterReceiveReturnView.as_view(), name='counter-receive-return'),
]
