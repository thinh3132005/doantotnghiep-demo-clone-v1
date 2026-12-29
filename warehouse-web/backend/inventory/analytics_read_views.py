"""Minimal projections of warehouse data for Analytics."""

from django.core.paginator import Paginator
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffLocationGrant
from sales.models import Product

from .expiry_alerts import ExpiryAlertView
from .models import StockTransfer
from .transfer_permissions import allowed
from .views import StockLedgerHistoryView, StockSnapshotView


from .permissions import can_view_shared_stock


class AnalyticsStockView(StockSnapshotView):
    stock_permission = staticmethod(can_view_shared_stock)
    def get(self, request):
        response = super().get(request)
        if response.status_code == 200:
            unit = Product.objects.filter(sku=response.data['sku']).values_list('base_unit__code', flat=True).first()
            if unit is None:
                return Response({'detail': 'Danh mục đã thay đổi. Đọc lại dữ liệu tồn.'}, status=409,
                                headers={'Cache-Control': 'no-store'})
            response.data['unit'] = unit
        response['Cache-Control'] = 'no-store'
        return response


class AnalyticsLedgerView(StockLedgerHistoryView):
    stock_permission = staticmethod(can_view_shared_stock)
    def get(self, request):
        response = super().get(request)
        if response.status_code == 200:
            rows = response.data['results']
            units = dict(Product.objects.filter(sku__in={row['sku'] for row in rows}).values_list('sku', 'base_unit__code'))
            for row in rows:
                row.pop('actor')
                row.pop('reason')
                row['unit'] = units.get(row['sku'])
        response['Cache-Control'] = 'no-store'
        return response


class AnalyticsExpiryView(ExpiryAlertView):
    stock_permission = staticmethod(can_view_shared_stock)
    def get(self, request):
        response = super().get(request)
        if response.status_code == 200:
            response.data.pop('can_configure')
            rows = response.data['results']
            units = dict(Product.objects.filter(sku__in={row['sku'] for row in rows}).values_list('sku', 'base_unit__code'))
            for row in rows:
                row['unit'] = units.get(row['sku'])
        response['Cache-Control'] = 'no-store'
        return response


class AnalyticsTransferView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        grants = StaffLocationGrant.objects.filter(user=request.user).select_related('location')
        scope = [grant.location_id for grant in grants if allowed(request.user, 'view', grant.location)]
        if not scope:
            return Response({'detail': 'Chưa có quyền đọc điều chuyển.'}, status=403)
        items = StockTransfer.objects.filter(source_id__in=scope, destination_id__in=scope).select_related(
            'source', 'destination',
        ).prefetch_related('lines__product__base_unit').order_by('-pk')
        sku = request.query_params.get('sku', '').strip()
        if sku:
            items = items.filter(lines__product__sku__iexact=sku)
        page = Paginator(items, 20).get_page(request.query_params.get('page', 1))
        results = [{
            'code': item.code, 'source': item.source.code, 'destination': item.destination.code,
            'status': item.status, 'created_at': item.created_at.isoformat(),
            'dispatched_at': item.dispatched_at.isoformat() if item.dispatched_at else None,
            'lines': [{'sku': line.product.sku, 'unit': line.product.base_unit.code, 'quantity': format(line.quantity, 'f')}
                      for line in item.lines.all() if not sku or line.product.sku.casefold() == sku.casefold()],
        } for item in page]
        return Response({'page': page.number, 'pages': page.paginator.num_pages, 'results': results},
                        headers={'Cache-Control': 'no-store'})
