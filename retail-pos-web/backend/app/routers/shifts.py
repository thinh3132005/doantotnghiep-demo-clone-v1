from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SalesShift, User, AttendanceEvent, ShiftCancellation
from app.security import require_store_owner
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
    history = {r.id: [] for r in rows}
    if rows:
        events = db.scalars(select(AttendanceEvent).where(
            AttendanceEvent.shift_id.in_(history.keys())).order_by(AttendanceEvent.revision))
        for event in events:
            history[event.shift_id].append(serialize_event(event, owner))
    roster = {key: [] for key in SLOTS}
    for slot, name, uid in db.execute(select(SalesShift.slot, SalesShift.staff_name, SalesShift.staff_id)
            .where(SalesShift.owner_id == oid, SalesShift.work_date == day).order_by(SalesShift.id)):
        roster[slot].append(dict(name=name, is_me=uid == user.id))
    summary = {}
    if not owner:
        week = day - timedelta(days=day.weekday())
        month = day.replace(day=1)
        month_end = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
        for key, first, last in [("week", week, week+timedelta(days=7)), ("month", month, month_end)]:
            shifts = db.scalars(select(SalesShift).where(SalesShift.owner_id == oid,
                SalesShift.staff_id == user.id, SalesShift.work_date >= first, SalesShift.work_date < last)).all()
            latest = {}
            if shifts:
                for event in db.scalars(select(AttendanceEvent).where(
                        AttendanceEvent.shift_id.in_([r.id for r in shifts])).order_by(AttendanceEvent.revision)):
                    latest[event.shift_id] = event
            summary[key] = dict(start=first, end=last-timedelta(days=1),
                scheduled_minutes=sum((SLOTS[r.slot][2]-SLOTS[r.slot][1])*60 for r in shifts),
                worked_minutes=sum(e.end-e.start for e in latest.values() if e.status == "done" and e.end is not None),
                pending=sum(1 for r in shifts if phase(r.work_date,r.slot,now) != "open" and
                    (r.id not in latest or latest[r.id].status in ("working","unmarked"))))
    blocked = set(db.scalars(select(ShiftCancellation.slot).where(
        ShiftCancellation.owner_id == oid, ShiftCancellation.staff_id == user.id,
        ShiftCancellation.work_date == day)).all()) if not owner else set()
    slots = []
    for key, (label, start, end) in SLOTS.items():
        people = []
        for r in rows:
            if r.slot != key:
                continue
            records = history[r.id]
            people.append(dict(id=r.id, staff_id=r.staff_id, name=r.staff_name,
                               available=r.staff_id in eligible,
                               attendance=records[-1] if records else None,
                               history=records if owner else []))
        slots.append(dict(key=key, label=label, start=f"{start:02}:00", end=f"{end:02}:00",
                          self_registration_blocked=key in blocked, capacity=2, registered_count=len(roster[key]), roster=roster[key], hours=end-start, phase=phase(day, key, now), registrations=people))
    return dict(work_date=day, today=now.date(), slots=slots, summary=summary,
                staff=[dict(id=u.id, name=u.full_name, username=u.username)
                       for u in eligible.values()] if owner else [])


@router.post("", status_code=201)
def register(body: Registration, db: Session = Depends(get_db), user: User = Depends(access)):
    oid = get_store_owner_id(user)
    uid = body.staff_id if body.staff_id is not None else user.id
    if not is_store_owner(user) and uid != user.id:
        raise HTTPException(403, "Bạn chỉ được đăng ký ca của mình.")
    # Serialize registrations per store, including SQLite where FOR UPDATE is ignored.
    db.execute(update(User).where(User.id == oid).values(is_active=User.is_active))
    staff = db.scalar(select(User).where(User.id == uid, User.parent_owner_id == oid,
                                         User.is_active.is_(True)))
    if not staff or not get_user_permissions(staff):
        raise HTTPException(404, "Không tìm thấy nhân viên đang hoạt động tại cửa hàng.")
    check_open(body.work_date, body.slot)
    if not is_store_owner(user) and db.scalar(select(ShiftCancellation.id).where(
            ShiftCancellation.owner_id == oid, ShiftCancellation.staff_id == uid,
            ShiftCancellation.work_date == body.work_date, ShiftCancellation.slot == body.slot).limit(1)):
        raise HTTPException(403, "Bạn đã hủy ca này. Vui lòng liên hệ chủ cửa hàng để được xếp lại.")
    count = db.scalar(select(func.count(SalesShift.id)).where(
        SalesShift.owner_id == oid, SalesShift.work_date == body.work_date, SalesShift.slot == body.slot))
    if count >= 2:
        raise HTTPException(409, "Ca đã đủ 2 nhân viên. Vui lòng chọn ca khác.")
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
    oid = get_store_owner_id(user)
    db.execute(update(User).where(User.id == oid).values(is_active=User.is_active))
    stmt = select(SalesShift).where(SalesShift.id == entry_id,
                                     SalesShift.owner_id == get_store_owner_id(user))
    if not is_store_owner(user):
        stmt = stmt.where(SalesShift.staff_id == user.id)
    entry = db.scalar(stmt.with_for_update())
    if not entry:
        raise HTTPException(404, "Không tìm thấy đăng ký ca.")
    check_open(entry.work_date, entry.slot)
    if entry.staff_id is not None:
        db.add(ShiftCancellation(owner_id=entry.owner_id, staff_id=entry.staff_id,
            work_date=entry.work_date, slot=entry.slot, actor_id=user.id))
    db.delete(entry)
    db.commit()



