import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    iterations = 120_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt, expected_digest = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iter_str))
        return hmac.compare_digest(dk.hex(), expected_digest) or hmac.compare_digest(
            base64.b64encode(dk).decode("ascii"), expected_digest
        )
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(user_id: int, username: str, role: str, session_key: str | None = None) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    now = int(time.time())
    payload_dict = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "session_key": session_key,
        "iat": now,
        "exp": now + settings.jwt_expire_hours * 3600,
    }
    payload = _b64url_encode(json.dumps(payload_dict, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(settings.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Invalid token format")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(settings.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn",
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để tiếp tục",
        )
    payload = decode_access_token(credentials.credentials)
    user_id = int(payload["sub"])
    user = db.get(User, user_id)
    if (not user or not user.is_active or payload.get("session_key") != user.session_key
            or payload.get("username") != user.username or payload.get("role") != user.role):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tài khoản không tồn tại hoặc đã bị khóa",
        )
    if user.parent_owner_id:
        parent = db.get(User, user.parent_owner_id)
        if not parent or not parent.is_active or not is_store_owner(parent):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Cửa hàng quản lý tài khoản nhân viên này đã bị khóa",
            )
    return user


def require_roles(*roles: str) -> Callable:
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn không có quyền thực hiện thao tác này",
            )
        return current_user

    return _checker


STAFF_ALLOWED_PERMS: tuple[str, ...] = ("pos", "invoices", "customers", "refunds")
OWNER_ALL_PERMS: tuple[str, ...] = (
    "dashboard",
    "pos",
    "products",
    "inventory",
    "invoices",
    "refunds",
    "partners",
    "reports",
    "staff",
)


def is_store_owner(user: User) -> bool:
    return user.parent_owner_id is None and (user.role or "").upper() in ("ADMIN", "MANAGER")


def get_store_owner_id(user: User) -> int:
    return int(user.parent_owner_id or user.id)


def get_store_owner(db: Session, user: User) -> User:
    if user.parent_owner_id:
        owner = db.get(User, user.parent_owner_id)
        if owner:
            return owner
    return user


def normalize_staff_permissions(raw: list[str] | None) -> list[str]:
    if not isinstance(raw, list) or any(p not in STAFF_ALLOWED_PERMS for p in raw):
        return []
    if "refunds" in raw and "invoices" not in raw:
        return []
    return [p for p in STAFF_ALLOWED_PERMS if p in raw]


def get_user_permissions(user: User) -> list[str]:
    if is_store_owner(user):
        return list(OWNER_ALL_PERMS)
    if not user.parent_owner_id or not user.permissions_json:
        return []
    try:
        return normalize_staff_permissions(json.loads(user.permissions_json))
    except (ValueError, TypeError):
        return []


def serialize_user_out(db: Session, user: User) -> dict:
    store_name = user.store_name
    if user.parent_owner_id:
        owner = db.get(User, user.parent_owner_id)
        if owner and owner.store_name:
            store_name = owner.store_name
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "address": user.address,
        "store_name": store_name,
        "parent_owner_id": user.parent_owner_id,
        "permissions": get_user_permissions(user),
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }


def require_store_owner(current_user: User = Depends(get_current_user)) -> User:
    if not is_store_owner(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chức năng này chỉ dành cho Chủ cửa hàng",
        )
    return current_user


def require_permission(*any_of: str) -> Callable:
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if is_store_owner(current_user):
            return current_user
        perms = set(get_user_permissions(current_user))
        if not any(p in perms for p in any_of):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài khoản nhân viên chưa được cấp quyền cho chức năng này",
            )
        return current_user

    return _checker
