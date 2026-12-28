import hashlib
import json
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from .business_time import business_date
from django.db.models import Max
from django.utils import timezone
from access_audit.models import AuditEntry
from .location_activity import require_active_locations
from .models import StockLocation, StockPosition, StockLedgerEntry, InventoryCommandResult, Stocktake, StocktakeLine, StocktakeObservation
from .ledger import apply_stock_change
from .transfers import amount, text
from .stocktake_permissions import require

ZERO = Decimal('0')


def audit(actor, action, item, before, after, reason, location):
    decision={'requester':item.created_by,'decision_maker':actor} if action=='decided' else {}
    AuditEntry.objects.create(actor=actor, action='inventory.stocktake.'+action, target_kind=type(item).__name__, target_id=str(item.pk), location=location, before_state=before, after_state=after, reason=reason, **decision)


def mark(position):
    return StockLedgerEntry.objects.filter(location_id=position.location_id, lot_id=position.lot_id).aggregate(value=Max('pk'))['value'] or 0


def snapshot(line, position):
    line.snapshot_physical, line.snapshot_reserved, line.snapshot_quarantined = position.physical, position.reserved, position.quarantined
    line.snapshot_ledger_id, line.snapshot_at = mark(position), timezone.now()


def unchanged(line, position):
    return (line.snapshot_physical, line.snapshot_reserved, line.snapshot_quarantined, line.snapshot_ledger_id) == (position.physical, position.reserved, position.quarantined, mark(position))


def state(line):
    return {'physical':str(line.snapshot_physical),'reserved':str(line.snapshot_reserved),'quarantined':str(line.snapshot_quarantined),'ledger_id':line.snapshot_ledger_id,'counted':str(line.counted) if line.counted is not None else None,'surplus_verified':line.surplus_verified}


def _next_stocktake_code():
    # Serialize across all points, including the first request of a new day.
    # Read the VN date after waiting. Rollback releases the lock and consumes no number.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [0x4B4B, 1])
    prefix = business_date().strftime('KK-%Y%m%d-')
    highest = 0
    codes = Stocktake.objects.filter(code__istartswith=prefix).values_list('code', flat=True)
    for code in codes.iterator():
        suffix = code[len(prefix):]
        if suffix.isascii() and suffix.isdecimal():
            highest = max(highest, int(suffix))
    code = f'{prefix}{highest + 1:03d}'
    if len(code) > Stocktake._meta.get_field('code').max_length:
        raise ValidationError('Đã vượt giới hạn mã kiểm kê trong ngày. Liên hệ quản trị Kho.')
    return code


def _create(actor, data, location):
    if data.get('code') not in (None, ''):
        raise ValidationError('Mã kiểm kê được cấp tự động. Tải lại giao diện trước khi lập phiếu.')
    if not isinstance(data.get('reason'), str) or not data['reason'].strip():
        raise ValidationError('Vui lòng nhập lý do hoặc phạm vi đếm.')
    reason = text(data['reason'], 'Lý do hoặc phạm vi đếm')
    ids = data.get('lot_ids')
    if not isinstance(ids, list) or not ids or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValidationError('Chọn ít nhất một lô hợp lệ, không lặp.')
    positions = list(StockPosition.objects.select_for_update(of=('self',)).filter(location=location,lot_id__in=ids).order_by('pk'))
    if len(positions) != len(ids):
        raise ValidationError('Lát đầu chỉ kiểm kê lô đã có vị thế tại điểm này; lô chưa xác định ghi sai lệch ngoài sổ.')
    code = _next_stocktake_code()
    item = Stocktake.objects.create(code=code,location=location,reason=reason,created_by=actor)
    for position in positions:
        line = StocktakeLine(stocktake=item,lot_id=position.lot_id)
        snapshot(line,position);line.save()
    audit(actor,'created',item,{}, {'status':item.status,'lot_ids':ids,'code':item.code},reason,location)
    return item


