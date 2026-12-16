from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update, or_
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Literal
from app.database import get_db
from app.models import Invoice, InvoiceDuty, Till, TillLine, User, SalesShift
from app.security import get_store_owner_id, is_store_owner, get_user_permissions
from app.routers.shifts import access, now_vn, phase, SLOTS

router = APIRouter(prefix="/api/tills")
def clock():
    return now_vn().replace(tzinfo=None)

def lock(db,oid):
    if db.get_bind().dialect.name=="sqlite":
        db.execute(update(User).where(User.id==oid).values(username=User.username))
    else:
        db.scalar(select(User.id).where(User.id==oid).with_for_update())

def post(db,user,kind,method,ref,amount,invoice=None):
    oid=get_store_owner_id(user)
    lock(db,oid)
    t=db.scalar(select(Till).where(Till.active==f"{oid}:{user.id}"))
    if invoice is not None:
        invoice.duty=InvoiceDuty(seller_id=user.id,seller_name=user.full_name or user.username,
            till_id=t.id if t else None,shift_id=t.shift if t else None,
            label=duty_label(t) if t else "Ngoài ca")
    if t:
        if not method:
            raise HTTPException(409,"Chọn phương thức hoàn tiền trên bản web mới.")
        db.add(TillLine(till=t.id,kind=kind,method=method,ref=str(ref),amount=amount))

def duty_label(t):
    return f"{t.label} · {t.opened:%d/%m/%Y} · Quỹ #{t.id}"

def summary(t,lines):
    expected=t.opening+sum(x.amount for x in lines if x.method=="CASH")
    return dict(id=t.id,cashier=t.cashier,name=t.name,label=t.label,opened=t.opened,closed=t.closed,
        opening=t.opening,counted=t.counted,note=t.note,receiver=t.receiver,recipient=t.recipient,
        accepted=t.accepted,source=t.source,expected=expected,revision=len(lines),
        difference=None if t.counted is None else t.counted-expected,
        lines=[dict(invoice_id=getattr(x,"sale_id",None),kind=x.kind,method=x.method,amount=x.amount,ref=x.ref) for x in lines])

def current(db,u,oid):
    now=clock()
    return next((s for s in db.scalars(select(SalesShift).where(SalesShift.owner_id==oid,
        SalesShift.staff_id==u.id,SalesShift.work_date==now.date()))
        if phase(s.work_date,s.slot,now)=="running" and not db.scalar(select(Till.id).where(Till.shift==s.id))),None)

def receivers(db,oid):
    return [u for u in db.scalars(select(User).where(User.is_active.is_(True),
        or_(User.id==oid,User.parent_owner_id==oid))) if u.id==oid or "pos" in get_user_permissions(u)]

@router.get("")
def overview(db:Session=Depends(get_db),user:User=Depends(access)):
    oid=get_store_owner_id(user)
    stmt=select(Till).where(Till.owner==oid)
    if not is_store_owner(user):
        stmt=stmt.where(or_(Till.cashier==user.id,Till.receiver==user.id))
    rows=db.scalars(stmt.order_by(Till.accepted.is_(None).desc(),Till.id.desc()).limit(60)).all()
    groups={t.id:[] for t in rows}
    for l in db.scalars(select(TillLine).where(TillLine.till.in_(groups.keys())).order_by(TillLine.id)):
        groups[l.till].append(l)
    sales={(tid,code):iid for tid,code,iid in db.execute(
        select(InvoiceDuty.till_id,Invoice.code,Invoice.id).join(Invoice,InvoiceDuty.invoice_id==Invoice.id)
        .where(Invoice.owner_id==oid,InvoiceDuty.till_id.in_(groups.keys())))}
    for tid,lines in groups.items():
        for line in lines:
            if line.kind=="SALE":
                line.sale_id=sales.get((tid,line.ref))
    slot=current(db,user,oid)
    return dict(me=user.id,shift=slot.id if slot else None,label="Chủ cửa hàng" if is_store_owner(user) else SLOTS[slot.slot][0] if slot and "pos" in get_user_permissions(user) else None,
        staff=[dict(id=u.id,name=u.full_name) for u in receivers(db,oid)],
        rows=[summary(t,groups[t.id]) if t.cashier==user.id or is_store_owner(user) else
              dict(id=t.id,name=t.name,label=t.label,cashier=t.cashier,receiver=t.receiver,opened=t.opened,
                   counted=t.counted,closed=t.closed,accepted=t.accepted) for t in rows])

