"""Authentication, Session, 6-Digit Email OTP Password Reset & Account Profile endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import secrets
import time
from typing import Any
from urllib import request as urllib_request

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, desc, func, or_, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    LoginSession,
    ActivityLog,
    AppUser,
    DimProduct,
    DimStore,
    FactInventoryDaily,
    FactSalesDaily,
    PasswordResetOTP,
    SIAAlert,
    SIARole,
    UserStoreGrant,
    format_vn_dt,
    utc_now,
    vn_today,
)
from ..services.seed_service import active_source_kind
from ..security import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    build_capabilities,
    build_session_payload,
    create_signed_session_token,
    get_optional_user,
    permitted_stores_for_user,
    hash_password,
    require_user,
    verify_password,
)
from ..services.email_service import (
    EmailDeliveryError,
    is_smtp_configured,
    send_email_change_otp_email,
    send_password_reset_otp_email,
)

router = APIRouter(prefix="/api/admin", tags=["Auth & Account"])


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _sync_account_to_pos(user: AppUser, *, required: bool = False, status_only: bool = False, owner: AppUser | None = None, previous_email: str = "", provision: bool = False) -> None:
    pos_url = os.getenv("RETAILPRO_SYNC_URL", "http://127.0.0.1:8010/api/auth/sync-from-sialite").strip()
    if not pos_url:
        if required:
            raise HTTPException(status_code=503, detail="Chưa cấu hình kết nối tài khoản với trang bán hàng.")
        return
    try:
        payload = json.dumps(
            {
                "username": user.username,
                "email": user.email or "",
                "full_name": user.full_name or user.username,
                "phone": user.phone or "",
                "password_hash": user.password_hash,
                "is_active": user.is_active and user.role in (SIARole.PLANNER, SIARole.MANAGER),
                "status_only": status_only or user.role not in (SIARole.PLANNER, SIARole.MANAGER),
                "sia_role": user.role,
                "previous_email": previous_email,
                "owner_email": owner.email if owner else "",
                "provision": provision,
            }
        ).encode("utf-8")
        req = urllib_request.Request(
            pos_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "X-Sync-Secret": "sialite-shared-webhook-2026",
            },
            method="POST",
        )
        with urllib_request.urlopen(req, timeout=3) as reply:
            result = json.load(reply)
        if required and result.get("status") != "synced" and not ((status_only or user.role not in (SIARole.PLANNER, SIARole.MANAGER)) and result.get("status") == "not_found"):
            raise ValueError("Không tìm thấy tài khoản trên trang bán hàng.")
    except Exception as exc:
        if required:
            raise HTTPException(status_code=502, detail="Không đồng bộ được trạng thái tài khoản sang trang bán hàng. Vui lòng thử lại.") from exc


def _ensure_personal_store_for_user(db: Session, user: AppUser, custom_store_name: str = "") -> DimStore:
    """Ensure a 1-to-1 DimStore & UserStoreGrant exists for a synced POS store owner."""
    existing_grant = db.scalar(select(UserStoreGrant).where(UserStoreGrant.user_id == user.id))
    if existing_grant:
        st = db.get(DimStore, existing_grant.store_id)
        if st:
            if custom_store_name and st.name != custom_store_name:
                st.name = custom_store_name
                db.flush()
            return st
    clean_code = "".join(ch for ch in user.username.upper() if ch.isalnum())[:10] or f"U{user.id}"
    store_code = f"POS_{clean_code}"
    store = db.scalar(select(DimStore).where(DimStore.code == store_code))
    if not store:
        store = DimStore(
            code=store_code,
            name=custom_store_name or f"Cửa hàng {user.full_name or user.username}",
            region="Cửa hàng POS 1-1",
            is_active=True,
        )
        db.add(store)
        db.flush()
    db.add(UserStoreGrant(user_id=user.id, store_id=store.id))
    db.flush()
    return store


@router.post("/sync-store-account/")
async def sync_store_account(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    secret = request.headers.get("X-Sync-Secret", "")
    if secret != "sialite-shared-webhook-2026":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid sync secret")
    body = await request.json()
    username = str(body.get("username") or "").strip().lower()
    email = str(body.get("email") or "").strip().lower()
    password_hash = str(body.get("password_hash") or "").strip()
    full_name = str(body.get("full_name") or username).strip()
    custom_store_name = str(body.get("store_name") or "").strip()
    phone = str(body.get("phone") or "").strip()
    if not username or not password_hash:
        raise HTTPException(status_code=400, detail="Missing username or password_hash")

    existing = db.scalar(
        select(AppUser).where(
            or_(func.lower(AppUser.username) == username, (func.lower(AppUser.email) == email) if email else False)
        )
    )
    if existing:
        if not existing.is_active or existing.role != SIARole.MANAGER:
            raise HTTPException(status_code=403, detail="Tài khoản không thuộc chủ cửa hàng đang hoạt động.")
        existing.password_hash = password_hash
        if full_name:
            existing.full_name = full_name
        if email:
            existing.email = email
        if phone:
            existing.phone = phone
        target_user = existing
    else:
        target_user = AppUser(
            username=username,
            password_hash=password_hash,
            role=SIARole.MANAGER,
            full_name=full_name,
            email=email,
            phone=phone,
            department="Quản lý cửa hàng",
            is_active=True,
        )
        db.add(target_user)
        db.flush()

    store_code = ""
    if target_user.username not in ("admin01", "manager01", "planner01", "cht_ch01"):
        st = _ensure_personal_store_for_user(db, target_user, custom_store_name)
        store_code = st.code

    db.commit()
    return {"status": "synced", "username": target_user.username, "store_code": store_code}


@router.post("/sync-store-event/")
async def sync_store_event(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Receive real-time product, inventory, and sales updates from a 1-to-1 POS store (5174)."""
    secret = request.headers.get("X-Sync-Secret", "")
    if secret != "sialite-shared-webhook-2026":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid sync secret")
    body = await request.json()
    email = str(body.get("owner_email") or "").strip().lower()
    username = str(body.get("owner_username") or "").strip().lower()
    event_type = str(body.get("event_type") or "inventory_snapshot").strip()
    items = body.get("items") or []

    user = db.scalar(
        select(AppUser).where(
            or_(
                (func.lower(AppUser.email) == email) if email else False,
                (func.lower(AppUser.username) == username) if username else False,
            )
        )
    )
    if not user:
        return {"status": "ignored", "reason": "owner_not_found"}

    store = _ensure_personal_store_for_user(db, user)
    today = vn_today()
    from ..services.live_store import enabled
    if enabled():
        # Act on the committed POS data, never apply event quantities twice.
        db.commit()
        request.app.state.pos_changed.set()
        return {"status":"queued", "store_code":store.code, "synced_items":0}
    src = active_source_kind(db)
    synced_count = 0

    for it in items:
        raw_sku = str(it.get("sku") or "").strip().upper()
        if not raw_sku:
            continue
        scoped_sku = f"{store.code}-{raw_sku}"
        prod = db.scalar(select(DimProduct).where(DimProduct.sku == scoped_sku))
        unit_price = float(it.get("sale_price") or it.get("unit_price") or 0)
        unit_cost = float(it.get("cost_price") or it.get("unit_cost") or 0)
        if not prod:
            prod = DimProduct(
                sku=scoped_sku,
                name=str(it.get("name") or raw_sku),
                unit_name=str(it.get("unit") or "Cái"),
                category_name=str(it.get("category_name") or "Hàng hóa POS"),
                supplier_code=f"NCC_{store.code}",
                supplier_name=str(it.get("supplier_name") or f"NCC {store.name}"),
                default_unit_price=unit_price,
                default_unit_cost=unit_cost,
                lead_time_days=5,
                lead_time_std=1.0,
                moq=10,
                pack_size=6,
                abc_class="A",
                xyz_class="X",
                service_level_pct=95.0,
                is_active=bool(it.get("is_active", True)),
            )
            db.add(prod)
            db.flush()
        else:
            if it.get("name"):
                prod.name = str(it["name"])
            if it.get("category_name"):
                prod.category_name = str(it["category_name"])
            if unit_price > 0:
                prod.default_unit_price = unit_price
            if unit_cost >= 0:
                prod.default_unit_cost = unit_cost

        closing_stock = int(it.get("stock_qty", 0))
        qty_in_delta = int(it.get("qty_in_delta", 0))
        qty_out_delta = int(it.get("qty_out_delta", 0))
        inv_row = db.scalar(
            select(FactInventoryDaily).where(
                FactInventoryDaily.date == today,
                FactInventoryDaily.location_id == store.id,
                FactInventoryDaily.product_id == prod.id,
                FactInventoryDaily.source_kind == src,
            )
        )
        if not inv_row:
            inv_row = FactInventoryDaily(
                date=today,
                location_id=store.id,
                product_id=prod.id,
                source_kind=src,
                opening_stock=max(0, closing_stock - qty_in_delta + qty_out_delta),
                quantity_in=max(0, qty_in_delta),
                quantity_out=max(0, qty_out_delta),
                closing_stock=max(0, closing_stock),
                in_transit_qty=0,
                unit_cost=unit_cost,
                inventory_value=round(max(0, closing_stock) * unit_cost, 0),
                expiring_soon_qty=0,
            )
            db.add(inv_row)
        else:
            inv_row.quantity_in = max(0, inv_row.quantity_in + qty_in_delta)
            inv_row.quantity_out = max(0, inv_row.quantity_out + qty_out_delta)
            inv_row.closing_stock = max(0, closing_stock)
            inv_row.unit_cost = unit_cost
            inv_row.inventory_value = round(max(0, closing_stock) * unit_cost, 0)

        if event_type == "sale":
            qty_sold = int(it.get("quantity_sold", 0))
            gross_rev = float(it.get("gross_revenue", 0))
            disc = float(it.get("discount_amount", 0))
            net_rev = float(it.get("net_revenue", 0))
            cogs_val = float(it.get("cogs", 0))
            ret_qty = int(it.get("return_quantity", 0))
            ord_delta = int(it.get("orders_delta", 1))

            sale_row = db.scalar(
                select(FactSalesDaily).where(
                    FactSalesDaily.date == today,
                    FactSalesDaily.location_id == store.id,
                    FactSalesDaily.product_id == prod.id,
                    FactSalesDaily.source_kind == src,
                )
            )
            if not sale_row:
                db.add(
                    FactSalesDaily(
                        date=today,
                        location_id=store.id,
                        product_id=prod.id,
                        source_kind=src,
                        orders_count=max(0, ord_delta),
                        quantity_sold=max(0, qty_sold),
                        gross_revenue=max(0.0, gross_rev),
                        discount_amount=max(0.0, disc),
                        net_revenue=max(0.0, net_rev),
                        cogs=max(0.0, cogs_val),
                        return_quantity=max(0, ret_qty),
                    )
                )
            else:
                sale_row.orders_count = max(0, sale_row.orders_count + ord_delta)
                sale_row.quantity_sold = max(0, sale_row.quantity_sold + qty_sold)
                sale_row.gross_revenue = max(0.0, sale_row.gross_revenue + gross_rev)
                sale_row.discount_amount = max(0.0, sale_row.discount_amount + disc)
                sale_row.net_revenue = max(0.0, sale_row.net_revenue + net_rev)
                sale_row.cogs = max(0.0, sale_row.cogs + cogs_val)
                sale_row.return_quantity = max(0, sale_row.return_quantity + ret_qty)
        elif event_type == "return":
            # v0.74 FR-08 & FR-22: Track returns separately without mutating completed quantity_sold
            ret_qty = int(it.get("return_quantity", 0))
            if ret_qty > 0:
                sale_row = db.scalar(
                    select(FactSalesDaily).where(
                        FactSalesDaily.date == today,
                        FactSalesDaily.location_id == store.id,
                        FactSalesDaily.product_id == prod.id,
                        FactSalesDaily.source_kind == src,
                    )
                )
                if not sale_row:
                    db.add(
                        FactSalesDaily(
                            date=today,
                            location_id=store.id,
                            product_id=prod.id,
                            source_kind=src,
                            orders_count=0,
                            quantity_sold=0,
                            gross_revenue=0.0,
                            discount_amount=0.0,
                            net_revenue=0.0,
                            cogs=0.0,
                            return_quantity=ret_qty,
                        )
                    )
                else:
                    sale_row.return_quantity = max(0, sale_row.return_quantity + ret_qty)

        synced_count += 1

    db.commit()
    return {"status": "ok", "store_code": store.code, "synced_items": synced_count}


