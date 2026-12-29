"""Session-authenticated, location-scoped transfer API."""
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import StockLocation, StockTransfer, TransferSourcePlan
from .warehouse_access import points_for, route_points
from .transfer_permissions import allowed, ACTIONS
from .transfers import execute, late_receipt_match, pending


def location_actions(user, location):
    return [key for key in ACTIONS if allowed(user, key, location) and (location.is_active or key == 'view')]


def access(user):
    return any(location_actions(user, p) for p in StockLocation.objects.all())


def payload(item, user):
    return {'id': item.pk, 'code': item.code, 'source': item.source.code, 'destination': item.destination.code,
        'status': item.status, 'reason': item.reason, 'created_by': item.created_by.get_username(),
        'approved_by': item.approved_by.get_username() if item.approved_by_id else None,
        'dispatched_at': item.dispatched_at.isoformat() if item.dispatched_at else None,
        'protection_snapshot': item.protection_snapshot if allowed(user, 'configure', item.source) or allowed(user, 'approve', item.source) else None,
        'lines': [{'id': line.pk, 'sku': line.product.sku, 'name': line.product.name, 'unit': line.product.base_unit.code, 'quantity': str(line.quantity),
            'allocations': [{'id': a.pk, 'lot_id': a.lot_id, 'lot_code': a.lot.supplier_lot_code, 'expires_on': a.lot.expires_on.isoformat() if a.lot.expires_on else None,
                'quantity': str(a.quantity), 'received': str(a.received), 'closed_shortage': str(a.closed_shortage), 'remaining': str(pending(a))}
                for a in line.allocations.select_related('lot').order_by('pk')]} for line in item.lines.select_related('product__base_unit').order_by('pk')],
        'receipts': [{'id': r.pk, 'code': r.code, 'received_by': r.received_by.get_username(), 'received_at': r.received_at.isoformat(),
            'lines': [{'allocation_id': l.allocation_id, 'good': str(l.good), 'damaged': str(l.damaged)} for l in r.lines.all()]}
            for r in item.receipts.select_related('received_by').order_by('pk')],
        'issues': [{'id': i.pk, 'allocation_id': i.allocation_id, 'kind': i.kind, 'quantity': str(i.quantity), 'observed_sku': i.observed_sku,
            'quantity_unit': i.quantity_unit, 'holding_location': i.holding_location, 'description': i.description,
            'recorded_by': i.recorded_by.get_username(), 'resolved_by': i.resolved_by.get_username() if i.resolved_by_id else None, 'resolution': i.resolution,
            'late_receipts': late_receipt_match(i, i.allocation) if i.kind == 'SHORTAGE' and not i.resolved_at else []}
            for i in item.issues.select_related('recorded_by','resolved_by').order_by('pk')]}


class TransferView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        locations = [{'id': p.pk, 'code': p.code, 'name': p.name, 'is_central': p.is_central, 'is_active': p.is_active, 'is_store': hasattr(p, 'store'), 'actions': location_actions(request.user, p)}
            for p in StockLocation.objects.select_related('store').order_by('pk')]
        creator = any(p['is_central'] and 'create' in p['actions'] for p in locations)
        assigned = set(points_for(request.user).values_list('code', flat=True))
        if creator:
            assigned.update(route_points(request.user, StockLocation.objects.filter(is_central=True).first())
                            .values_list("code", flat=True))
        locations = [p for p in locations if p['actions'] or creator and p['code'] in assigned and p['is_store'] and p['is_active']]
        if not locations:
            return Response({'detail': 'Chưa có quyền điều chuyển tại điểm nào.'}, status=403)
        codes = [p['code'] for p in locations if 'view' in p['actions']]
        queryset = StockTransfer.objects.filter(Q(source__code__in=codes) | Q(destination__code__in=codes)).select_related('source','destination','created_by','approved_by').order_by('-pk')
        detail_id = request.query_params.get('id')
        if detail_id:
            item = queryset.filter(pk=detail_id).first() if detail_id.isdigit() else None
            if item is None:
                return Response({'detail': 'Phiếu không thuộc phạm vi xem.'}, status=403)
            response = Response({'transfer': payload(item, request.user)})
        else:
            query = request.query_params.get('q', '').strip()
            state = request.query_params.get('status', '')
            location = request.query_params.get('location', '')
            if location and location not in codes:
                return Response({'detail': 'Điểm tồn ngoài phạm vi.'}, status=403)
            if state and state not in StockTransfer.Status.values:
                return Response({'detail': 'Trạng thái không hợp lệ.'}, status=400)
            if query:
                queryset = queryset.filter(Q(code__icontains=query) | Q(lines__product__sku__icontains=query)).distinct()
            if state:
                queryset = queryset.filter(status=state)
            if location:
                queryset = queryset.filter(Q(source__code=location) | Q(destination__code=location))
            page_value = request.query_params.get('page','1')
            if not page_value.isdigit() or int(page_value) < 1:
                return Response({'detail': 'Trang không hợp lệ.'}, status=400)
            paginator = Paginator(queryset, 20)
            if int(page_value) > max(1, paginator.num_pages):
                return Response({'detail': 'Trang không tồn tại.'}, status=400)
            page = paginator.page(int(page_value))
            central_codes = [p['code'] for p in locations if p['is_central'] and any(a in p['actions'] for a in ['configure','approve','dispatch'])]
            plans = TransferSourcePlan.objects.filter(source__code__in=central_codes).select_related('product','source').order_by('-pk')[:50]
            response = Response({'locations': locations, 'statuses': dict(StockTransfer.Status.choices), 'count': paginator.count, 'page': page.number, 'pages': paginator.num_pages,
                'results': [{'id': t.pk, 'code': t.code, 'source': t.source.code, 'destination': t.destination.code, 'status': t.status, 'created_by': t.created_by.get_username()} for t in page],
                'plans': [{'id': p.pk, 'sku': p.product.sku, 'source': p.source.code, 'planned_demand': str(p.planned_demand), 'safety_stock': str(p.safety_stock), 'effective_from': p.effective_from.isoformat(), 'effective_until': p.effective_until.isoformat() if p.effective_until else None, 'reason': p.reason} for p in plans]})
        response['Cache-Control'] = 'no-store'
        return response

    def post(self, request):
        if not isinstance(request.data, dict) or not isinstance(request.data.get('data'), dict):
            return Response({'detail': 'Cần action, event_id và data.'}, status=400)
        if request.data.get('action') == 'receive':
            data = request.data['data']
            forbidden = {'actor', 'actor_id', 'user_id', 'received_by', 'received_by_id'}
            lines = data.get('lines')
            if (forbidden.intersection(request.data) or forbidden.intersection(data)
                    or isinstance(lines, list) and any(
                        isinstance(row, dict) and forbidden.intersection(row) for row in lines)):
                return Response({'detail': 'Người nhận được xác định từ phiên đăng nhập.'}, status=400)
        try:
            result = execute(actor=request.user, action=request.data.get('action'), event_id=request.data.get('event_id'), data=request.data['data'])
        except PermissionError as error:
            return Response({'detail': str(error)}, status=403)
        except (ValidationError, ValueError, TypeError, OverflowError) as error:
            return Response({'detail': error.messages[0] if isinstance(error, ValidationError) else str(error)}, status=400)
        response = Response(result, status=201)
        response['Cache-Control'] = 'no-store'
        return response
