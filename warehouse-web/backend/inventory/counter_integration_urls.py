"""Warehouse-owned routes, mounted at /api/inventory/counter/ by the host."""

import os

from django.urls import path
from .counter_discovery import CounterInbound, CounterProducts

from .counter_integration_views import CounterCartView, CounterIssueView, CounterOpenReturnView, CounterReceiveReturnView


discovery_patterns = [
    path('products/', CounterProducts.as_view(), name='counter-products'),
    path('inbound-transfers/', CounterInbound.as_view(), name='counter-inbound-transfers'),
]

urlpatterns = list(discovery_patterns) if os.environ.get('WAREHOUSE_COUNTER_DISCOVERY') == '1' else []

urlpatterns += [
    path('availability/', CounterCartView.as_view(), name='counter-availability'),
    path('issues/', CounterIssueView.as_view(), name='counter-issues'),
    path('returns/', CounterOpenReturnView.as_view(), name='counter-open-return'),
    path('return-receipts/', CounterReceiveReturnView.as_view(), name='counter-receive-return'),
]
