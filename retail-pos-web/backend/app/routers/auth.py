from uuid import uuid4
import json
import re
import secrets
from datetime import datetime, timedelta
from urllib import request as urllib_request
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.email_utils import send_otp_email
from app.models import PasswordResetOTP, RegistrationOTP, User
from app.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterOtpRequest,
    RegisterVerifyRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    is_store_owner,
    serialize_user_out,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _sync_account_to_sialite(user: User) -> None:
    if not settings.sialite_sync_url or not is_store_owner(user):
        return
    try:
        payload = json.dumps(
            {
                "username": user.username,
                "email": user.email or "",
                "full_name": user.full_name,
                "store_name": user.store_name or "",
                "phone": user.phone or "",
                "password_hash": user.password_hash,
            }
        ).encode("utf-8")
        req = urllib_request.Request(
            settings.sialite_sync_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "X-Sync-Secret": settings.sialite_sync_secret,
            },
            method="POST",
        )
        urllib_request.urlopen(req, timeout=3)
    except Exception:
        pass


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    ident = body.username.strip().lower()
    req_role = (body.login_role or "").strip().lower()

    if req_role == "staff":
        if not ident:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Vui lòng nhập tên đăng nhập hoặc email nhân viên",
            )
        user = db.scalar(
            select(User).where(
                or_(func.lower(User.username) == ident, func.lower(User.email) == ident)
            )
        )
        if not user or not verify_password(body.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Tên đăng nhập hoặc mật khẩu nhân viên không đúng",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài khoản nhân viên đã bị khóa, vui lòng liên hệ Chủ cửa hàng",
            )
        if is_store_owner(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài khoản này thuộc vai trò Chủ cửa hàng. Vui lòng chọn mục Chủ cửa hàng để đăng nhập.",
            )
        if user.parent_owner_id:
            parent = db.get(User, user.parent_owner_id)
            if not parent or not parent.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cửa hàng quản lý tài khoản nhân viên này hiện đang bị khóa",
                )
        token = create_access_token(user.id, user.username, user.role, user.session_key)
        return TokenResponse(
            access_token=token,
            user=UserOut.model_validate(serialize_user_out(db, user)),
        )

    if not ident.endswith("@gmail.com") or not EMAIL_RE.match(ident):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vui lòng đăng nhập bằng tài khoản Gmail (@gmail.com)",
        )
    user = db.scalar(select(User).where(func.lower(User.email) == ident))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email Gmail hoặc mật khẩu không đúng",
        )
    if not user.is_active:
        if ident == "alohapoker1992@gmail.com":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài khoản Quản trị hệ thống chỉ dùng để đăng nhập vào cổng Quản trị & Phân tích (5173), không được phép đăng nhập vào web bán hàng cửa hàng.",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản đã bị khóa, vui lòng liên hệ quản trị viên",
        )
    if req_role == "owner" and not is_store_owner(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản này thuộc vai trò Nhân viên. Vui lòng chọn mục Nhân viên để đăng nhập.",
        )
    token = create_access_token(user.id, user.username, user.role, user.session_key)
    return TokenResponse(
        access_token=token,
        user=UserOut.model_validate(serialize_user_out(db, user)),
    )


@router.post("/register/request-otp")
def register_request_otp(body: RegisterOtpRequest, db: Session = Depends(get_db)):
    uname = body.username.strip().lower()
    email = body.email.strip().lower()

    if not EMAIL_RE.match(email) or not email.endswith("@gmail.com"):
        raise HTTPException(status_code=400, detail="Vui lòng sử dụng địa chỉ Gmail (@gmail.com) để đăng ký")
    if db.scalar(select(User).where(func.lower(User.username) == uname)):
        raise HTTPException(status_code=400, detail="Tên đăng nhập đã tồn tại, vui lòng chọn tên khác")
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status_code=400, detail="Email này đã được đăng ký cho tài khoản khác")

    # Invalidate previous unused OTPs for this email
    old_otps = db.scalars(
        select(RegistrationOTP).where(RegistrationOTP.email == email, RegistrationOTP.is_used.is_(False))
    ).all()
    for o in old_otps:
        o.is_used = True

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        RegistrationOTP(
            email=email,
            username=uname,
            otp_code=otp_code,
            expires_at=datetime.now() + timedelta(minutes=10),
            is_used=False,
        )
    )
    db.commit()

    email_sent = send_otp_email(email, body.full_name.strip(), otp_code, purpose="REGISTER")
    if not email_sent:
        raise HTTPException(
            status_code=503,
            detail="Không thể gửi email xác thực OTP lúc này. Vui lòng kiểm tra cấu hình SMTP hoặc thử lại sau.",
        )
    return {
        "message": f"Đã gửi mã xác thực OTP 6 số tới email {email}. Vui lòng kiểm tra hộp thư (kể cả mục Thư rác/Spam) trong vòng 10 phút.",
        "email_sent": True,
    }