@router.get("/session/")
def get_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: AppUser | None = Depends(get_optional_user),
) -> dict[str, Any]:
    csrf = request.cookies.get(CSRF_COOKIE) or secrets.token_hex(16)
    response.set_cookie(CSRF_COOKIE, csrf, max_age=SESSION_TTL_SECONDS, httponly=False, secure=request.url.scheme == "https", samesite="lax")
    response.headers["Cache-Control"] = "no-store"
    return build_session_payload(db, user, csrf)


@router.post("/login/")
async def login(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    body = await request.json()
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    portal = str(body.get("portal") or "").strip().lower()

    ident = username.lower()
    import re
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", ident):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vui lòng đăng nhập bằng email hợp lệ.",
        )
    user = db.scalar(select(AppUser).where(func.lower(AppUser.email) == ident))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không hợp lệ.",
        )
    if user.role == SIARole.ADMIN:
        if portal not in ("", "auto", "system_admin"):
            raise HTTPException(status_code=403, detail="Vui lòng đăng nhập ở mục Quản trị hệ thống.")
    elif user.role in (SIARole.MANAGER, SIARole.STORE_MANAGER):
        if portal not in ("auto", "owner", "store_manager"):
            raise HTTPException(status_code=403, detail="Vui lòng đăng nhập ở mục Chủ cửa hàng.")
        if not permitted_stores_for_user(db, user):
            raise HTTPException(status_code=403, detail="Chưa có cửa hàng đang hoạt động được cấp quyền. Vui lòng liên hệ quản trị viên.")
    else:
        raise HTTPException(status_code=403, detail="Vui lòng vào trang bán hàng và chọn Nhân viên để đăng nhập.")

    sess_tok = create_signed_session_token(user.id, user.username, user.role, db, request)
    csrf = secrets.token_hex(16)
    response.set_cookie(
        SESSION_COOKIE,
        sess_tok,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=SESSION_TTL_SECONDS,
        httponly=False,
        secure=request.url.scheme == "https",
        samesite="lax",
    )
    db.add(
        ActivityLog(
            actor=user.username,
            action_type="LOGIN",
            target_summary=user.username,
            detail=f"Đăng nhập thành công với vai trò {SIARole.LABELS.get(user.role, user.role)}",
        )
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return build_session_payload(db, user, csrf)


@router.post("/logout/")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: AppUser | None = Depends(get_optional_user),
) -> dict[str, Any]:
    if user:
        db.execute(delete(LoginSession).where(LoginSession.id == request.state.session_id))
        db.add(
            ActivityLog(
                actor=user.username,
                action_type="LOGOUT",
                target_summary=user.username,
                detail="Đăng xuất khỏi hệ thống",
            )
        )
        db.commit()
    csrf = secrets.token_hex(16)
    response.delete_cookie(SESSION_COOKIE)
    response.set_cookie(CSRF_COOKIE, csrf, max_age=SESSION_TTL_SECONDS, httponly=False, secure=request.url.scheme == "https", samesite="lax")
    response.headers["Cache-Control"] = "no-store"
    return build_session_payload(db, None, csrf)


