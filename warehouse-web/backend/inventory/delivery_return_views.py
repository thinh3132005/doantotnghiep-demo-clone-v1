from inspect import signature

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffLocationGrant

from .delivery_return_permissions import RECEIVE_ACTION, RECONCILE_ACTION, granted_actions
from .counter_returns import (RETURN_SOURCE, close_counter_shortage, counter_return_payload,
                              receive_counter_return, record_counter_discrepancy, verify_counter_discrepancy)
from .counter_sales import CommandConflict
from .models import DeliveryReturn, DeliveryReturnReceiptLine, InventoryCommandResult, StockReservationAllocation


COUNTER_ACTIONS = {
    'receive_counter': receive_counter_return,
    'record_discrepancy': record_counter_discrepancy,
    'verify_discrepancy': verify_counter_discrepancy,
    'close_shortage': close_counter_shortage,
}


def _header(item):
    return {'reference': item.reference, 'order_ref': item.reservation.order_ref,
            'location': item.reservation.location.code, 'created_at': item.created_at.isoformat()}


def _detail(item, actor, actions):
    lines = list(item.lines.select_related('shipped_line__product__base_unit').order_by('pk'))
    receipts = DeliveryReturnReceiptLine.objects.filter(return_line__delivery_return=item)
    received = dict(receipts.values('return_line_id').annotate(total=Sum('quantity')).values_list('return_line_id', 'total'))
    allocations = StockReservationAllocation.objects.filter(line_id__in=[line.shipped_line_id for line in lines])
    allocations = list(allocations.select_related('lot').order_by('pk'))
    returned = dict(DeliveryReturnReceiptLine.objects.filter(allocation_id__in=[a.pk for a in allocations])
                    .values('allocation_id').annotate(total=Sum('quantity')).values_list('allocation_id', 'total'))
    by_line = {}
    for allocation in allocations:
        by_line.setdefault(allocation.line_id, []).append({
            'id': allocation.pk, 'lot_id': allocation.lot_id, 'lot_code': allocation.lot.supplier_lot_code,
            'expires_on': allocation.lot.expires_on, 'remaining': str(allocation.quantity - returned.get(allocation.pk, 0)),
        })
    return {**_header(item), 'can_receive': RECEIVE_ACTION in actions, 'can_reconcile': RECONCILE_ACTION in actions,
            'lines': [{'order_line_ref': line.shipped_line.order_line_ref, 'sku': line.shipped_line.product.sku,
                       'name': line.shipped_line.product.name, 'unit': line.shipped_line.product.base_unit.code,
                       'expected': str(line.expected), 'received': str(received.get(line.pk, 0)),
                       'closed_shortage': str(line.closed_shortage),
                       'pending': str(line.expected - line.closed_shortage - received.get(line.pk, 0)),
                       'allocations': by_line.get(line.shipped_line_id, [])} for line in lines],
            'receipts': list(receipts.order_by('command_id').values_list('command__result', flat=True).distinct()),
            'discrepancies': [{**record.command.result,
                               'status': record.decision.result['status'] if record.decision_id else 'PENDING_REVIEW',
                               'can_reconcile': RECONCILE_ACTION in actions and not record.decision_id
                               and record.command.source != f'delivery-return:{actor.pk}'}
                              for record in item.discrepancies.select_related('command', 'decision').order_by('pk')]}


class DeliveryReturnView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        actions = granted_actions(request.user)
        scope = StaffLocationGrant.objects.filter(user=request.user).values('location_id')
        if not actions or not scope.exists():
            return Response({'detail': 'Chưa có quyền hàng trả tại điểm tồn.'}, status=403)
        if request.query_params.get('workflow') != 'legacy':
            return self._counter_get(request, scope)
        items = DeliveryReturn.objects.filter(reservation__location_id__in=scope).select_related('reservation__location')
        reference = request.query_params.get('ref')
        if reference is not None:
            item = items.filter(reference=reference).first()
            if item is None:
                return Response({'detail': 'Hồ sơ không thuộc phạm vi xem.'}, status=404)
            data = _detail(item, request.user, set())
        else:
            query = request.query_params.get('q', '').strip()
            if query:
                items = items.filter(Q(reference__icontains=query) | Q(reservation__order_ref__icontains=query))
            page = Paginator(items.order_by('-pk'), 20).get_page(request.query_params.get('page', 1))
            data = {'results': [_header(item) for item in page], 'page': page.number, 'pages': page.paginator.num_pages,
                    'count': page.paginator.count}
        return Response(data, headers={'Cache-Control': 'no-store'})

    def _counter_get(self, request, scope):
        # JSON stores the point ID as a number. Compare against the assigned numeric IDs.
        items = InventoryCommandResult.objects.filter(source=RETURN_SOURCE, operation='open',
                                                      result__location_id__in=list(scope.values_list('location_id', flat=True)))
        reference = request.query_params.get('ref')
        if reference is not None:
            item = items.filter(event_id=reference).first()
            if item is None:
                return Response({'detail': 'Hồ sơ không thuộc phạm vi xem.'}, status=404)
            try:
                data = counter_return_payload(item, request.user)
            except ValidationError as error:
                return Response({'detail': error.messages[0]}, status=409)
        else:
            query = request.query_params.get('q', '').strip()
            if query:
                items = items.filter(Q(event_id__icontains=query) | Q(result__sale_ref__icontains=query))
            page = Paginator(items.order_by('-pk'), 20).get_page(request.query_params.get('page', 1))
            data = {'results': [{'reference': item.event_id, 'order_ref': item.result['sale_ref'],
                                 'location': item.result['stock_location_code'], 'created_at': item.created_at.isoformat()}
                                for item in page],
                    'page': page.number, 'pages': page.paginator.num_pages, 'count': page.paginator.count}
        return Response(data, headers={'Cache-Control': 'no-store'})

    def post(self, request):
        body = request.data
        if not isinstance(body, dict) or not isinstance(body.get('data'), dict):
            return Response({'detail': 'Cần dữ liệu hợp lệ.'}, status=400)
        action = body.get('action')
        if request.query_params.get('workflow') == 'legacy' or not isinstance(action, str) or action not in COUNTER_ACTIONS:
            return Response({'detail': 'Luồng hàng giao thất bại chỉ dùng để tra cứu lịch sử.'}, status=410)
        data = body['data']
        handler = COUNTER_ACTIONS[action]
        try:
            arguments = signature(handler).bind(actor=request.user, event_id=body.get('event_id'), **data)
        except TypeError:
            return Response({'detail': 'Thiếu hoặc sai trường dữ liệu của thao tác.'}, status=400)
        try:
            result = handler(**arguments.arguments)
        except PermissionError as error:
            return Response({'detail': str(error)}, status=403)
        except CommandConflict as error:
            return Response({'detail': error.messages[0]}, status=409)
        except ValidationError as error:
            return Response({'detail': error.messages[0]}, status=400)
        return Response(result, status=201, headers={'Cache-Control': 'no-store'})
