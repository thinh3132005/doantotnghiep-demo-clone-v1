"""Real SMTP Email Delivery Service for 6-Digit Verification OTPs."""

from __future__ import annotations

from email.message import EmailMessage
from email.utils import formataddr
import smtplib
import ssl

from sqlalchemy.orm import Session

from ..config import SMTP_FROM_NAME, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER
from .seed_service import get_or_create_system_params


class EmailDeliveryError(RuntimeError):
    """Raised when SMTP is not configured or delivery to the mail server fails."""


def resolve_smtp_settings(db: Session) -> tuple[str, int, str, str]:
    params = get_or_create_system_params(db)
    host = (params.smtp_host or SMTP_HOST or "smtp.gmail.com").strip()
    port = int(params.smtp_port or SMTP_PORT or 587)
    user = (params.smtp_user or SMTP_USER).strip()
    raw_pwd = (params.smtp_password or SMTP_PASSWORD).strip()
    password = raw_pwd.replace(" ", "") if "gmail.com" in host.lower() else raw_pwd
    return host, port, user, password


def is_smtp_configured(db: Session) -> bool:
    _host, _port, user, password = resolve_smtp_settings(db)
    return bool(user and password)


def _deliver_email(
    db: Session,
    *,
    to_email: str,
    subject: str,
    plain_text: str,
    html_body: str,
) -> None:
    host, port, smtp_user, smtp_password = resolve_smtp_settings(db)
    if not smtp_user or not smtp_password:
        raise EmailDeliveryError(
            "Chưa cấu hình tài khoản gửi Email (SMTP). Vui lòng nhập Gmail và Mật khẩu ứng dụng (16 ký tự) trong tệp backend/.env hoặc tại mục Quản trị → Tham số Nghiệp vụ."
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((SMTP_FROM_NAME, smtp_user))
    msg["To"] = to_email
    msg.set_content(plain_text)
    msg.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailDeliveryError(
            "Xác thực máy chủ gửi Email thất bại. Với Gmail, vui lòng dùng Mật khẩu ứng dụng (App Password 16 ký tự) thay vì mật khẩu đăng nhập thường."
        ) from exc
    except Exception as exc:
        raise EmailDeliveryError(
            f"Không thể gửi email xác thực tới '{to_email}': {exc}"
        ) from exc


def send_password_reset_otp_email(
    db: Session,
    *,
    to_email: str,
    full_name: str,
    username: str,
    otp_code: str,
) -> None:
    display_name = full_name or username
    plain_text = (
        f"Xin chào {display_name},\n\n"
        f"Bạn vừa yêu cầu đặt lại mật khẩu cho tài khoản '{username}' trên hệ thống MartVi Insight.\n"
        f"Mã xác thực 6 chữ số của bạn là: {otp_code}\n\n"
        "Mã có hiệu lực trong vòng 10 phút. Nếu bạn không thực hiện yêu cầu này, vui lòng bỏ qua email này.\n"
    )
    html_body = f"""\
<!DOCTYPE html>
<html lang="vi">
  <body style="margin:0;padding:24px;background-color:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;padding:28px;">
      <div style="font-size:16px;font-weight:700;color:#4f46e5;margin-bottom:16px;">MartVi Insight · Xác thực tài khoản</div>
      <p style="margin:0 0 12px;font-size:14px;line-height:1.6;">Xin chào <strong>{display_name}</strong>,</p>
      <p style="margin:0 0 20px;font-size:14px;line-height:1.6;color:#334155;">
        Mã xác thực để đặt lại mật khẩu cho tài khoản <strong>{username}</strong> của bạn là:
      </p>
      <div style="text-align:center;background:#eef2ff;border:1px solid #c7d2fe;border-radius:10px;padding:16px;margin-bottom:20px;">
        <span style="font-family:monospace;font-size:28px;font-weight:700;letter-spacing:8px;color:#312e81;">{otp_code}</span>
      </div>
      <p style="margin:0;font-size:12px;line-height:1.6;color:#64748b;">
        Mã xác thực có hiệu lực trong <strong>10 phút</strong>. Vui lòng không chia sẻ mã này cho người khác.
      </p>
    </div>
  </body>
</html>
"""
    _deliver_email(
        db,
        to_email=to_email,
        subject=f"[MartVi Insight] Mã xác thực đặt lại mật khẩu: {otp_code}",
        plain_text=plain_text,
        html_body=html_body,
    )


def send_email_change_otp_email(
    db: Session,
    *,
    to_old_email: str,
    full_name: str,
    username: str,
    otp_code: str,
) -> None:
    display_name = full_name or username
    plain_text = (
        f"Xin chào {display_name},\n\n"
        f"Tài khoản '{username}' trên hệ thống MartVi Insight vừa yêu cầu đổi sang địa chỉ email mới.\n"
        f"Mã OTP xác thực (gửi về email hiện tại của bạn) là: {otp_code}\n\n"
        "Mã có hiệu lực trong 10 phút. Nếu không phải bạn thao tác, vui lòng đổi mật khẩu ngay để bảo vệ tài khoản.\n"
    )
    html_body = f"""\
<!DOCTYPE html>
<html lang="vi">
  <body style="margin:0;padding:24px;background-color:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;padding:28px;">
      <div style="font-size:16px;font-weight:700;color:#4f46e5;margin-bottom:16px;">MartVi Insight · Xác nhận đổi địa chỉ Email</div>
      <p style="margin:0 0 12px;font-size:14px;line-height:1.6;">Xin chào <strong>{display_name}</strong>,</p>
      <p style="margin:0 0 20px;font-size:14px;line-height:1.6;color:#334155;">
        Bạn vừa yêu cầu thay đổi địa chỉ email cho tài khoản <strong>{username}</strong>. Nhập mã OTP bên dưới để xác nhận bạn là chủ sở hữu email hiện tại:
      </p>
      <div style="text-align:center;background:#eef2ff;border:1px solid #c7d2fe;border-radius:10px;padding:16px;margin-bottom:20px;">
        <span style="font-family:monospace;font-size:28px;font-weight:700;letter-spacing:8px;color:#312e81;">{otp_code}</span>
      </div>
      <p style="margin:0;font-size:12px;line-height:1.6;color:#64748b;">
        Mã OTP có hiệu lực trong <strong>10 phút</strong>. Nếu bạn không thực hiện yêu cầu này, vui lòng không cung cấp mã cho bất kỳ ai.
      </p>
    </div>
  </body>
</html>
"""
    _deliver_email(
        db,
        to_email=to_old_email,
        subject=f"[MartVi Insight] Mã OTP xác nhận đổi Email: {otp_code}",
        plain_text=plain_text,
        html_body=html_body,
    )


def send_test_email(
    db: Session,
    *,
    to_email: str,
    actor_name: str,
) -> None:
    plain_text = (
        f"Xin chào {actor_name},\n\n"
        "Đây là email kiểm tra kết nối máy chủ SMTP từ trang Quản trị Hệ thống MartVi Insight.\n"
        "Nếu bạn nhận được email này, cấu hình gửi mã xác thực OTP 6 số đang hoạt động bình thường.\n"
    )
    html_body = f"""\
<!DOCTYPE html>
<html lang="vi">
  <body style="margin:0;padding:24px;background-color:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;padding:28px;">
      <div style="font-size:16px;font-weight:700;color:#4f46e5;margin-bottom:14px;">MartVi Insight · Kiểm tra cấu hình SMTP</div>
      <p style="margin:0 0 12px;font-size:14px;line-height:1.6;">Xin chào <strong>{actor_name}</strong>,</p>
      <p style="margin:0 0 12px;font-size:14px;line-height:1.6;color:#334155;">
        Kết nối máy chủ gửi Email (SMTP) của hệ thống <strong>MartVi Insight</strong> đã hoạt động ổn định.
      </p>
      <p style="margin:0;font-size:12px;line-height:1.6;color:#64748b;">
        Email này được gửi theo yêu cầu kiểm tra từ khu vực Quản trị Người dùng &amp; Tham số.
      </p>
    </div>
  </body>
</html>
"""
    _deliver_email(
        db,
        to_email=to_email,
        subject="[MartVi Insight] Kiểm tra kết nối gửi Email (SMTP) thành công",
        plain_text=plain_text,
        html_body=html_body,
    )
