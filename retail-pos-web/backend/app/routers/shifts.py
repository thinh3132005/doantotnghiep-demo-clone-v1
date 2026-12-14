from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SalesShift, User
from app.security import get_store_owner_id, get_user_permissions, is_store_owner, require_permission

router = APIRouter(prefix="/api/shifts", tags=["Sales shifts"])
access = require_permission("pos", "invoices", "customers")
SLOTS = {"morning": ("Ca sáng", 7, 12), "afternoon": ("Ca chiều", 12, 17),
         "evening": ("Ca tối", 17, 23)}


def now_vn():
    return datetime.now(timezone(timedelta(hours=7)))


def phase(day, slot, now):
    _, start, end = SLOTS[slot]
    if day < now.date() or (day == now.date() and now.hour >= end):
        return "ended"
    if day == now.date() and now.hour >= start:
        return "running"
    return "open"


def check_open(day, slot):
    if phase(day, slot, now_vn()) != "open":
        raise HTTPException(409, "Ca đã bắt đầu hoặc kết thúc. Không thể thay đổi lịch.")


class Registration(BaseModel):
    work_date: date
    slot: Literal["morning", "afternoon", "evening"]
    staff_id: int | None = None


@router.get("")
def schedule(work_date: date | None = None, db: Session = Depends(get_db),
             user: User = Depends(access)):
    now = now_vn()
    day = work_date or now.date()
    owner = is_store_owner(user)
    oid = get_store_owner_id(user)
    staff = db.scalars(select(User).where(User.parent_owner_id == oid, User.is_active.is_(True))
                       .order_by(User.full_name, User.id)).all() if owner else [user]
    eligible = {u.id: u for u in staff if get_user_permissions(u)}
    stmt = select(SalesShift).where(SalesShift.owner_id == oid, SalesShift.work_date == day)
    if not owner:
        stmt = stmt.where(SalesShift.staff_id == user.id)
    rows = db.scalars(stmt.order_by(SalesShift.id)).all()
    slots = []
    for key, (label, start, end) in SLOTS.items():
        people = [dict(id=r.id, staff_id=r.staff_id, name=r.staff_name,
                       available=r.staff_id in eligible) for r in rows if r.slot == key]
        slots.append(dict(key=key, label=label, start=f"{start:02}:00", end=f"{end:02}:00",
                          hours=end-start, phase=phase(day, key, now), registrations=people))
    return dict(work_date=day, today=now.date(), slots=slots,
                staff=[dict(id=u.id, name=u.full_name, username=u.username)
                       for u in eligible.values()] if owner else [])


@router.post("", status_code=201)
def register(body: Registration, db: Session = Depends(get_db), user: User = Depends(access)):
    oid = get_store_owner_id(user)
    uid = body.staff_id if body.staff_id is not None else user.id
    if not is_store_owner(user) and uid != user.id:
        raise HTTPException(403, "Bạn chỉ được đăng ký ca của mình.")
    staff = db.scalar(select(User).where(User.id == uid, User.parent_owner_id == oid,
                                         User.is_active.is_(True)))
    if not staff or not get_user_permissions(staff):
        raise HTTPException(404, "Không tìm thấy nhân viên đang hoạt động tại cửa hàng.")
    check_open(body.work_date, body.slot)
    entry = SalesShift(owner_id=oid, work_date=body.work_date, slot=body.slot,
                       staff_id=uid, staff_name=staff.full_name, registered_by=user.username)
    db.add(entry)
    try:
        db.flush()
        result = {"id": entry.id}
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Không thể đăng ký. Kiểm tra ca đã đăng ký và tài khoản nhân viên.")
    return result


@router.delete("/{entry_id}", status_code=204)
def cancel(entry_id: int, db: Session = Depends(get_db), user: User = Depends(access)):
    stmt = select(SalesShift).where(SalesShift.id == entry_id,
                                     SalesShift.owner_id == get_store_owner_id(user))
    if not is_store_owner(user):
        stmt = stmt.where(SalesShift.staff_id == user.id)
    entry = db.scalar(stmt.with_for_update())
    if not entry:
        raise HTTPException(404, "Không tìm thấy đăng ký ca.")
    check_open(entry.work_date, entry.slot)
    db.delete(entry)
    db.commit()
