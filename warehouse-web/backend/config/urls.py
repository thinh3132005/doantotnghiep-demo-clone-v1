"""API routes shared by the customer website and internal Admin Panel."""

from pathlib import Path
from django.http import FileResponse, Http404, JsonResponse
from django.urls import include, path, re_path

from access_audit.auth_views import admin_login, admin_logout, admin_session
from access_audit.views import AdminAccessView
from inventory.transfer_views import TransferView
from inventory.location_catalog_views import LocationCatalogView
from inventory.product_catalog import ProductCatalogView
from inventory.stocktake_views import StocktakeView
from inventory.delivery_return_views import DeliveryReturnView
from inventory.warehouse_access_views import WarehouseAccessView
from inventory.ai_views import (
    AiDemandForecastAnalyticsView,
    AiDemandForecastRunView,
    AiReplenishmentRecommendationsView,
)
from inventory.demand_forecast_views import DemandForecastView
from inventory.replenishment_views import ReplenishmentAllocationPreviewView, ReplenishmentPreviewView, ReplenishmentProposalView
from inventory.views import StockLedgerHistoryView, StockSnapshotView
from inventory.receiving_views import PurchaseReceiptView
from inventory.qc_views import QCView, QCEvidenceView, QCEvidenceDownloadView
from inventory.expiry_alerts import ExpiryAlertView
from inventory.purchase_views import (
    PurchaseOrderApproveView,
    PurchaseOrderClosureView,
    PurchaseOrderDetailView,
    PurchaseOrderPdfView,
    PurchaseOrderSendView,
    PurchaseOrderSupplierResponseView,
    PurchaseOrderView,
)
from inventory.supplier_price_views import (
    SupplierPriceVersionApproveView,
    SupplierPriceVersionDetailView,
    SupplierPriceVersionDraftFromRejectedView,
    SupplierPriceVersionListView,
    SupplierPriceVersionRejectView,
    SupplierPriceVersionSubmitView,
    SupplierPriceVersionWithdrawView,
)
from inventory.supplier_views import SupplierDetailView, SupplierListView