def _count(actor, data, item):
    if item.status != 'DRAFT':
        raise ValidationError('Chỉ nhập kết quả khi phiếu đang kiểm đếm; rút phiếu về trước khi đếm lại.')
    rows = data.get('lines')
    if not isinstance(rows,list) or not rows:
        raise ValidationError('Cần ít nhất một kết quả đếm.')
    lines = {line.pk:line for line in item.lines.select_for_update().select_related('lot__product').order_by('pk')}
    positions={}
    if any(isinstance(row,dict) and row.get('resnapshot') for row in rows):
        positions={p.lot_id:p for p in StockPosition.objects.select_for_update().filter(location=item.location,lot_id__in=[line.lot_id for line in lines.values()]).order_by('pk')}
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or type(row.get('line_id')) is not int or row['line_id'] in seen or row['line_id'] not in lines:
            raise ValidationError('Dòng kiểm kê không hợp lệ hoặc bị lặp.')
        line=lines[row['line_id']];seen.add(line.pk)
        before=state(line)
        counted=amount(row.get('counted'),line.lot.product,zero=True)
        reason=text(row.get('reason'),'Căn cứ kiểm đếm')
        verified=row.get('surplus_verified',False)
        if type(verified) is not bool or type(row.get('resnapshot',False)) is not bool:
            raise ValidationError('Cờ xác minh/chụp lại phải là boolean.')
        if row.get('resnapshot',False):
            position=positions[line.lot_id]
            snapshot(line,position)
        line.counted,line.counted_by,line.counted_at,line.count_reason,line.surplus_verified=counted,actor,timezone.now(),reason,verified
        line.save()
        audit(actor,'counted',line,before,state(line),reason,item.location)
    return item


def _submit(actor, data, item):
    if item.status!='DRAFT' or not item.lines.exists() or item.lines.filter(counted__isnull=True).exists():
        raise ValidationError('Phải kiểm đếm rõ tất cả dòng trước khi gửi; ô trống không phải số 0.')
    item.status,item.submitted_at='SUBMITTED',timezone.now();item.save(update_fields=['status','submitted_at'])
    audit(actor,'submitted',item,{'status':'DRAFT'},{'status':item.status},text(data.get('reason'),'Lý do gửi'),item.location)
    return item


def _reopen(actor, data, item):
    if item.status!='SUBMITTED':
        raise ValidationError('Chỉ rút phiếu đang chờ duyệt.')
    item.status='DRAFT';item.submitted_at=None;item.save(update_fields=['status','submitted_at'])
    audit(actor,'reopened',item,{'status':'SUBMITTED'},{'status':'DRAFT'},text(data.get('reason'),'Lý do kiểm đếm lại'),item.location)
    return item


def _decide(actor, data, item):
    if item.status!='SUBMITTED':
        raise ValidationError('Phiếu không còn chờ duyệt.')
    participated=AuditEntry.objects.filter(actor=actor,action='inventory.stocktake.counted',target_kind='StocktakeLine',target_id__in=[str(pk) for pk in item.lines.values_list('pk',flat=True)]).exists()
    if item.created_by_id==actor.pk or item.lines.filter(counted_by=actor).exists() or participated:
        raise PermissionError('Người lập hoặc người đếm không được tự duyệt/từ chối.')
    reason=text(data.get('reason'),'Lý do quyết định')
    if data['action']=='approve':
        lines=list(item.lines.select_related('lot__product').order_by('lot_id'))
        positions={p.lot_id:p for p in StockPosition.objects.select_for_update(of=('self',)).filter(location=item.location,lot_id__in=[line.lot_id for line in lines]).order_by('pk')}
        for line in lines:
            p=positions.get(line.lot_id)
            if p is None or not unchanged(line,p):
                raise ValidationError(f'Lô #{line.lot_id} có giao dịch/số dư mới; rút phiếu, đối chiếu và chụp lại khi kiểm đếm lại lô này.')
            if line.counted is None:
                raise ValidationError('Thiếu kết quả đếm.')
            delta=line.counted-line.snapshot_physical
            if delta<ZERO and line.counted<p.reserved+p.quarantined:
                raise ValidationError(f'Lô #{line.lot_id}: thiếu ảnh hưởng lượng giữ/cách ly; cần đối soát riêng, chưa được điều chỉnh.')
            if delta>ZERO and (not line.surplus_verified or not line.lot.supplier_lot_code):
                raise ValidationError('Lượng thừa cần xác minh SKU và mã lô, ghi căn cứ trước khi duyệt.')
        for line in lines:
            delta=line.counted-line.snapshot_physical
            if delta:
                apply_stock_change(location=item.location,lot=line.lot,physical_delta=delta,quarantined_delta=max(delta,ZERO),actor=actor,reason=reason+'; '+line.count_reason,reference='STOCKTAKE:'+str(item.pk))
        status='APPROVED'
    else:status='REJECTED'
    item.status,item.decided_by,item.decided_at,item.decision_reason=status,actor,timezone.now(),reason
    item.save(update_fields=['status','decided_by','decided_at','decision_reason'])
    audit(actor,'decided',item,{'status':'SUBMITTED'},{'status':status,'stock_applied':status=='APPROVED','observations_outside_stock':item.observations.count()},reason,item.location)
    return item


