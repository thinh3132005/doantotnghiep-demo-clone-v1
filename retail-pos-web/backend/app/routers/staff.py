import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import StaffCreate, StaffUpdate, UserOut
from app.security import (
    hash_password,
    normalize_staff_permissions,
    require_store_owner,
    serialize_user_out,
)

router = APIRouter(prefix="/api/staff", tags=["Staff & RBAC"])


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

    perms = normalize_staff_permissions(
        body.permissions if body.permissions is not None else ["pos", "invoices", "customers"]
    )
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
        select(User).where(User.id == staff_id, User.parent_owner_id == current_user.id)
    )
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên thuộc cửa hàng của bạn")

    data = body.model_dump(exclude_unset=True)
    if "password" in data:
        pwd = data.pop("password")
        if pwd:
            user.password_hash = hash_password(pwd)
    if "permissions" in data:
        perms = normalize_staff_permissions(data.pop("permissions"))
        user.permissions_json = json.dumps(perms)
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
        select(User).where(User.id == staff_id, User.parent_owner_id == current_user.id)
    )
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên thuộc cửa hàng của bạn")
    db.delete(user)
    db.commit()
    return None