def health(_request):
    """Process liveness only; it does not assert database readiness."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("api/inventory/counter/", include("inventory.counter_integration_urls")),
    path("api/inventory/analytics/", include("inventory.analytics_read_urls")),
    path("api/inventory/replenishment/preview/", ReplenishmentPreviewView.as_view(), name="replenishment-preview"),
    path("api/inventory/replenishment/allocation-preview/", ReplenishmentAllocationPreviewView.as_view(), name="replenishment-allocation-preview"),
    path("api/inventory/replenishment/proposals/", ReplenishmentProposalView.as_view(), name="replenishment-proposals"),
    path("api/inventory/demand-forecasts/", DemandForecastView.as_view(), name="inventory-demand-forecasts"),
    path("api/inventory/ai/demand-forecasts/", AiDemandForecastAnalyticsView.as_view(), name="inventory-ai-demand-forecasts"),
    path("api/inventory/ai/demand-forecasts/run/", AiDemandForecastRunView.as_view(), name="inventory-ai-demand-forecasts-run"),
    path("api/inventory/ai/replenishment-recommendations/", AiReplenishmentRecommendationsView.as_view(), name="inventory-ai-replenishment"),
    path("api/inventory/delivery-returns/", DeliveryReturnView.as_view(), name="inventory-delivery-returns"),
    path("api/inventory/stocktakes/", StocktakeView.as_view(), name="inventory-stocktakes"),
    path("api/inventory/transfers/", TransferView.as_view(), name="inventory-transfers"),
    path("api/inventory/location-catalog/<str:kind>/", LocationCatalogView.as_view(), name="inventory-location-catalog"),
    path("api/inventory/location-catalog/<str:kind>/<int:item_id>/", LocationCatalogView.as_view(), name="inventory-location-catalog-detail"),
    path("api/inventory/product-catalog/<str:kind>/", ProductCatalogView.as_view(), name="inventory-product-catalog"),
    path("api/inventory/product-catalog/<str:kind>/<int:item_id>/", ProductCatalogView.as_view(), name="inventory-product-catalog-detail"),
    path("api/inventory/expiry-alerts/", ExpiryAlertView.as_view(), name="inventory-expiry-alerts"),
    path("api/health/", health, name="health"),
    path("api/inventory/access/", WarehouseAccessView.as_view(), name="warehouse-access"),
    path("api/admin/session/", admin_session, name="admin-session"),
    path("api/admin/login/", admin_login, name="admin-login"),
    path("api/admin/logout/", admin_logout, name="admin-logout"),
    path("api/admin/access/", AdminAccessView.as_view(), name="admin-access"),
    path("api/inventory/stock/", StockSnapshotView.as_view(), name="inventory-stock"),
    path("api/inventory/ledger/", StockLedgerHistoryView.as_view(), name="inventory-ledger"),
    path("api/inventory/purchase-receipts/", PurchaseReceiptView.as_view(), name="inventory-purchase-receipts"),
    path("api/inventory/qc/", QCView.as_view(), name="inventory-qc"),
    path("api/inventory/qc/evidence/", QCEvidenceView.as_view(), name="inventory-qc-evidence"),
    path("api/inventory/qc/evidence/<int:evidence_id>/", QCEvidenceDownloadView.as_view(), name="inventory-qc-evidence-download"),
    path("api/inventory/purchase-orders/", PurchaseOrderView.as_view(), name="inventory-purchase-orders"),
    path("api/inventory/purchase-orders/<str:code>/", PurchaseOrderDetailView.as_view(), name="inventory-purchase-order-detail"),
    path("api/inventory/purchase-orders/<str:code>/pdf/", PurchaseOrderPdfView.as_view(), name="inventory-purchase-order-pdf"),
    path("api/inventory/purchase-orders/<str:code>/approve/", PurchaseOrderApproveView.as_view(), name="inventory-purchase-order-approve"),
    path("api/inventory/purchase-orders/<str:code>/closure/", PurchaseOrderClosureView.as_view(), name="inventory-purchase-order-closure"),
    path("api/inventory/purchase-orders/<str:code>/send/", PurchaseOrderSendView.as_view(), name="inventory-purchase-order-send"),
    path("api/inventory/purchase-orders/<str:code>/supplier-responses/", PurchaseOrderSupplierResponseView.as_view(), name="inventory-purchase-order-supplier-response"),
    path("api/inventory/suppliers/", SupplierListView.as_view(), name="inventory-suppliers"),
    path("api/inventory/suppliers/<str:code>/", SupplierDetailView.as_view(), name="inventory-supplier-detail"),
    path("api/inventory/supplier-price-versions/", SupplierPriceVersionListView.as_view(), name="inventory-supplier-price-versions"),
    path("api/inventory/supplier-price-versions/<int:price_id>/", SupplierPriceVersionDetailView.as_view(), name="inventory-supplier-price-version-detail"),
    path("api/inventory/supplier-price-versions/<int:price_id>/submit/", SupplierPriceVersionSubmitView.as_view(), name="inventory-supplier-price-version-submit"),
    path("api/inventory/supplier-price-versions/<int:price_id>/approve/", SupplierPriceVersionApproveView.as_view(), name="inventory-supplier-price-version-approve"),
    path("api/inventory/supplier-price-versions/<int:price_id>/withdraw/", SupplierPriceVersionWithdrawView.as_view(), name="inventory-supplier-price-version-withdraw"),
    path("api/inventory/supplier-price-versions/<int:price_id>/reject/", SupplierPriceVersionRejectView.as_view(), name="inventory-supplier-price-version-reject"),
    path("api/inventory/supplier-price-versions/<int:price_id>/draft-from-rejected/", SupplierPriceVersionDraftFromRejectedView.as_view(), name="inventory-supplier-price-version-draft-from-rejected"),
]

from inventory.registration_policy import enabled as registration_enabled

if registration_enabled():
    from inventory.registration_views import RegisterCatalogItem
    urlpatterns.append(path("api/inventory/registration/<str:kind>/", RegisterCatalogItem.as_view()))

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def serve_spa(_request, resource_path=""):
    if resource_path.startswith("api/"):
        raise Http404("Not Found")
    if _STATIC_DIR.exists():
        candidate = (_STATIC_DIR / resource_path).resolve()
        try:
            candidate.relative_to(_STATIC_DIR.resolve())
            if resource_path and candidate.is_file():
                return FileResponse(open(candidate, "rb"))
        except ValueError:
            pass
        index_html = _STATIC_DIR / "index.html"
        if index_html.is_file():
            return FileResponse(open(index_html, "rb"), content_type="text/html; charset=utf-8")
    raise Http404("Frontend build not found")


urlpatterns += [
    re_path(r"^(?P<resource_path>.*)$", serve_spa),
]
