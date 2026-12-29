from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from access_audit.models import AuditEntry
from .models import StockLocation, StockPosition, Stocktake
from .stocktake_permissions import ACTIONS, allowed
from .stocktaking import execute, unchanged


def payload(item):
    positions={p.lot_id:p for p in StockPosition.objects.filter(location=item.location,lot_id__in=item.lines.values_list('lot_id',flat=True))}
    return {'id':item.pk,'code':item.code,'location':item.location.code,'status':item.status,'reason':item.reason,'created_by':item.created_by.get_username(),
        'counted_users':list(AuditEntry.objects.filter(action='inventory.stocktake.counted',target_kind='StocktakeLine',target_id__in=[str(pk) for pk in item.lines.values_list('pk',flat=True)]).values_list('actor__username',flat=True).distinct()),
        'decided_by':item.decided_by.get_username() if item.decided_by_id else None,'decision_reason':item.decision_reason,
        'lines':[{'id':l.pk,'lot_id':l.lot_id,'lot_code':l.lot.supplier_lot_code,'sku':l.lot.product.sku,'name':l.lot.product.name,'unit':l.lot.product.base_unit.code,
            'physical':str(l.snapshot_physical),'reserved':str(l.snapshot_reserved),'quarantined':str(l.snapshot_quarantined),'snapshot_at':l.snapshot_at.isoformat(),
            'counted':str(l.counted) if l.counted is not None else None,'counted_by':l.counted_by.get_username() if l.counted_by_id else None,'reason':l.count_reason,
            'surplus_verified':l.surplus_verified,'delta':str(l.counted-l.snapshot_physical) if l.counted is not None else None,
            'stale':l.lot_id not in positions or not unchanged(l,positions[l.lot_id])} for l in item.lines.select_related('lot__product__base_unit','counted_by').order_by('pk')],
        'observations':[{'id':o.pk,'observed_sku':o.observed_sku,'observed_lot':o.observed_lot,'quantity':str(o.quantity),'unit':o.unit,'holding_location':o.holding_location,'reason':o.reason,'recorded_by':o.recorded_by.get_username(),'outside_stock':True} for o in item.observations.select_related('recorded_by').order_by('pk')]}


class StocktakeView(APIView):
    authentication_classes=[SessionAuthentication]
    permission_classes=[IsAuthenticated]

    def get(self,request):
        locations=[{'code':loc.code,'name':loc.name,'actions':[a for a in ACTIONS if allowed(request.user,a,loc) and (loc.is_active or a == 'view')]} for loc in StockLocation.objects.order_by('pk')]
        locations=[p for p in locations if p['actions']]
        codes=[p['code'] for p in locations if 'view' in p['actions']]
        if not locations:return Response({'detail':'Chưa có quyền kiểm kê tại điểm nào.'},status=403)
        loc=request.query_params.get('location','')
        if loc and loc not in codes:return Response({'detail':'Điểm tồn ngoài phạm vi xem.'},status=403)
        items=Stocktake.objects.filter(location__code__in=codes).select_related('location','created_by','decided_by').order_by('-pk')
        if request.query_params.get('positions')=='1':
            if not loc:return Response({'detail':'Chọn điểm tồn cần kiểm kê.'},status=400)
            response=Response({'positions':[{'lot_id':p.lot_id,'lot_code':p.lot.supplier_lot_code,'sku':p.lot.product.sku,'product_name':p.lot.product.name,'unit':p.lot.product.base_unit.code,'physical':str(p.physical),'reserved':str(p.reserved),'quarantined':str(p.quarantined)} for p in StockPosition.objects.filter(location__code=loc).select_related('lot__product__base_unit').order_by('lot_id')]})
        elif request.query_params.get('id'):
            identity=request.query_params['id'];item=items.filter(pk=identity).first() if identity.isdigit() else None
            if item is None:return Response({'detail':'Phiếu không thuộc phạm vi xem.'},status=403)
            response=Response({'stocktake':payload(item)})
        else:
            status=request.query_params.get('status','');query=request.query_params.get('q','').strip();page=request.query_params.get('page','1')
            if status and status not in Stocktake.Status.values:return Response({'detail':'Trạng thái không hợp lệ.'},status=400)
            if loc:items=items.filter(location__code=loc)
            if status:items=items.filter(status=status)
            if query:items=items.filter(Q(code__icontains=query)|Q(lines__lot__product__sku__icontains=query)).distinct()
            paginator=Paginator(items,20)
            if not page.isdigit() or int(page)<1 or int(page)>paginator.num_pages:return Response({'detail':'Trang không hợp lệ.'},status=400)
            current=paginator.page(int(page))
            response=Response({'locations':locations,'statuses':dict(Stocktake.Status.choices),'count':paginator.count,'page':current.number,'pages':paginator.num_pages,'results':[{'id':i.pk,'code':i.code,'location':i.location.code,'status':i.status,'created_by':i.created_by.get_username()} for i in current]})
        response['Cache-Control']='no-store';return response

    def post(self,request):
        if not isinstance(request.data,dict) or not isinstance(request.data.get('data'),dict):return Response({'detail':'Cần action, event_id và data.'},status=400)
        try:result=execute(actor=request.user,action=request.data.get('action'),event_id=request.data.get('event_id'),data=request.data['data'])
        except PermissionError as error:return Response({'detail':str(error)},status=403)
        except (ValidationError,ValueError,TypeError,OverflowError) as error:return Response({'detail':error.messages[0] if isinstance(error,ValidationError) else str(error)},status=400)
        response=Response(result,status=201);response['Cache-Control']='no-store';return response