@router.post("/forgot-password/")
async def request_password_reset_otp(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    body = await request.json()
    email_input = str(body.get("email") or "").strip().lower()

    if not email_input or "@" not in email_input:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email của bạn không chính xác.",
        )

    matched_user = db.scalar(
        select(AppUser).where(
            func.lower(AppUser.email) == email_input,
            AppUser.is_active.is_(True),
        )
    )
    if matched_user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email của bạn không chính xác.",
        )

    otp_code = f"{secrets.randbelow(900000) + 100000}"

    try:
        send_password_reset_otp_email(
            db,
            to_email=matched_user.email,
            full_name=matched_user.full_name,
            username=matched_user.username,
            otp_code=otp_code,
        )
    except EmailDeliveryError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    db.execute(
        update(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == matched_user.id,
            PasswordResetOTP.purpose == "PASSWORD_RESET",
            PasswordResetOTP.used.is_(False),
        )
        .values(used=True)
    )
    db.add(
        PasswordResetOTP(
            user_id=matched_user.id,
            email=matched_user.email.lower(),
            purpose="PASSWORD_RESET",
            otp_hash=hash_password(otp_code),
            expires_at=utc_now() + timedelta(minutes=10),
        )
    )
    db.add(
        ActivityLog(
            actor=matched_user.username,
            action_type="PASSWORD_RESET_REQUEST",
            target_summary=matched_user.email,
            detail=f"Đã gửi mã xác thực 6 số đặt lại mật khẩu tới {matched_user.email}",
        )
    )
    db.commit()

    return {
        "status": "OK",
        "email": matched_user.email,
        "message": f"Đã gửi mã xác thực 6 chữ số tới email {matched_user.email}. Vui lòng mở ứng dụng email để kiểm tra hộp thư đến.",
    }


