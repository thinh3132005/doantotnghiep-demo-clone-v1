from uuid import uuid4
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import StaffAccessEvent, User
from app.schemas import StaffCreate, StaffUpdate, UserOut
from app.security import (
    get_user_permissions,
    hash_password,
    normalize_staff_permissions,
    require_store_owner,
    serialize_user_out,
)

router = APIRouter(prefix="/api/staff", tags=["Staff & RBAC"])


def _validate_permissions(raw):
    perms = normalize_staff_permissions(raw)
    if raw is None or (raw and not perms):
        raise HTTPException(422, "Quyền không hợp lệ. Xác nhận hoàn tiền cần quyền Hóa đơn và Trả hàng.")
    return perms


def _snapshot(user):
    return dict(permissions=get_user_permissions(user), active=user.is_active)


def _record(db, owner, user, action, before=None):
    db.add(StaffAccessEvent(
        owner_id=owner.id, actor_name=owner.username, staff_id=user.id, username=user.username,
        action=action, before_json=json.dumps(before),
        after_json=json.dumps(None if action == "DELETE" else _snapshot(user)),
    ))


@router.get("/access-history")
def access_history(db: Session = Depends(get_db), current_user: User = Depends(require_store_owner)):
    events = db.scalars(select(StaffAccessEvent).where(
        StaffAccessEvent.owner_id == current_user.id
    ).order_by(StaffAccessEvent.id.desc()).limit(100))
    return [dict(id=e.id, username=e.username, actor=e.actor_name, action=e.action,
                 before=json.loads(e.before_json), after=json.loads(e.after_json),
                 created_at=e.created_at) for e in events]


@router.get("", response_model=list[UserOut])
def list_staff(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    """Return ONLY staff accounts belonging to the logged-in Store Owner."""
    users = db.scalars(
        select(User)
        .where(User.parent_owner_id == current_user.id)
        .order_by(User.id.desc())
    ).all()
    return [UserOut.model_validate(serialize_user_out(db, u)) for u in users]


@router.post("", response_model=UserOut, status_code=201)
def create_staff(
    body: StaffCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    uname = body.username.strip().lower()
    if db.scalar(select(User).where(func.lower(User.username) == uname)):
        raise HTTPException(status_code=400, detail="Tên đăng nhập đã tồn tại, vui lòng chọn tên khác")
    email_clean = body.email.strip().lower() if body.email and body.email.strip() else None
    if email_clean and db.scalar(select(User).where(func.lower(User.email) == email_clean)):
        raise HTTPException(status_code=400, detail="Email này đã được sử dụng cho tài khoản khác")

    if body.role != "CASHIER":
        raise HTTPException(422, "Chỉ được tạo tài khoản nhân viên bán hàng.")
    perms = _validate_permissions(body.permissions)
    if not perms:
        raise HTTPException(422, "Chọn ít nhất một quyền khi tạo nhân viên.")
    user = User(
        username=uname,
        full_name=body.full_name.strip(),
        email=email_clean,
        phone=body.phone.strip() if body.phone else None,
        store_name=current_user.store_name,
        parent_owner_id=current_user.id,
        permissions_json=json.dumps(perms),
        password_hash=hash_password(body.password),
        role="CASHIER",
        is_active=True,
    )
    db.add(user)
    db.flush()
    _record(db, current_user, user, "CREATE")
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(serialize_user_out(db, user))


@router.put("/{staff_id}", response_model=UserOut)
def update_staff(
    staff_id: int,
    body: StaffUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    user = db.scalar(
        select(User).where(User.id == staff_id, User.parent_owner_id == current_user.id).with_for_update()
    )
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên thuộc cửa hàng của bạn")

    before = _snapshot(user)
    data = body.model_dump(exclude_unset=True)
    expected = data.pop("expected_permissions", None)
    if expected is not None and set(expected) != set(before["permissions"]):
        raise HTTPException(409, "Quyền đã thay đổi. Hãy mở lại hồ sơ nhân viên trước khi lưu.")
    if "role" in data and data["role"] != user.role:
        raise HTTPException(422, "Không thể đổi vai trò tài khoản tại đây.")
    if "is_active" in data and data["is_active"] is None:
        raise HTTPException(422, "Trạng thái không hợp lệ.")
    if "permissions" in data:
        user.permissions_json = json.dumps(_validate_permissions(data.pop("permissions")))
    if body.password or data.get("is_active") is False:
        user.session_key = uuid4().hex
    if "password" in data:
        pwd = data.pop("password")
        if pwd:
            user.password_hash = hash_password(pwd)
    if "role" in data:
        # Staff created by store owner always remain counter staff (cannot escalate to store owner)
        data.pop("role")
    if "email" in data:
        em = data["email"].strip().lower() if data["email"] else None
        if em and db.scalar(select(User).where(func.lower(User.email) == em, User.id != user.id)):
            raise HTTPException(status_code=400, detail="Email này đã được sử dụng")
        data["email"] = em
    for k, v in data.items():
        setattr(user, k, v)
    if before != _snapshot(user) or body.password:
        _record(db, current_user, user, "PASSWORD" if body.password else "UPDATE", before)
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(serialize_user_out(db, user))


@router.delete("/{staff_id}", status_code=204)
def delete_staff(
    staff_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    user = db.scalar(
        select(User).where(User.id == staff_id, User.parent_owner_id == current_user.id).with_for_update()
    )
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên thuộc cửa hàng của bạn")
    _record(db, current_user, user, "DELETE", _snapshot(user))
    db.delete(user)
    db.commit()
    return None
