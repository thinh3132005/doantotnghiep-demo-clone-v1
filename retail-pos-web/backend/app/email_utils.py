import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.config import settings


def send_otp_email(to_email: str, recipient_name: str, otp_code: str, purpose: str = "REGISTER") -> bool:
    """Send 6-digit OTP via SMTP if configured. Returns True if actually sent, False otherwise."""
    if not (settings.smtp_host and settings.smtp_user and settings.smtp_password and to_email):
        return False

    subject = (
        f"[{settings.smtp_from_name}] Mã OTP xác thực đăng ký tài khoản: {otp_code}"
        if purpose == "REGISTER"
        else f"[{settings.smtp_from_name}] Mã OTP khôi phục mật khẩu: {otp_code}"
    )
    action_text = "hoàn tất đăng ký tài khoản" if purpose == "REGISTER" else "đặt lại mật khẩu"

    html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px;">
      <h2 style="color: #0f766e; margin-top: 0;">{settings.smtp_from_name}</h2>
      <p>Xin chào <strong>{recipient_name}</strong>,</p>
      <p>Mã xác thực OTP để {action_text} của bạn là:</p>
      <div style="font-size: 28px; font-weight: bold; letter-spacing: 6px; text-align: center; padding: 14px; background: #f0fdfa; color: #0f766e; border-radius: 8px; margin: 16px 0;">
        {otp_code}
      </div>
      <p style="font-size: 13px; color: #64748b;">Mã có hiệu lực trong vòng <strong>10 phút</strong>. Vui lòng không chia sẻ mã này với bất kỳ ai.</p>
    </div>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_user}>"
    msg["To"] = to_email
    msg.attach(MIMEText(html, "html", "utf-8"))

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.sendmail(settings.smtp_user, [to_email], msg.as_string())
        return True
    except Exception:
        return False