@router.post("/reset-password/")
async def verify_otp_and_reset_password(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    body = await request.json()
    email_input = str(body.get("email") or "").strip().lower()
    otp_input = str(body.get("otp_code") or "").strip()
    new_pwd = str(body.get("new_password") or "")
    confirm_pwd = str(body.get("confirm_password") or "")

    matched_user = db.scalar(
        select(AppUser).where(
            func.lower(AppUser.email) == email_input,
            AppUser.is_active.is_(True),
        )
    )
    if matched_user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email của bạn không chính xác.",
        )

    if len(otp_input) != 6 or not otp_input.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã xác thực phải gồm đúng 6 chữ số.",
        )

    otp_row = db.scalar(
        select(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == matched_user.id,
            PasswordResetOTP.purpose == "PASSWORD_RESET",
            PasswordResetOTP.used.is_(False),
        )
        .order_by(desc(PasswordResetOTP.created_at))
        .limit(1)
    )
    now_utc = utc_now()
    if otp_row is None or _as_utc(otp_row.expires_at) < now_utc or otp_row.attempts >= 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã xác thực đã hết hạn hoặc không hợp lệ. Vui lòng yêu cầu gửi lại mã mới.",
        )

    if not verify_password(otp_input, otp_row.otp_hash):
        otp_row.attempts += 1
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã xác thực 6 chữ số không chính xác.",
        )

    if len(new_pwd) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới phải có ít nhất 8 ký tự.",
        )
    if new_pwd != confirm_pwd:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu xác nhận không khớp.",
        )

    matched_user.password_hash = hash_password(new_pwd)
    db.execute(delete(LoginSession).where(LoginSession.user_id == matched_user.id))
    otp_row.used = True
    db.add(
        ActivityLog(
            actor=matched_user.username,
            action_type="CHANGE_PASSWORD",
            target_summary=matched_user.username,
            detail="Đặt lại mật khẩu thành công qua mã xác thực Email 6 số",
        )
    )
    db.commit()
    _sync_account_to_pos(matched_user)
    return {
        "status": "OK",
        "username": matched_user.username,
        "message": "Đặt lại mật khẩu thành công. Bạn có thể đăng nhập bằng mật khẩu mới.",
    }


