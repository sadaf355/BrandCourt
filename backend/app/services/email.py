"""Transactional email with pluggable providers.

Providers: ``console`` (logs the message, the default for development and tests), ``resend``
(HTTPS API), ``smtp`` and ``disabled``. Sending never raises: failures are logged and reported
through the return value so a mail outage can never break a review or a background job.
"""
from __future__ import annotations

import asyncio
import html
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("brandcourt.email")


def _build_message(to: str, subject: str, text: str, html_body: str | None) -> EmailMessage:
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    if html_body:
        message.add_alternative(html_body, subtype="html")
    return message


def _send_smtp(message: EmailMessage) -> None:
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(message)


async def send_email(
    to: str,
    subject: str,
    text: str,
    html_body: str | None = None,
    *,
    transport=None,
) -> bool:
    provider = settings.email_provider
    if provider == "disabled":
        return False
    if provider == "console":
        logger.info("email.console", extra={"to": to, "subject": subject})
        return True
    try:
        if provider == "resend":
            import httpx

            payload = {"from": settings.email_from, "to": [to], "subject": subject, "text": text}
            if html_body:
                payload["html"] = html_body
            async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
                response = await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                    json=payload,
                )
                response.raise_for_status()
            return True
        if provider == "smtp":
            await asyncio.to_thread(_send_smtp, _build_message(to, subject, text, html_body))
            return True
    except Exception as exc:  # noqa: BLE001 - mail failure must never break the caller
        logger.warning("email.failed", extra={"to": to, "provider": provider, "error": type(exc).__name__})
        return False
    return False


def fact_expiry_digest(workspace_name: str, lines: list[tuple[str, str]]) -> tuple[str, str, str]:
    """Return (subject, text, html) for a digest of fact expiry notifications."""
    subject = f"BrandCourt: {len(lines)} approved fact update{'s' if len(lines) != 1 else ''} need attention"
    link = f"{settings.app_public_url.rstrip('/')}/app/brand/facts"
    text_lines = [f"Approved fact updates for {workspace_name}:", ""]
    text_lines += [f"- {title}: {body}" for title, body in lines]
    text_lines += ["", f"Review your facts: {link}"]
    items = "".join(f"<li><strong>{html.escape(t)}</strong><br>{html.escape(b)}</li>" for t, b in lines)
    html_body = (
        f"<p>Approved fact updates for {html.escape(workspace_name)}:</p><ul>{items}</ul>"
        f'<p><a href="{html.escape(link)}">Review your facts</a></p>'
    )
    return subject, "\n".join(text_lines), html_body
