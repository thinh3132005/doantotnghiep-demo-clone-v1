from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffProfile
from sales.models import Product

from .warehouse_access import points_for
from .models import PurchaseOrder, ReplenishmentProposal, StockLocation, Store
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION, SEND_PO_ACTION, can_view_stock, has_chain_purchase_action
from .business_time import business_date
from .purchase_replenishment import (
    planning_quantity_issue, preview_purchase, purchase_allocation_lines, purchase_allocation_quantities,
    purchase_basis_expired,
)
from .replenishment_preview import preview_central_allocation, preview_central_source, preview_store_replenishment
from .replenishment_proposals import (
    CREATE, REVIEW, Kind, StaleProposal, can_act, can_read, execute, purchase_conflict_messages, visible_stores,
)
from .transfer_permissions import allowed as transfer_allowed


class ReplenishmentPreviewView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        store_code = request.query_params.get('store', '').strip()
        sku = request.query_params.get('sku', '').strip()
        if not store_code or not sku or len(store_code) > 128 or len(sku) > 128:
            return Response({'detail': 'Cần mã cửa hàng và SKU hợp lệ.'}, status=400)
        store = Store.objects.filter(code__iexact=store_code, stock_location__is_central=False, stock_location__is_active=True).select_related('stock_location').first()
        if store is None or not can_view_stock(request.user, store.stock_location):
            return Response({'detail': 'Cửa hàng không thuộc phạm vi xem.'}, status=404)
        product = Product.objects.filter(sku__iexact=sku).select_related('base_unit').first()
        if product is None:
            return Response({'detail': 'Không tìm thấy SKU.'}, status=404)
        result = preview_store_replenishment(store=store, product=product, simulation=request.query_params.get('simulation') == '1')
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
                        usable_through=date.fromisoformat(result['forecast']['window_end']),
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


def _purchase_allocation(item, user):
    if item.kind != Kind.PURCHASE or item.status != ReplenishmentProposal.Status.ACCEPTED:
        return None
    lines = list(purchase_allocation_lines().filter(purchase_proposal=item))
    amounts = purchase_allocation_quantities(item, lines)
    remaining = amounts['remaining']
    can_view_po = any(has_chain_purchase_action(user, profile, action) for profile, action in (
        (StaffProfile.PURCHASING, CREATE_PO_ACTION), (StaffProfile.MANAGEMENT, APPROVE_PO_ACTION),
        (StaffProfile.PURCHASING, SEND_PO_ACTION),
    ))
    return {
        **{key: format(value, 'f') for key, value in amounts.items()},
        'needs_verification': remaining > 0 and purchase_basis_expired(item.snapshot, business_date()),
        'planning_note': planning_quantity_issue(item.snapshot.get('policy', {}), remaining) if remaining > 0 else None,
        'lines': [{'code': line.order.code, 'status': line.order.status, 'quantity': format(line.quantity, 'f'),
                   'received': format(line.received, 'f')}
                  for line in lines] if can_view_po else [],
    }


def _proposal_payload(item, user):
    pending = item.status == ReplenishmentProposal.Status.PENDING
    points = list(item.destinations.all())
    return {
        'id': item.pk, 'status': item.status, 'previous_id': item.previous_id, 'kind': item.kind,
        'created_at': item.created_at.isoformat(), 'created_by': item.created_by.get_username(),
        'reviewed_by': item.reviewed_by.get_username() if item.reviewed_by else None,
        'reviewed_at': item.reviewed_at.isoformat() if item.reviewed_at else None,
        'snapshot': item.snapshot, 'reason': item.reason, 'accepted': item.accepted,
        'purchase_allocation': _purchase_allocation(item, user),
        'purchase_conflicts': purchase_conflict_messages(user, item.source, item.product, item.snapshot, item.pk)
                              if pending and item.kind == Kind.PURCHASE else [],
        'remaining': {row['store']: format(Decimal(row['shortfall']) - Decimal(item.accepted[row['store']]), 'f')
                      for row in item.snapshot['allocations'] if row['store'] in item.accepted}
                     if item.kind == Kind.TRANSFER else {},
        'drafts': {draft.destination.code: {'id': draft.transfer_id, 'code': draft.transfer.code}
                   for draft in item.drafts.all()},
        'can_review': pending and item.created_by_id != user.pk and can_act(user, REVIEW, item.source, points),
        'can_refresh': pending and can_act(user, CREATE, item.source, points),
        'can_draft': item.kind == Kind.TRANSFER and item.status == ReplenishmentProposal.Status.ACCEPTED
                     and transfer_allowed(user, 'create', item.source),
    }


from .replenishment_proposals import staff_stores, staff_summary, staff_owns_scope
from .warehouse_access import is_local_staff


def _own_summary(actor, item):
    accepted = item.status == ReplenishmentProposal.Status.ACCEPTED
    data = {'id': item.pk, 'sku': item.snapshot['sku'], 'unit': item.product.base_unit.code,
            'kind': item.kind, 'status': item.status}
    if item.kind == Kind.PURCHASE:
        data['quantity'] = item.accepted['quantity'] if accepted else None
        data['can_link'] = accepted and has_chain_purchase_action(actor, StaffProfile.PURCHASING, CREATE_PO_ACTION)
    else:
        drafts = {d.destination_id: d.transfer.code for d in item.drafts.all()}
        codes = {p.pk: p.code for p in item.destinations.all()}
        data['routes'] = []
        for row in item.snapshot['basis']:
            pk = row['location_id']
            qty = item.accepted.get(row['store']) if accepted else None
            data['routes'].append({
                'destination': codes[pk], 'quantity': qty, 'draft': drafts.get(pk),
                'can_draft': bool(qty and Decimal(qty) > 0 and pk not in drafts
                                  and transfer_allowed(actor, 'create', item.source)),
            })
    return data