def _serialize_account(db: Session, user: AppUser) -> dict[str, Any]:
    caps = build_capabilities(db, user)
    recent_logs = list(
        db.scalars(
            select(ActivityLog)
            .where(ActivityLog.actor == user.username)
            .order_by(desc(ActivityLog.created_at), desc(ActivityLog.id))
            .limit(100)
        )
    )
    return {
        "profile": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name or user.username,
            "email": user.email,
            "phone": user.phone,
            "department": user.department,
            "role": user.role,
            "role_label": SIARole.LABELS.get(user.role, user.role),
            "is_active": user.is_active,
            "created_at": format_vn_dt(user.created_at),
            "receive_low_stock_alert": user.receive_low_stock_alert,
            "receive_anomaly_alert": user.receive_anomaly_alert,
        },
        "permissions": [
            {
                "label": "Xem doanh thu, giá vốn & biên lợi nhuận gộp",
                "granted": not caps["hide_cost_profit"],
            },
            {
                "label": "Xem dự báo nhu cầu 8 tuần & phân nhóm ABC/XYZ",
                "granted": bool(caps["can_view_forecast"]),
            },
            {
                "label": "Điều chỉnh dự báo & lập đề xuất đặt hàng NCC",
                "granted": bool(caps["can_edit_proposals"]),
            },
            {
                "label": "Phê duyệt hoặc từ chối đề xuất đặt hàng",
                "granted": bool(caps["can_approve_proposals"]),
            },
            {
                "label": "Tra cứu số liệu bằng ngôn ngữ tự nhiên",
                "granted": bool(caps["can_use_assistant"]),
            },
            {
                "label": "Quản trị người dùng, tham số & tích hợp dữ liệu",
                "granted": bool(caps["can_manage_system"]),
            },
        ],
        "recent_activities": [
            {
                "id": lg.id,
                "action_type": lg.action_type,
                "target_summary": lg.target_summary,
                "detail": lg.detail,
                "created_at": format_vn_dt(lg.created_at),
            }
            for lg in recent_logs
        ],
    }


