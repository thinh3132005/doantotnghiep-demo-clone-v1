"""Read-only projections for a specific active store and its assigned staff."""
from decimal import Decimal
from re import escape

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator, EmptyPage
from django.db import connections
from django.db.models import Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from sales.models import Product
from .counter_integration_views import _reply
from .counter_sales import CommandConflict
from .models import StockTransfer, Store
from .permissions import can_view_stock
from .product_catalog import product_payload
from .reservations import _code
from .transfer_permissions import allowed
from .transfers import pending


def _number(raw):
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 19 or not 0 < int(raw) < 2**63:
        raise ValidationError('Cần số nguyên dương hợp lệ.')
    return int(raw)


class _StoreRead(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'head', 'options']

    def get(self, request):
        return _reply(lambda: self.read(request))

    def read(self, request):
        params = request.query_params
        keys = {'store_code', 'stock_location_code', 'page'} | self.filters
        if any(k not in keys or len(params.getlist(k)) != 1 or '\x00' in params[k] for k in params):
            raise ValidationError('Tham số truy vấn không hợp lệ.')
        store = Store.objects.select_related('stock_location').filter(
            code__iexact=_code(params.get('store_code'), 'store_code'),
            stock_location__code__iexact=_code(params.get('stock_location_code'), 'stock_location_code'),
            stock_location__is_active=True, stock_location__is_central=False,
        ).first()
        if not store or not self.permitted(request.user, store.stock_location):
            raise PermissionError('Không có quyền đọc tại cặp cửa hàng và điểm tồn này.')
        point = store.stock_location
        rows = self.query(point, params)
        try:
            page = Paginator(rows, 20).page(_number(params.get('page', '1')))
        except EmptyPage:
            raise ValidationError('Trang nằm ngoài phạm vi.')
        results = self.results(page)
        if 'id' in params and not results:
            return None
        return {'store_code': store.code, 'stock_location_code': point.code,
                'page': page.number, 'pages': page.paginator.num_pages, 'results': results}

    def results(self, page):
        return [self.project(row) for row in page]


class CounterProducts(_StoreRead):
    filters = {'q', 'sku'}
    permitted = staticmethod(can_view_stock)
    project = staticmethod(product_payload)

    def query(self, point, params):
        rows = Product.objects.select_related('base_unit').order_by('sku', 'pk')
        # SQLite LIKE only folds ASCII. Django's SQLite REGEXP uses Python Unicode.
        sqlite = connections[rows.db].vendor == 'sqlite'
        if 'sku' in params:
            sku = _code(params['sku'], 'sku')
            rows = rows.filter(sku__iregex=r'\A' + escape(sku) + r'\Z') if sqlite else rows.filter(sku__iexact=sku)
        if 'q' in params:
            q = _code(params['q'], 'q', 255)
            lookup, value = ('iregex', escape(q)) if sqlite else ('icontains', q)
            filters = Q()
            for field in ('sku', 'name', 'base_unit__code', 'base_unit__name'):
                filters |= Q(**{f'{field}__{lookup}': value})
            rows = rows.filter(filters)
        return rows


def _allocation(a):
    damaged = sum((r.damaged for r in a.transferreceiptline_set.all()), Decimal(0))
    good = sum((r.good for r in a.transferreceiptline_set.all()), Decimal(0))
    if good + damaged != a.received:
        raise CommandConflict('Phiếu vừa thay đổi. Hãy tải lại.')
    return {'allocation_id': a.pk, 'lot_id': a.lot_id, 'lot_code': a.lot.supplier_lot_code,
            'expires_on': a.lot.expires_on, 'dispatched': str(a.quantity),
            'received': str(a.received), 'good': f'{good:.6f}', 'quarantined': f'{damaged:.6f}',
            'closed_shortage': str(a.closed_shortage), 'remaining': str(pending(a))}


def _line(line):
    lots = [_allocation(a) for a in line.allocations.all()]
    totals = {key: format(sum(Decimal(a[key]) for a in lots), '.6f')
              for key in ('dispatched', 'received', 'good', 'quarantined', 'closed_shortage', 'remaining')}
    product = product_payload(line.product)
    return {'sku': line.product.sku, 'name': line.product.name, 'unit': line.product.base_unit.code,
            'base_unit': product['base_unit'],
            'quantity_step': product['quantity_step'],
            'expected': str(line.quantity), **totals, 'allocations': lots}


class CounterInbound(_StoreRead):
    filters = {'id'}

    def permitted(self, user, point):
        return allowed(user, 'view', point)

    def query(self, point, params):
        rows = StockTransfer.objects.filter(destination=point, dispatched_at__isnull=False).select_related(
            'source', 'destination',
        ).prefetch_related('lines__product__base_unit', 'lines__allocations__lot',
                           'lines__allocations__transferreceiptline_set', 'issues', 'receipts__lines').order_by('-pk')
        if 'id' in params:
            return rows.filter(pk=_number(params['id']))
        return rows.filter(status__in=['IN_TRANSIT', 'PARTIAL'])

    def results(self, page):
        results = super().results(page)
        expected = {row['id']: row['status'] for row in results}
        if dict(StockTransfer.objects.filter(pk__in=expected).values_list('pk', 'status')) != expected:
            raise CommandConflict('Trạng thái vừa thay đổi. Hãy tải lại.')
        return results

    def project(self, item):
        lines = [_line(line) for line in item.lines.all()]
        # A receipt may commit between the allocation and receipt prefetches.
        by_lot = {lot['allocation_id']: Decimal(lot['received'])
                  for line in lines for lot in line['allocations']}
        for receipt in item.receipts.all():
            for row in receipt.lines.all():
                if row.allocation_id not in by_lot:
                    raise CommandConflict('Dòng nhận không khớp phân bổ của phiếu.')
                by_lot[row.allocation_id] -= row.good + row.damaged
        if any(by_lot.values()):
            raise CommandConflict('Phiếu vừa thay đổi. Hãy tải lại.')
        return {'id': item.pk, 'code': item.code, 'source': item.source.code,
                'destination': item.destination.code, 'status': item.status,
                'dispatched_at': item.dispatched_at, 'lines': lines,
                'receipts': [{'id': r.pk, 'code': r.code, 'received_at': r.received_at,
                              'lines': [{'allocation_id': x.allocation_id, 'good': str(x.good),
                                         'quarantined': str(x.damaged)} for x in r.lines.all()]}
                             for r in item.receipts.all()],
                'discrepancies': [{'id': issue.pk, 'kind': issue.kind, 'allocation_id': issue.allocation_id,
                                   'quantity': str(issue.quantity), 'unit': issue.quantity_unit,
                                   'resolved': issue.resolved_at is not None}
                                  for issue in item.issues.all()]}