@router.post("/register/verify", response_model=TokenResponse, status_code=201)
def register_verify_and_create(body: RegisterVerifyRequest, db: Session = Depends(get_db)):
    uname = body.username.strip().lower()
    email = body.email.strip().lower()

    if db.scalar(select(User).where(func.lower(User.username) == uname)):
        raise HTTPException(status_code=400, detail="Tên đăng nhập đã tồn tại")
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status_code=400, detail="Email đã được sử dụng")

    otp = db.scalar(
        select(RegistrationOTP)
        .where(
            RegistrationOTP.email == email,
            RegistrationOTP.username == uname,
            RegistrationOTP.otp_code == body.otp_code.strip(),
            RegistrationOTP.is_used.is_(False),
        )
        .order_by(RegistrationOTP.id.desc())
    )
    if not otp:
        raise HTTPException(status_code=400, detail="Mã OTP không đúng hoặc đã được sử dụng")
    if otp.expires_at < datetime.now():
        raise HTTPException(status_code=400, detail="Mã OTP đã hết hạn, vui lòng gửi lại mã mới")

    user = User(
        username=uname,
        full_name=body.full_name.strip(),
        store_name=body.store_name.strip(),
        email=email,
        phone=body.phone.strip(),
        date_of_birth=body.date_of_birth.strip(),
        gender=body.gender.strip(),
        address=body.address.strip(),
        id_number=body.id_number.strip(),
        password_hash=hash_password(body.password),
        role="ADMIN",
        is_active=True,
    )
    otp.is_used = True
    db.add(user)
    db.commit()
    db.refresh(user)
    _sync_account_to_sialite(user)
    token = create_access_token(user.id, user.username, user.role, user.session_key)
    return TokenResponse(access_token=token, user=UserOut.model_validate(serialize_user_out(db, user)))


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)):
    ident = body.identifier.strip().lower()
    if not EMAIL_RE.match(ident) or not ident.endswith("@gmail.com"):
        raise HTTPException(status_code=400, detail="Vui lòng nhập địa chỉ Gmail (@gmail.com) đã đăng ký")
    user = db.scalar(select(User).where(func.lower(User.email) == ident))
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản với địa chỉ Gmail này")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tài khoản đang bị khóa, vui lòng liên hệ quản trị viên")

    prev_otps = db.scalars(
        select(PasswordResetOTP).where(PasswordResetOTP.user_id == user.id, PasswordResetOTP.is_used.is_(False))
    ).all()
    for p in prev_otps:
        p.is_used = True

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        PasswordResetOTP(
            user_id=user.id,
            otp_code=otp_code,
            expires_at=datetime.now() + timedelta(minutes=10),
            is_used=False,
        )
    )
    db.commit()

    if not user.email:
        raise HTTPException(status_code=400, detail="Tài khoản này chưa cập nhật địa chỉ email để nhận mã OTP")

    email_sent = send_otp_email(user.email, user.full_name, otp_code, purpose="RESET")
    if not email_sent:
        raise HTTPException(
            status_code=503,
            detail="Không thể gửi email khôi phục mật khẩu lúc này. Vui lòng thử lại sau.",
        )
    return {
        "message": f"Đã gửi mã OTP khôi phục mật khẩu tới email {user.email}. Vui lòng kiểm tra hộp thư (hiệu lực 10 phút).",
        "username": user.username,
        "email_sent": True,
    }


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)):
    ident = body.identifier.strip().lower()
    user = db.scalar(
        select(User).where(or_(func.lower(User.username) == ident, func.lower(User.email) == ident))
    )
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")

    otp = db.scalar(
        select(PasswordResetOTP)
        .where(
            PasswordResetOTP.user_id == user.id,
            PasswordResetOTP.otp_code == body.otp_code.strip(),
            PasswordResetOTP.is_used.is_(False),
        )
        .order_by(PasswordResetOTP.id.desc())
    )
    if not otp:
        raise HTTPException(status_code=400, detail="Mã OTP không đúng hoặc đã được sử dụng")
    if otp.expires_at < datetime.now():
        raise HTTPException(status_code=400, detail="Mã OTP đã hết hạn, vui lòng yêu cầu mã mới")

    user.password_hash = hash_password(body.new_password)
    user.session_key = uuid4().hex
    otp.is_used = True
    db.commit()
    _sync_account_to_sialite(user)
    return {"message": "Đặt lại mật khẩu thành công! Bạn có thể đăng nhập bằng mật khẩu mới."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return UserOut.model_validate(serialize_user_out(db, current_user))


@router.get("/store-info")
def get_store_info():
    return {
        "store_name": settings.store_name,
        "store_address": settings.store_address,
        "store_phone": settings.store_phone,
    }


@router.post("/sync-from-sialite")
async def sync_from_sialite(
    request: Request,
    db: Session = Depends(get_db),
):
    secret = request.headers.get("X-Sync-Secret", "")
    if not settings.sialite_sync_secret or secret != settings.sialite_sync_secret:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid sync secret")
    body = await request.json()
    username = str(body.get("username") or "").strip().lower()
    email = str(body.get("email") or "").strip().lower() or None
    password_hash = str(body.get("password_hash") or "").strip()
    full_name = str(body.get("full_name") or username).strip()
    phone = str(body.get("phone") or "").strip() or None
    if not username or not password_hash:
        raise HTTPException(status_code=400, detail="Missing username or password_hash")

    existing = db.scalar(
        select(User).where(
            or_(func.lower(User.username) == username, (func.lower(User.email) == email) if email else False)
        )
    )
    if existing:
        if not is_store_owner(existing) or not existing.is_active:
            raise HTTPException(409, "Không thể ghi đè nhân viên hoặc tài khoản đã khóa.")
        existing.password_hash = password_hash
        if full_name:
            existing.full_name = full_name
        if email:
            existing.email = email
        if phone:
            existing.phone = phone
    else:
        db.add(
            User(
                username=username,
                full_name=full_name,
                email=email,
                phone=phone,
                password_hash=password_hash,
                role="ADMIN",
                is_active=True,
            )
        )
    db.commit()
    return {"status": "synced", "username": username}


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không đúng")
    current_user.password_hash = hash_password(body.new_password)
    current_user.session_key = uuid4().hex
    db.commit()
    _sync_account_to_sialite(current_user)
    return {"message": "Đổi mật khẩu thành công"}
