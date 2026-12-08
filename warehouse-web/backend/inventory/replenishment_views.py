from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffLocationGrant
from sales.models import Product

from .models import ReplenishmentProposal, StockLocation, Store
from .permissions import can_view_stock
from .replenishment_preview import preview_central_allocation, preview_central_source, preview_store_replenishment
from .replenishment_proposals import CREATE, REVIEW, StaleProposal, can_act, execute, visible_stores
from .transfer_permissions import allowed as transfer_allowed


class ReplenishmentPreviewView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        store_code = request.query_params.get('store', '').strip()
        sku = request.query_params.get('sku', '').strip()
        if not store_code or not sku or len(store_code) > 128 or len(sku) > 128:
            return Response({'detail': 'Cần mã cửa hàng và SKU hợp lệ.'}, status=400)
        store = Store.objects.filter(code__iexact=store_code, stock_location__is_central=False).select_related('stock_location').first()
        if store is None or not can_view_stock(request.user, store.stock_location):
            return Response({'detail': 'Cửa hàng không thuộc phạm vi xem.'}, status=404)
        product = Product.objects.filter(sku__iexact=sku).select_related('base_unit').first()
        if product is None:
            return Response({'detail': 'Không tìm thấy SKU.'}, status=404)
        result = preview_store_replenishment(store=store, product=product)
        result['central_source'] = None
        if result['status'] == 'READY':
            shortfall = Decimal(result['calculation']['shortfall'])
            if shortfall > 0:
                source = StockLocation.objects.filter(is_central=True).first()
                if source is None or not can_view_stock(request.user, source):
                    result['central_source'] = {'status': 'SOURCE_UNAVAILABLE'}
                else:
                    result['central_source'] = preview_central_source(
                        source=source, product=product, as_of=date.fromisoformat(result['as_of']), shortfall=shortfall,
                    )
        return Response(result, headers={'Cache-Control': 'no-store'})


class ReplenishmentAllocationPreviewView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        sku = request.query_params.get('sku', '').strip()
        if not sku or len(sku) > 128:
            return Response({'detail': 'Cần mã SKU hợp lệ.'}, status=400)
        source = StockLocation.objects.filter(is_central=True).first()
        if source is None or not can_view_stock(request.user, source):
            return Response({'detail': 'Cần quyền xem tồn tại kho trung tâm để xem phân bổ.'}, status=403)
        product = Product.objects.filter(sku__iexact=sku).select_related('base_unit').first()
        if product is None:
            return Response({'detail': 'Không tìm thấy SKU.'}, status=404)
        destinations = visible_stores(request.user)
        result = preview_central_allocation(source=source, product=product, stores=destinations)
        result['can_create'] = bool(destinations) and can_act(
            request.user, CREATE, source, [store.stock_location for store in destinations],
        )
        return Response(result, headers={'Cache-Control': 'no-store'})


def _proposal_payload(item, user):
    pending = item.status == ReplenishmentProposal.Status.PENDING
    points = list(item.destinations.all())
    return {
        'id': item.pk, 'status': item.status, 'previous_id': item.previous_id,
        'created_at': item.created_at.isoformat(), 'created_by': item.created_by.get_username(),
        'reviewed_by': item.reviewed_by.get_username() if item.reviewed_by else None,
        'reviewed_at': item.reviewed_at.isoformat() if item.reviewed_at else None,
        'snapshot': item.snapshot, 'reason': item.reason, 'accepted': item.accepted,
        'remaining': {row['store']: format(Decimal(row['shortfall']) - Decimal(item.accepted[row['store']]), 'f')
                      for row in item.snapshot['allocations'] if row['store'] in item.accepted},
        'drafts': {draft.destination.code: {'id': draft.transfer_id, 'code': draft.transfer.code}
                   for draft in item.drafts.all()},
        'can_review': pending and item.created_by_id != user.pk and can_act(user, REVIEW, item.source, points),
        'can_refresh': pending and can_act(user, CREATE, item.source, points),
        'can_draft': item.status == ReplenishmentProposal.Status.ACCEPTED
                     and transfer_allowed(user, 'create', item.source),
    }


class ReplenishmentProposalView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        source = StockLocation.objects.filter(is_central=True).first()
        if source is None or not can_view_stock(request.user, source):
            return Response({'detail': 'Cần quyền xem tồn tại kho trung tâm.'}, status=403)
        granted = StaffLocationGrant.objects.filter(user=request.user).values('location_id')
        outside = StockLocation.objects.exclude(pk__in=granted)
        items = ReplenishmentProposal.objects.filter(source=source).exclude(destinations__in=outside)
        items = items.select_related('source', 'created_by', 'reviewed_by').prefetch_related(
            'destinations', 'drafts__destination', 'drafts__transfer',
        ).order_by('-pk')
        item_id = request.query_params.get('id')
        if item_id is not None:
            if not item_id.isascii() or not item_id.isdigit() or len(item_id) > 18:
                return Response({'detail': 'Mã hồ sơ không hợp lệ.'}, status=400)
            item = items.filter(pk=int(item_id)).first()
            if item is None:
                return Response({'detail': 'Hồ sơ không thuộc phạm vi.'}, status=404)
            payload = _proposal_payload(item, request.user)
        else:
            sku = request.query_params.get('sku', '').strip()
            if sku:
                items = items.filter(product__sku__iexact=sku)
            page = Paginator(items, 15).get_page(request.query_params.get('page'))
            payload = {'page': page.number, 'pages': page.paginator.num_pages,
                       'results': [{'id': row.pk, 'sku': row.snapshot['sku'], 'status': row.status,
                                    'as_of': row.snapshot['as_of']} for row in page]}
        return Response(payload, headers={'Cache-Control': 'no-store'})

    def post(self, request):
        if not isinstance(request.data, dict) or not isinstance(request.data.get('data'), dict):
            return Response({'detail': 'Dữ liệu không hợp lệ.'}, status=400)
        try:
            payload = execute(actor=request.user, action=request.data.get('action'),
                              event_id=request.data.get('event_id'), data=request.data['data'])
        except StaleProposal as error:
            return Response({'detail': 'Căn cứ đã thay đổi.', 'changes': error.changes},
                            status=409, headers={'Cache-Control': 'no-store'})
        except PermissionError as error:
            return Response({'detail': str(error)}, status=403)
        except ValidationError as error:
            return Response({'detail': ' '.join(error.messages)}, status=400)
        return Response(payload, headers={'Cache-Control': 'no-store'})