def _cancel(actor,data,item):
    if item.status!='DRAFT' or item.created_by_id!=actor.pk:
        raise ValidationError('Chỉ người lập được hủy phiếu đang kiểm đếm; không đảo phiếu đã ghi sổ.')
    reason=text(data.get('reason'),'Lý do hủy');item.status='CANCELLED';item.save(update_fields=['status'])
    audit(actor,'cancelled',item,{'status':'DRAFT'},{'status':item.status},reason,item.location)
    return item


def _observe(actor,data,item):
    if item.status!='DRAFT':raise ValidationError('Chỉ ghi sai lệch ngoài sổ khi phiếu đang kiểm đếm.')
    quantity=amount(data.get('quantity'))
    lot_code=data.get('observed_lot','')
    if not isinstance(lot_code,str) or len(lot_code.strip())>128:raise ValidationError('Mã lô quan sát không hợp lệ.')
    note=StocktakeObservation.objects.create(stocktake=item,observed_sku=text(data.get('observed_sku'),'SKU quan sát',128),observed_lot=lot_code.strip(),quantity=quantity,unit=text(data.get('unit'),'Đơn vị kiểm đếm',64),holding_location=text(data.get('holding_location'),'Vị trí giữ',255),reason=text(data.get('reason'),'Mô tả'),recorded_by=actor)
    audit(actor,'observation.recorded',note,{}, {'stocktake_id':item.pk,'quantity':str(quantity),'outside_stock':True},note.reason,item.location)
    return item


@transaction.atomic
def execute(*,actor,action,event_id,data):
    if not isinstance(data,dict):raise ValidationError('Dữ liệu phải là object.')
    item=None
    if action=='create':
        location=StockLocation.objects.filter(code__iexact=text(data.get('location'),'Điểm tồn',128)).first()
        if location is None:raise PermissionError('Điểm tồn không thuộc phạm vi.')
        require(actor,'create',location)
    else:
        if type(data.get('stocktake_id')) is not int or data['stocktake_id']<=0:raise ValidationError('Mã hồ sơ kiểm kê không hợp lệ.')
        item=Stocktake.objects.select_for_update(of=('self',)).select_related('location').filter(pk=data.get('stocktake_id')).first()
        if item is None:raise PermissionError('Không có phiếu trong phạm vi.')
        location=item.location
        key='approve' if action in ['approve','reject'] else 'count' if action in ['count','submit','reopen','observe'] else 'create' if action=='cancel' else None
        if key is None:raise ValidationError('Thao tác kiểm kê không hợp lệ.')
        require(actor,key,location)
    event_id=text(event_id,'Mã yêu cầu',128)
    digest=hashlib.sha256(json.dumps({'action':action,'data':data},sort_keys=True,ensure_ascii=True).encode()).hexdigest()
    command,created=InventoryCommandResult.objects.get_or_create(source='stocktake:'+str(actor.pk),event_id=event_id,defaults={'operation':action,'payload_hash':digest})
    if not created:
        if command.operation!=action or command.payload_hash!=digest:raise ValidationError('Mã yêu cầu đã dùng với nội dung khác.')
        return command.result
    if action == 'create':
        require_active_locations([location.pk])
    handlers={'create':_create,'count':_count,'submit':_submit,'reopen':_reopen,'approve':_decide,'reject':_decide,'cancel':_cancel,'observe':_observe}
    result=handlers[action](actor,dict(data,action=action),item if item else location)
    command.result={'id':result.pk,'stocktake_id':result.pk,'action':action}
    if action == 'create':
        command.result = {**command.result, 'code': result.code}
    command.save(update_fields=['result'])
    return command.result
