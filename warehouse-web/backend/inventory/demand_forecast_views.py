from datetime import timedelta

from django.core.paginator import Paginator
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffLocationGrant

from .demand_forecasts import totals
from .models import DemandForecastSeries
from .permissions import can_view_stock


def _summary(series):
    from .counter_demand import verified_pos
    run = series.run
    kind = run.source_kind if run.source_kind == 'synthetic' or verified_pos(series) else 'unverified'
    return {'id': series.pk, 'run_id': run.pk, 'sku': series.product.sku, 'product_name': series.product.name,
            'unit': series.product.base_unit.code, 'store': series.store.code, 'location': series.location.code,
            'source': run.source, 'source_version': run.source_version, 'source_kind': kind,
            'model_version': run.model_version, 'created_at': run.created_at.isoformat(),
            'cutoff': run.cutoff.isoformat(), 'history_start': run.history_start.isoformat(),
            'quality': series.quality, 'totals': totals(series)}


class DemandForecastView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        grants = StaffLocationGrant.objects.filter(user=request.user).select_related('location')
        scope = [grant.location_id for grant in grants if can_view_stock(request.user, grant.location)]
        if not scope:
            return Response({'detail': 'Bạn chưa có quyền xem dữ liệu Kho tại điểm tồn.'}, status=403)
        items = DemandForecastSeries.objects.filter(location_id__in=scope).select_related(
            'run', 'store', 'location', 'product__base_unit',
        )
        identity = request.query_params.get('id')
        if identity is not None:
            if not identity.isascii() or not identity.isdecimal() or len(identity) > 18:
                return Response({'detail': 'Mã dự báo không hợp lệ.'}, status=400)
            item = items.filter(pk=int(identity)).first()
            if item is None:
                return Response({'detail': 'Không tìm thấy dự báo trong phạm vi xem.'}, status=404)
            payload = {**_summary(item), 'days': [
                {'date': (item.run.cutoff + timedelta(days=step)).isoformat(), 'quantity': quantity}
                for step, quantity in enumerate(item.quantities, start=1)
            ]}
        else:
            sku = request.query_params.get('sku', '').strip()
            store = request.query_params.get('store', '').strip()
            if sku:
                items = items.filter(product__sku__iexact=sku)
            if store:
                items = items.filter(store__code__iexact=store)
            page = Paginator(items.order_by('-run__cutoff', '-run_id', 'pk'), 20).get_page(request.query_params.get('page', 1))
            payload = {'results': [_summary(item) for item in page], 'count': page.paginator.count,
                       'page': page.number, 'pages': page.paginator.num_pages}
        return Response(payload, headers={'Cache-Control': 'no-store'})