def _own_proposals(request, source, kind):
    try:
        stores = staff_stores(request.user, source, kind)
    except PermissionError as exc:
        return Response({'detail': str(exc)}, status=403)
    items = ReplenishmentProposal.objects.filter(
        source=source, kind=kind, created_by=request.user,
    ).select_related('product__base_unit', 'source').prefetch_related('destinations', 'drafts__transfer').order_by('-pk')
    key = request.query_params.get('id')
    if key is not None:
        if not key.isascii() or not key.isdigit() or len(key) > 18:
            return Response({'detail': 'Mã hồ sơ không hợp lệ.'}, status=400)
        item = items.filter(pk=int(key)).first()
        if not item or not staff_owns_scope(request.user, item, stores=stores):
            return Response({'detail': 'Hồ sơ không thuộc phạm vi.'}, status=404)
        payload = _own_summary(request.user, item)
    else:
        visible = [it for it in items if staff_owns_scope(request.user, it, stores=stores)]
        page = Paginator(visible, 15).get_page(request.query_params.get('page'))
        payload = {'page': page.number, 'pages': page.paginator.num_pages,
                   'results': [_own_summary(request.user, it) for it in page]}
    return Response(payload, headers={'Cache-Control': 'no-store'})


class ReplenishmentProposalView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        kind = request.query_params.get('kind', Kind.TRANSFER)
        if kind not in Kind.values:
            return Response({'detail': 'Loại đề xuất không hợp lệ.'}, status=400)
        source = StockLocation.objects.filter(is_central=True).first()
        if source is None or not can_view_stock(request.user, source):
            return Response({'detail': 'Cần quyền xem tồn tại kho trung tâm.'}, status=403)
        if request.query_params.get('prepare') == '1':
            if not is_local_staff(request.user):
                return Response({'detail': 'Chỉ dành cho nhân viên.'}, status=403)
            try:
                stores = staff_stores(request.user, source, kind)
                routes = [s.stock_location.code for s in stores]
                sku = request.query_params.get('sku', '').strip()
                if not sku or not stores:
                    return Response({'routes': routes}, headers={'Cache-Control': 'no-store'})
                product = Product.objects.select_related('base_unit').filter(sku__iexact=sku).first()
                if not product or len(sku) > 128:
                    return Response({'detail': 'SKU không hợp lệ.'}, status=400)
                if kind == Kind.PURCHASE:
                    snapshot = preview_purchase(source=source, product=product, stores=stores)
                    if snapshot["status"] == "READY" and purchase_conflict_messages(request.user, source, product, snapshot):
                        raise ValidationError('Trùng phạm vi.')
                else:
                    snapshot = preview_central_allocation(source=source, product=product, stores=stores, include_basis=True)
                return Response({**staff_summary(snapshot, kind), 'routes': routes,
                                 'sku': product.sku, 'unit': product.base_unit.code},
                                headers={'Cache-Control': 'no-store'})
            except PermissionError as error:
                return Response({'detail': str(error)}, status=403)
            except ValidationError:
                return Response({'detail': 'Chưa đủ dự báo POS, chính sách, nguồn hoặc nhu cầu hợp lệ.'}, status=409)
        if is_local_staff(request.user):
            return _own_proposals(request, source, kind)
        if kind == Kind.PURCHASE and request.query_params.get('preview') == '1':
            sku = request.query_params.get('sku', '').strip()
            if not sku or len(sku) > 128:
                return Response({'detail': 'Cần SKU hợp lệ.'}, status=400)
            product = Product.objects.filter(sku__iexact=sku).select_related('base_unit').first()
            if product is None:
                return Response({'detail': 'Không tìm thấy SKU.'}, status=404)
            stores = visible_stores(request.user)
            result = preview_purchase(source=source, product=product, stores=stores)
            if result['status'] == 'READY':
                conflicts = purchase_conflict_messages(request.user, source, product, result)
                if conflicts:
                    result.update(status='BLOCKED', blockers=conflicts)
            result['can_create'] = result['status'] == 'READY' and can_act(
                request.user, CREATE, source, [store.stock_location for store in stores],
            )
            return Response(result, headers={'Cache-Control': 'no-store'})
        granted = points_for(request.user).values('pk')
        outside = StockLocation.objects.exclude(pk__in=granted)
        items = ReplenishmentProposal.objects.filter(source=source, kind=kind).exclude(destinations__in=outside)
        items = items.select_related('source', 'created_by', 'reviewed_by').prefetch_related(
            'destinations', 'drafts__destination', 'drafts__transfer',
        ).order_by('-pk')
        item_id = request.query_params.get('id')
        if item_id is not None:
            if not item_id.isascii() or not item_id.isdigit() or len(item_id) > 18:
                return Response({'detail': 'Mã hồ sơ không hợp lệ.'}, status=400)
            item = items.filter(pk=int(item_id)).first()
            if item is None or not can_read(request.user, item):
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
                              event_id=request.data.get('event_id'), data=request.data['data'],
                              kind=request.query_params.get('kind', Kind.TRANSFER))
        except StaleProposal as error:
            return Response({'detail': 'Căn cứ đã thay đổi.', 'changes': error.changes},
                            status=409, headers={'Cache-Control': 'no-store'})
        except PermissionError as error:
            return Response({'detail': str(error)}, status=403)
        except ValidationError as error:
            return Response({'detail': ' '.join(error.messages)}, status=400)
        if payload.get('blocked'):
            return Response({'detail': 'Chưa đủ căn cứ lập đề xuất mua.', 'blockers': payload['blockers']},
                            status=409, headers={'Cache-Control': 'no-store'})
        return Response(payload, headers={'Cache-Control': 'no-store'})