@router.get("/account/")
def get_my_account(
    request: Request, response: Response,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    sessions = db.scalars(select(LoginSession).where(LoginSession.user_id == user.id, LoginSession.expires > int(time.time())).order_by(desc(LoginSession.created_at)))
    return {**_serialize_account(db, user), "sessions": [
        {"id": row.id, "current": row.id == request.state.session_id, "device": row.device,
         "address": row.address, "created_at": format_vn_dt(row.created_at)}
        for row in sessions]}


@router.post("/account/sessions/revoke/")
async def revoke_session(request: Request, db: Session = Depends(get_db), user: AppUser = Depends(require_user)):
    sid = str((await request.json()).get("id") or "")
    if sid == request.state.session_id:
        raise HTTPException(400, "Dùng nút Đăng xuất để kết thúc phiên hiện tại.")
    row = db.get(LoginSession, sid)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "Phiên đăng nhập không còn tồn tại.")
    db.delete(row)
    db.add(ActivityLog(actor=user.username, action_type="REVOKE_SESSION", target_summary=user.username, detail="Đăng xuất một thiết bị khác"))
    db.commit()
    return {"status": "OK"}


@router.post("/account/profile/")
async def update_my_profile(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    body = await request.json()
    full_name = str(body.get("full_name") or "").strip()[:140]
    phone = str(body.get("phone") or "").strip()[:40]
    department = str(body.get("department") or "").strip()[:140]

    if not full_name:
        raise HTTPException(status_code=400, detail="Họ và tên không được để trống.")

    user.full_name = full_name
    user.phone = phone
    user.department = department
    if "receive_low_stock_alert" in body:
        user.receive_low_stock_alert = bool(body["receive_low_stock_alert"])
    if "receive_anomaly_alert" in body:
        user.receive_anomaly_alert = bool(body["receive_anomaly_alert"])

    db.add(
        ActivityLog(
            actor=user.username,
            action_type="UPDATE_PROFILE",
            target_summary=user.username,
            detail=f"Cập nhật hồ sơ cá nhân ({full_name})",
        )
    )
    db.commit()
    db.refresh(user)
    return {"status": "OK", **_serialize_account(db, user)}


@router.post("/account/email-change/request-otp/")
def request_email_change_otp(
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    old_email = (user.email or "").strip()
    if not old_email or "@" not in old_email:
        raise HTTPException(
            status_code=400,
            detail="Tài khoản chưa có email hiện tại hợp lệ. Vui lòng liên hệ Quản trị hệ thống.",
        )

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    try:
        send_email_change_otp_email(
            db,
            to_old_email=old_email,
            full_name=user.full_name,
            username=user.username,
            otp_code=otp_code,
        )
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.execute(
        update(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == user.id,
            PasswordResetOTP.purpose == "EMAIL_CHANGE",
            PasswordResetOTP.used.is_(False),
        )
        .values(used=True)
    )
    db.add(
        PasswordResetOTP(
            user_id=user.id,
            email=old_email.lower(),
            purpose="EMAIL_CHANGE",
            otp_hash=hash_password(otp_code),
            expires_at=utc_now() + timedelta(minutes=10),
        )
    )
    db.commit()
    return {
        "status": "OK",
        "old_email": old_email,
        "message": f"Đã gửi mã OTP 6 chữ số về hộp thư {old_email}. Vui lòng mở email để lấy mã xác nhận.",
    }


@router.post("/account/email-change/confirm/")
async def confirm_email_change(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    body = await request.json()
    otp_input = str(body.get("otp_code") or "").strip()
    new_email = str(body.get("new_email") or "").strip()[:160]

    if len(otp_input) != 6 or not otp_input.isdigit():
        raise HTTPException(status_code=400, detail="Mã OTP phải gồm đúng 6 chữ số.")
    if not new_email or "@" not in new_email:
        raise HTTPException(status_code=400, detail="Địa chỉ email mới không hợp lệ.")
    if new_email.lower() == (user.email or "").strip().lower():
        raise HTTPException(status_code=400, detail="Email mới trùng với email hiện tại của bạn.")

    dup = db.scalar(
        select(AppUser).where(
            func.lower(AppUser.email) == new_email.lower(),
            AppUser.id != user.id,
        )
    )
    if dup is not None:
        raise HTTPException(status_code=400, detail="Địa chỉ email mới này đã được sử dụng bởi tài khoản khác.")

    otp_row = db.scalar(
        select(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == user.id,
            PasswordResetOTP.purpose == "EMAIL_CHANGE",
            PasswordResetOTP.used.is_(False),
        )
        .order_by(desc(PasswordResetOTP.created_at))
        .limit(1)
    )
    if otp_row is None or _as_utc(otp_row.expires_at) < utc_now() or otp_row.attempts >= 5:
        raise HTTPException(
            status_code=400,
            detail="Mã OTP đã hết hạn hoặc không tồn tại. Vui lòng bấm gửi lại mã về email cũ.",
        )

    if not verify_password(otp_input, otp_row.otp_hash):
        otp_row.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Mã OTP xác thực từ email cũ không chính xác.")

    old_email = user.email
    user.email = new_email
    otp_row.used = True
    db.add(
        ActivityLog(
            actor=user.username,
            action_type="CHANGE_EMAIL",
            target_summary=new_email,
            detail=f"Đổi email xác thực từ {old_email} sang {new_email}",
        )
    )
    db.commit()
    db.refresh(user)
    return {
        "status": "OK",
        "message": f"Đã đổi địa chỉ email sang {new_email} thành công.",
        **_serialize_account(db, user),
    }


@router.post("/account/email-change/recovery-otp/")
async def request_email_recovery_otp(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    body = await request.json()
    current_pwd = str(body.get("current_password") or "")
    new_email = str(body.get("new_email") or "").strip()[:160]

    if not verify_password(current_pwd, user.password_hash):
        raise HTTPException(status_code=400, detail="Mật khẩu đăng nhập hiện tại không chính xác.")
    if not new_email or "@" not in new_email:
        raise HTTPException(status_code=400, detail="Địa chỉ email mới không hợp lệ.")
    if new_email.lower() == (user.email or "").strip().lower():
        raise HTTPException(status_code=400, detail="Email mới trùng với email hiện tại.")

    dup = db.scalar(
        select(AppUser).where(
            func.lower(AppUser.email) == new_email.lower(),
            AppUser.id != user.id,
        )
    )
    if dup is not None:
        raise HTTPException(status_code=400, detail="Địa chỉ email này đã được sử dụng bởi tài khoản khác.")

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    try:
        send_email_change_otp_email(
            db,
            to_old_email=new_email,
            full_name=user.full_name,
            username=user.username,
            otp_code=otp_code,
        )
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.execute(
        update(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == user.id,
            PasswordResetOTP.purpose == "EMAIL_RECOVERY",
            PasswordResetOTP.used.is_(False),
        )
        .values(used=True)
    )
    db.add(
        PasswordResetOTP(
            user_id=user.id,
            email=new_email.lower(),
            purpose="EMAIL_RECOVERY",
            otp_hash=hash_password(otp_code),
            expires_at=utc_now() + timedelta(minutes=10),
        )
    )
    db.commit()
    return {
        "status": "OK",
        "new_email": new_email,
        "message": f"Đã gửi mã OTP 6 chữ số tới hộp thư mới ({new_email}). Vui lòng nhập mã để hoàn tất khôi phục.",
    }


@router.post("/account/email-change/recovery-confirm/")
async def confirm_email_recovery(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    body = await request.json()
    otp_input = str(body.get("otp_code") or "").strip()
    new_email = str(body.get("new_email") or "").strip()[:160]

    if len(otp_input) != 6 or not otp_input.isdigit():
        raise HTTPException(status_code=400, detail="Mã OTP phải gồm đúng 6 chữ số.")

    otp_row = db.scalar(
        select(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == user.id,
            PasswordResetOTP.purpose == "EMAIL_RECOVERY",
            PasswordResetOTP.email == new_email.lower(),
            PasswordResetOTP.used.is_(False),
        )
        .order_by(desc(PasswordResetOTP.created_at))
        .limit(1)
    )
    if otp_row is None or _as_utc(otp_row.expires_at) < utc_now() or otp_row.attempts >= 5:
        raise HTTPException(
            status_code=400,
            detail="Mã OTP đã hết hạn hoặc không hợp lệ. Vui lòng gửi lại mã xác thực.",
        )

    if not verify_password(otp_input, otp_row.otp_hash):
        otp_row.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Mã OTP xác thực không chính xác.")

    old_email = user.email
    user.email = new_email
    otp_row.used = True
    db.add(
        ActivityLog(
            actor=user.username,
            action_type="CHANGE_EMAIL",
            target_summary=new_email,
            detail=f"Khôi phục & xác thực email mới từ {old_email} sang {new_email}",
        )
    )
    db.commit()
    db.refresh(user)
    return {
        "status": "OK",
        "message": f"Đã khôi phục và xác thực thành công địa chỉ email {new_email}.",
        **_serialize_account(db, user),
    }


@router.post("/account/email-change/recovery-otp/")
async def request_email_recovery_otp(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    """Fallback when the user lost access to or mistyped their previous email:
    requires current account password + sends a 6-digit OTP to the NEW email to prove ownership.
    """
    body = await request.json()
    current_pwd = str(body.get("current_password") or "")
    new_email = str(body.get("new_email") or "").strip()[:160]

    if not verify_password(current_pwd, user.password_hash):
        raise HTTPException(status_code=400, detail="Mật khẩu đăng nhập hiện tại không chính xác.")
    if not new_email or "@" not in new_email:
        raise HTTPException(status_code=400, detail="Địa chỉ email mới không hợp lệ.")
    if new_email.lower() == (user.email or "").strip().lower():
        raise HTTPException(status_code=400, detail="Email mới trùng với email hiện tại.")

    dup = db.scalar(
        select(AppUser).where(
            func.lower(AppUser.email) == new_email.lower(),
            AppUser.id != user.id,
        )
    )
    if dup is not None:
        raise HTTPException(status_code=400, detail="Địa chỉ email này đã được sử dụng bởi tài khoản khác.")

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    try:
        send_email_change_otp_email(
            db,
            to_old_email=new_email,
            full_name=user.full_name,
            username=user.username,
            otp_code=otp_code,
        )
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.execute(
        update(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == user.id,
            PasswordResetOTP.purpose == "EMAIL_RECOVERY",
            PasswordResetOTP.used.is_(False),
        )
        .values(used=True)
    )
    db.add(
        PasswordResetOTP(
            user_id=user.id,
            email=new_email.lower(),
            purpose="EMAIL_RECOVERY",
            otp_hash=hash_password(otp_code),
            expires_at=utc_now() + timedelta(minutes=10),
        )
    )
    db.commit()
    return {
        "status": "OK",
        "new_email": new_email,
        "message": f"Đã gửi mã OTP 6 chữ số tới hộp thư mới ({new_email}). Vui lòng nhập mã để hoàn tất khôi phục.",
    }


@router.post("/account/email-change/recovery-confirm/")
async def confirm_email_recovery(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    body = await request.json()
    otp_input = str(body.get("otp_code") or "").strip()
    new_email = str(body.get("new_email") or "").strip()[:160]

    if len(otp_input) != 6 or not otp_input.isdigit():
        raise HTTPException(status_code=400, detail="Mã OTP phải gồm đúng 6 chữ số.")

    otp_row = db.scalar(
        select(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == user.id,
            PasswordResetOTP.purpose == "EMAIL_RECOVERY",
            PasswordResetOTP.email == new_email.lower(),
            PasswordResetOTP.used.is_(False),
        )
        .order_by(desc(PasswordResetOTP.created_at))
        .limit(1)
    )
    if otp_row is None or _as_utc(otp_row.expires_at) < utc_now() or otp_row.attempts >= 5:
        raise HTTPException(
            status_code=400,
            detail="Mã OTP đã hết hạn hoặc không hợp lệ. Vui lòng gửi lại mã xác thực.",
        )

    if not verify_password(otp_input, otp_row.otp_hash):
        otp_row.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Mã OTP xác thực không chính xác.")

    old_email = user.email
    user.email = new_email
    otp_row.used = True
    db.add(
        ActivityLog(
            actor=user.username,
            action_type="CHANGE_EMAIL",
            target_summary=new_email,
            detail=f"Khôi phục & xác thực email mới từ {old_email} sang {new_email}",
        )
    )
    db.commit()
    db.refresh(user)
    return {
        "status": "OK",
        "message": f"Đã khôi phục và xác thực thành công địa chỉ email {new_email}.",
        **_serialize_account(db, user),
    }


@router.post("/account/password/")
async def change_my_password(
    request: Request,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_user),
) -> dict[str, Any]:
    body = await request.json()
    current_pwd = str(body.get("current_password") or "")
    new_pwd = str(body.get("new_password") or "")
    confirm_pwd = str(body.get("confirm_password") or "")

    if not verify_password(current_pwd, user.password_hash):
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không chính xác.")
    if len(new_pwd) < 8:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải có ít nhất 8 ký tự.")
    if new_pwd != confirm_pwd:
        raise HTTPException(status_code=400, detail="Mật khẩu xác nhận không khớp.")

    user.password_hash = hash_password(new_pwd)
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id, LoginSession.id != request.state.session_id))
    db.add(
        ActivityLog(
            actor=user.username,
            action_type="CHANGE_PASSWORD",
            target_summary=user.username,
            detail="Đổi mật khẩu đăng nhập thành công",
        )
    )
    db.commit()
    _sync_account_to_pos(user)
    return {"status": "OK", "message": "Đã cập nhật mật khẩu mới thành công."}
