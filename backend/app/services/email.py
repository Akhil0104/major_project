"""Reusable SMTP email delivery service and HTML/plain-text security templates."""

from __future__ import annotations

import html
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage as StdEmailMessage
from email.utils import formatdate, make_msgid

from app.core.config import Settings

logger = logging.getLogger("bizmind.email")


class EmailDeliveryError(RuntimeError):
    """Raised when SMTP is not configured or email delivery fails."""


@dataclass(frozen=True)
class EmailPayload:
    to_email: str
    subject: str
    text_body: str
    html_body: str


def _wrap_html_template(title: str, intro: str, code: str | None, footer: str) -> str:
    safe_title = html.escape(title)
    safe_intro = html.escape(intro)
    safe_footer = html.escape(footer)
    code_block = ""
    if code is not None:
        safe_code = html.escape(code)
        code_block = (
            '<div style="margin:24px 0;padding:16px 24px;background:#f1f5f9;'
            'border:1px solid #cbd5e1;border-radius:12px;text-align:center;">'
            '<span style="font-family:ui-monospace,SFMono-Regular,Menlo,monospace;'
            'font-size:28px;font-weight:700;letter-spacing:6px;color:#0f172a;">'
            f"{safe_code}</span></div>"
        )

    return (
        '<!doctype html><html><body style="margin:0;padding:24px;background:#f8fafc;'
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
        'color:#0f172a;">'
        '<div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;'
        'border-radius:16px;padding:32px;">'
        '<p style="margin:0 0 8px;font-size:12px;font-weight:700;letter-spacing:0.12em;'
        'text-transform:uppercase;color:#1d4ed8;">BizMind Security</p>'
        '<h1 style="margin:0 0 12px;font-size:20px;font-weight:600;color:#0f172a;">'
        f"{safe_title}</h1>"
        f'<p style="margin:0;font-size:14px;line-height:1.6;color:#475569;">{safe_intro}</p>'
        f"{code_block}"
        '<p style="margin:16px 0 0;font-size:12px;line-height:1.5;color:#64748b;">'
        f"{safe_footer}</p>"
        "</div></body></html>"
    )


def build_email_verification_message(to_email: str, code: str, expiry_minutes: int) -> EmailPayload:
    subject = "Verify your BizMind email address"
    intro = (
        f"Use the one-time verification code below to confirm your BizMind email address. "
        f"This code expires in {expiry_minutes} minutes and can only be used once."
    )
    footer = "If you did not create or update a BizMind account, you can safely ignore this email."
    text_body = f"{subject}\n\n{intro}\n\nVerification code: {code}\n\n{footer}\n"
    html_body = _wrap_html_template(subject, intro, code, footer)
    return EmailPayload(
        to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
    )


def build_password_reset_message(to_email: str, code: str, expiry_minutes: int) -> EmailPayload:
    subject = "Reset your BizMind password"
    intro = (
        f"We received a request to reset your BizMind password. Enter the single-use code below "
        f"within {expiry_minutes} minutes to verify your email and choose a new password."
    )
    footer = "If you did not request a password reset, no changes were made to your account."
    text_body = f"{subject}\n\n{intro}\n\nReset code: {code}\n\n{footer}\n"
    html_body = _wrap_html_template(subject, intro, code, footer)
    return EmailPayload(
        to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
    )


def build_two_factor_login_message(to_email: str, code: str, expiry_minutes: int) -> EmailPayload:
    subject = "Your BizMind two-step verification code"
    intro = (
        f"Enter this single-use verification code to finish signing in to BizMind. "
        f"The code expires in {expiry_minutes} minutes."
    )
    footer = "If you did not attempt to sign in, change your password immediately."
    text_body = f"{subject}\n\n{intro}\n\nVerification code: {code}\n\n{footer}\n"
    html_body = _wrap_html_template(subject, intro, code, footer)
    return EmailPayload(
        to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
    )


def build_password_changed_notification(to_email: str) -> EmailPayload:
    subject = "Your BizMind password was changed"
    intro = (
        "Your BizMind account password was recently updated and all active sessions have been "
        "signed out for your protection."
    )
    footer = "If you did not make this change, reset your password immediately or contact support."
    text_body = f"{subject}\n\n{intro}\n\n{footer}\n"
    html_body = _wrap_html_template(subject, intro, None, footer)
    return EmailPayload(
        to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
    )


def deliver_email(settings: Settings, payload: EmailPayload) -> None:
    """Send an email over configured SMTP. Never logs OTPs, passwords, or secrets."""
    if not settings.is_smtp_configured or not settings.smtp_host or not settings.smtp_from:
        raise EmailDeliveryError("SMTP email delivery is not configured.")

    msg = StdEmailMessage()
    msg["Subject"] = payload.subject
    msg["From"] = settings.smtp_from
    msg["To"] = payload.to_email
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()
    msg.set_content(payload.text_body)
    msg.add_alternative(payload.html_body, subtype="html")

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            if settings.smtp_use_tls:
                client.starttls()
            if settings.smtp_username and settings.smtp_password is not None:
                client.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            client.send_message(msg)
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("SMTP delivery failed (%s)", type(exc).__name__)
        raise EmailDeliveryError("Email delivery failed.") from None