class Action(BaseModel):
    action:Literal["open","close","accept"]
    amount:int=Field(ge=0,le=999999999999,strict=True)
    id:int|None=None
    receiver:int|None=None
    revision:int|None=None
    note:str=Field(default="",max_length=300)
    shift:int|None=None

@router.post("")
def change(body:Action,db:Session=Depends(get_db),user:User=Depends(access)):
    oid=get_store_owner_id(user)
    lock(db,oid)
    now=clock()
    owner=is_store_owner(user)
    t=db.scalar(select(Till).where(Till.owner==oid,Till.id==body.id)) if body.id else None
    if body.action=="open":
        slot=current(db,user,oid)
        key=f"{oid}:{user.id}"
        if not owner and ("pos" not in get_user_permissions(user) or not slot or slot.id!=body.shift):
            raise HTTPException(409,"Cần đăng ký ca đang diễn ra và có quyền bán hàng.")
        if db.scalar(select(Till.id).where(Till.active==key)):
            raise HTTPException(409,"Bạn đang có quỹ mở.")
        if body.id and (not t or t.receiver!=user.id or not t.accepted or t.counted!=body.amount or
            db.scalar(select(Till.id).where(Till.source==body.id))):
            raise HTTPException(409,"Tiền bàn giao không hợp lệ hoặc đã sử dụng.")
        db.add(Till(owner=oid,cashier=user.id,name=user.full_name,active=key,opened=now,
            shift=None if owner else slot.id,label="Chủ cửa hàng" if owner else SLOTS[slot.slot][0],
            opening=body.amount,source=body.id))
    elif not t:
        raise HTTPException(404,"Không tìm thấy quỹ.")
    elif body.action=="close":
        if not owner and t.cashier!=user.id:
            raise HTTPException(403,"Không có quyền đóng quỹ này.")
        if not t.active:
            raise HTTPException(409,"Quỹ đã đóng.")
        lines=db.scalars(select(TillLine).where(TillLine.till==t.id)).all()
        if len(lines)!=body.revision:
            raise HTTPException(409,"Quỹ vừa thay đổi. Hãy kiểm đếm lại.")
        if body.amount!=summary(t,lines)["expected"] and not body.note.strip():
            raise HTTPException(422,"Cần giải trình chênh lệch.")
        u=next((u for u in receivers(db,oid) if u.id==body.receiver and u.id!=t.cashier),None)
        if not u and not (owner and t.cashier==oid and body.receiver==oid):
            raise HTTPException(422,"Chọn người nhận khác thu ngân.")
        t.closed,t.active,t.closed_by,t.counted,t.note=now,None,user.id,body.amount,body.note.strip()
        t.receiver,t.recipient=body.receiver,u.full_name if u else user.full_name
        if not u:t.accepted=now
    else:
        if t.receiver!=user.id:raise HTTPException(403,"Chỉ người được bàn giao mới có thể nhận.")
        if not t.closed or t.accepted or t.counted!=body.amount:
            raise HTTPException(409,"Số tiền không khớp hoặc đã nhận.")
        t.accepted=now
    db.commit()
    return {"ok":True}

@router.get("/current")
def status(db:Session=Depends(get_db),user:User=Depends(access)):
    oid=get_store_owner_id(user)
    t=db.scalar(select(Till).where(Till.active==f"{oid}:{user.id}"))
    shift=db.get(SalesShift,t.shift) if t and t.shift else None
    return {"id":t.id if t else None,"label":t.label if t else None,
            "overdue":bool(shift and phase(shift.work_date,shift.slot,clock())=="ended")}
