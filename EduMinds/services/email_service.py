"""
EduMinds AI - Email Service
Handles password reset OTP email delivery via SMTP with development fallback.
"""
import smtplib
import logging
from email.mime.text import MIMEText
import config

logger = logging.getLogger(__name__)


def send_otp_email(to_email: str, otp_code: str) -> bool:
    """
    Sends a 6-digit OTP to the recipient email address.
    If SMTP parameters are not configured, prints the OTP to the dev console.
    """
    if not to_email or not otp_code:
        return False

    # ---------------------------------------------------------
    # Development Fallback: Log to server console if SMTP unconfigured
    # ---------------------------------------------------------
    if not config.SMTP_HOST or not config.SMTP_USERNAME or not config.SMTP_PASSWORD:
        print(f"\n[DEV ONLY OTP] Generated 6-digit OTP for '{to_email}': {otp_code}\n")
        logger.info(f"[Dev Fallback] Generated OTP for {to_email}")
        return True

    # ---------------------------------------------------------
    # Production Email Delivery via Standard Library SMTP
    # ---------------------------------------------------------
    subject = "EduMinds AI - Password Reset OTP"
    body = (
        f"Hello,\n\n"
        f"We received a request to reset your EduMinds AI password.\n\n"
        f"Your password reset OTP is:\n\n"
        f"{otp_code}\n\n"
        f"This OTP is valid for 5 minutes and can be used only once.\n\n"
        f"If you did not request a password reset, you can safely ignore this email.\n\n"
        f"Do not share this OTP with anyone.\n\n"
        f"Regards,\n"
        f"EduMinds AI Team"
    )

    sender = config.SMTP_SENDER or config.SMTP_USERNAME
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.sendmail(sender, [to_email], msg.as_string())
        logger.info(f"Successfully sent OTP email to {to_email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send OTP email to {to_email}: {e}")
        return False
