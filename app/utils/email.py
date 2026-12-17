"""Email utility — sends password-reset and other transactional emails."""
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from flask import current_app


def send_email(to: str, subject: str, body_html: str) -> bool:
    """
    Send an HTML email via SMTP.
    Returns True on success, False on failure.
    """
    host = current_app.config.get("SMTP_HOST", "")
    port = current_app.config.get("SMTP_PORT", 587)
    user = current_app.config.get("SMTP_USER", "")
    password = current_app.config.get("SMTP_PASSWORD", "")
    sender = current_app.config.get("SMTP_FROM", "noreply@gowesan.com")

    if not host or not user or not password:
        current_app.logger.warning("SMTP not configured – cannot send email to %s", to)
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    try:
        ctx = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls(context=ctx)
            server.login(user, password)
            server.sendmail(sender, [to], msg.as_string())
        current_app.logger.info("Email sent to %s: %s", to, subject)
        return True
    except Exception as exc:
        current_app.logger.error("Failed to send email to %s: %s", to, exc)
        return False


def send_password_reset(email: str, reset_url: str) -> bool:
    """Send a password-reset link to the given email address."""
    subject = "Reset Password — Gowesan"
    body = f"""\
<html>
<body style="font-family:Arial,sans-serif;max-width:480px;margin:0 auto;padding:20px">
    <h2 style="color:#F97A17">Gowesan 🚴</h2>
    <p>Halo,</p>
    <p>Kami menerima permintaan reset password untuk akun Anda.</p>
    <p>Klik tombol di bawah untuk membuat password baru (link berlaku 1 jam):</p>
    <p style="margin:24px 0">
        <a href="{reset_url}" style="background:#F97A17;color:#fff;padding:12px 28px;border-radius:8px;text-decoration:none;font-weight:bold">Reset Password</a>
    </p>
    <p style="color:#666;font-size:13px">Jika Anda tidak meminta reset ini, abaikan email ini.</p>
    <hr style="border:0;border-top:1px solid #eee;margin:20px 0">
    <p style="color:#999;font-size:12px">Gowesan — Platform Komunitas Pesepeda Indonesia</p>
</body>
</html>"""
    return send_email(email, subject, body)
