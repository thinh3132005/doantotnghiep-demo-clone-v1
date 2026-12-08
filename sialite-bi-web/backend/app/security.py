"""Authentication, PBKDF2 password hashing, signed HttpOnly sessions, and 4-role RBAC + RLS."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import SECRET_KEY
from .database import get_db
from .models import AppUser, DimStore, SIARole, UserStoreGrant

SESSION_COOKIE = "sia_session"
CSRF_COOKIE = "sia_csrf"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 150_000)
    return f"pbkdf2_sha256$150000${salt_val}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iters_str, salt_val, encoded_dk = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt_val.encode("utf-8"), int(iters_str)
        )
        return hmac.compare_digest(base64.b64encode(dk).decode("ascii"), encoded_dk) or hmac.compare_digest(
            dk.hex(), encoded_dk
        )
    except ValueError:
        return False


def create_signed_session_token(user_id: int, username: str) -> str:
    payload = json.dumps(
        {"uid": user_id, "u": username, "exp": int(time.time()) + SESSION_TTL_SECONDS},
        separators=(",", ":"),
    ).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_signed_session_token(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    b64, sig = token.rsplit(".", 1)
    expected = hmac.new(SECRET_KEY.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    pad = "=" * (-len(b64) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except (ValueError, KeyError):
        return None


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> AppUser | None:
    tok = request.cookies.get(SESSION_COOKIE)
    claims = verify_signed_session_token(tok)
    if not claims:
        return None
    user = db.get(AppUser, int(claims["uid"]))
    if not user or not user.is_active:
        return None
    return user


def require_user(user: AppUser | None = Depends(get_optional_user)) -> AppUser:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
        )
    return user


def permitted_stores_for_user(db: Session, user: AppUser) -> list[DimStore]:
    all_stores = list(
        db.scalars(select(DimStore).where(DimStore.is_active.is_(True)).order_by(DimStore.code))
    )
    granted_ids = set(
        db.scalars(select(UserStoreGrant.store_id).where(UserStoreGrant.user_id == user.id))
    )
    if granted_ids and user.role != SIARole.ADMIN:
        return [s for s in all_stores if s.id in granted_ids]
    if user.role in (SIARole.ADMIN, SIARole.MANAGER, SIARole.PLANNER):
        return all_stores
    return []


def build_capabilities(db: Session, user: AppUser) -> dict[str, Any]:
    role = user.role
    stores = permitted_stores_for_user(db, user)
    is_admin = role == SIARole.ADMIN
    is_mgr = role == SIARole.MANAGER
    is_plan = role == SIARole.PLANNER
    is_store_mgr = role == SIARole.STORE_MANAGER
    return {
        "sia_role": role,
        "sia_role_label": SIARole.LABELS.get(role, role),
        "hide_cost_profit": is_store_mgr,
        "can_view_forecast": not is_store_mgr,
        "can_adjust_forecast": is_plan or is_admin,
        "can_edit_proposals": is_plan or is_admin,
        "can_approve_proposals": is_mgr or is_admin,
        "can_view_abc_xyz": not is_store_mgr,
        "can_use_assistant": True,
        "can_manage_system": is_admin,
        "permitted_store_codes": [s.code for s in stores],
    }


def build_session_payload(
    db: Session, user: AppUser | None, csrf_token: str
) -> dict[str, Any]:
    if user is None:
        return {
            "authenticated": False,
            "username": None,
            "csrf_token": csrf_token,
            "profiles": [],
            "areas": [],
            "analytics_access": False,
            "analytics_manage_access": False,
            "stock_access": False,
            "sia_role": None,
            "sia_role_label": "",
            "hide_cost_profit": True,
            "can_view_forecast": False,
            "can_adjust_forecast": False,
            "can_edit_proposals": False,
            "can_approve_proposals": False,
            "can_view_abc_xyz": False,
            "can_use_assistant": False,
            "can_manage_system": False,
            "permitted_store_codes": [],
        }

    caps = build_capabilities(db, user)
    profiles = ["ADMINISTRATION"] if user.role == SIARole.ADMIN else ["MANAGEMENT"]
    return {
        "authenticated": True,
        "username": user.username,
        "full_name": user.full_name or user.username,
        "email": user.email,
        "phone": user.phone,
        "department": user.department,
        "csrf_token": csrf_token,
        "profiles": profiles,
        "areas": ["ANALYTICS"],
        "analytics_access": True,
        "analytics_manage_access": caps["can_manage_system"],
        "stock_access": True,
        **caps,
    }