class AttendanceInput(BaseModel):
    revision: int = Field(ge=0)
    action: Literal["in", "out", "absent", "manual", "clear"]
    start: int | None = Field(default=None, ge=0, lt=1440)
    end: int | None = Field(default=None, ge=0, lt=1440)
    note: str = Field(default="", max_length=250)


def serialize_event(event, owner):
    return dict(revision=event.revision, status=event.status, start=event.start, end=event.end,
                minutes=event.end - event.start if event.end is not None else 0,
                recorded_at=event.recorded_at, note=event.note if owner else "")


@router.post("/{entry_id}/attendance")
def mark(entry_id: int, body: AttendanceInput, db: Session = Depends(get_db),
         user: User = Depends(require_store_owner)):
    shift = db.scalar(select(SalesShift).where(
        SalesShift.id == entry_id, SalesShift.owner_id == user.id).with_for_update())
    if not shift:
        raise HTTPException(404, "Không tìm thấy ca của nhân viên trong cửa hàng.")
    now = now_vn()
    current = phase(shift.work_date, shift.slot, now)
    if current == "open":
        raise HTTPException(409, "Chưa đến giờ bắt đầu ca.")
    prev = db.scalar(select(AttendanceEvent).where(AttendanceEvent.shift_id == entry_id)
                     .order_by(AttendanceEvent.revision.desc()).limit(1))
    revision = prev.revision if prev else 0
    stale = "Bảng công đã thay đổi. Vui lòng kiểm tra lại."
    if body.revision != revision:
        raise HTTPException(409, stale)
    _, first, last = SLOTS[shift.slot]
    clock = now.hour * 60 + now.minute
    ceiling = last * 60 if current == "ended" else clock
    status = prev.status if prev else "unmarked"
    note = body.note.strip()
    start = end = None
    if body.action == "in":
        if current != "running" or status != "unmarked":
            raise HTTPException(409, "Không thể chấm vào. Hãy kiểm tra ca hoặc nhập giờ thực tế.")
        status, start = "working", clock
    elif body.action == "out":
        if current != "running" or status != "working":
            raise HTTPException(409, "Hãy kiểm tra giờ vào và nhập giờ ra thực tế.")
        status, start, end = "done", prev.start, clock
    elif body.action == "manual":
        start, end = body.start, body.end
        if start is None or (end is None and current == "ended"):
            raise HTTPException(422, "Cần giờ vào và giờ ra cho ca đã kết thúc.")
        status = "done" if end is not None else "working"
    else:
        status = "absent" if body.action == "absent" else "unmarked"
    if body.action == "clear" or (prev and prev.status != "unmarked" and body.action != "out"):
        if not note:
            raise HTTPException(422, "Vui lòng ghi lý do điều chỉnh.")
    if start is not None and not first * 60 <= start <= ceiling:
        raise HTTPException(422, "Giờ vào phải thuộc ca và không ở tương lai.")
    if end is not None and not start < end <= ceiling:
        raise HTTPException(422, "Giờ ra phải sau giờ vào, trong ca và không ở tương lai.")
    event = AttendanceEvent(shift_id=shift.id, revision=revision+1, actor_id=user.id,
                            recorded_at=now.replace(tzinfo=None), status=status,
                            start=start, end=end, note=note)
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, stale)
    return serialize_event(event, True)
