"""Outbound webhooks: safe URL validation, HMAC signing, event dispatch and retrying delivery.

Events come from the append-only audit log, so every delivery can be traced to an audit entry and
no business endpoint needed to change. Each (webhook, audit event) pair is delivered at most once
successfully because of a unique constraint, and failures retry with growing delays.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import socket
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy import select

from app.core.config import settings
from app.models.entities import AuditEvent, Webhook, WebhookDelivery

logger = logging.getLogger("brandcourt.webhooks")

EVENT_TYPES = frozenset(
    {
        "review.completed",
        "content.submitted",
        "content.approved",
        "content.rejected",
        "content.reopened",
        "webhook.test",
    }
)
_WORKFLOW_ACTIONS = {
    "submit": "content.submitted",
    "approve": "content.approved",
    "reject": "content.rejected",
    "reopen": "content.reopened",
}
RETRY_DELAYS_MINUTES = (1, 5, 30, 120, 720)
MAX_ATTEMPTS = len(RETRY_DELAYS_MINUTES) + 1
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def event_for_audit(event_type: str, payload: dict) -> str | None:
    if event_type == "claim_court.analysis_completed":
        return "review.completed"
    if event_type == "content.workflow_changed":
        return _WORKFLOW_ACTIONS.get(str((payload or {}).get("action")))
    return None


def sign_payload(secret: str, timestamp: int, body: str) -> str:
    digest = hmac.new(secret.encode(), f"{timestamp}.{body}".encode(), hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified
    )


def validate_webhook_url(url: str, resolver=None) -> str:
    """Return the cleaned URL or raise ValueError. Blocks private networks (SSRF protection)."""
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"https", "http"} or not host:
        raise ValueError("Webhook URL must start with https:// and include a host name.")
    if parsed.username or parsed.password:
        raise ValueError("Webhook URL must not contain credentials.")
    dev_local = not settings.is_production and host in _LOCAL_HOSTS
    if parsed.scheme == "http" and not dev_local:
        raise ValueError("Webhook URL must use https.")
    if dev_local:
        return cleaned
    resolve = resolver or (lambda name: [info[4][0] for info in socket.getaddrinfo(name, None)])
    try:
        addresses = resolve(host)
    except OSError as exc:
        raise ValueError("Webhook host name could not be resolved.") from exc
    if not addresses or not all(_is_public(address) for address in addresses):
        raise ValueError("Webhook URL must point to a public internet address.")
    return cleaned


async def dispatch_pending_events(sessions=None) -> int:
    """Turn new audit events into delivery rows for every active webhook. Returns rows created."""
    from app.db.session import SessionLocal

    sessions = sessions or SessionLocal
    created = 0
    async with sessions() as db:
        hooks = (await db.scalars(select(Webhook).where(Webhook.is_active.is_(True)))).all()
        for hook in hooks:
            cursor = hook.last_event_at
            if cursor.tzinfo is None:
                cursor = cursor.replace(tzinfo=timezone.utc)
            events = (
                await db.scalars(
                    select(AuditEvent)
                    .where(AuditEvent.workspace_id == hook.workspace_id, AuditEvent.created_at >= cursor)
                    .order_by(AuditEvent.created_at)
                    .limit(500)
                )
            ).all()
            if not events:
                continue
            seen = set(
                (await db.scalars(select(WebhookDelivery.audit_event_id).where(WebhookDelivery.webhook_id == hook.id))).all()
            )
            wanted = set(hook.events or [])
            newest = cursor
            for event in events:
                stamp = event.created_at if event.created_at.tzinfo else event.created_at.replace(tzinfo=timezone.utc)
                newest = max(newest, stamp)
                name = event_for_audit(event.type, event.payload or {})
                if not name or name not in wanted or event.id in seen:
                    continue
                db.add(
                    WebhookDelivery(
                        workspace_id=hook.workspace_id,
                        webhook_id=hook.id,
                        audit_event_id=event.id,
                        event_type=name,
                        payload={
                            "id": event.id,
                            "type": name,
                            "created_at": stamp.isoformat(),
                            "workspace_id": hook.workspace_id,
                            "data": {k: v for k, v in (event.payload or {}).items() if k != "reason"},
                        },
                    )
                )
                created += 1
            hook.last_event_at = newest
        await db.commit()
    return created


async def deliver_due(sessions=None, *, transport=None, now: datetime | None = None, limit: int = 20) -> dict:
    """Send due deliveries. Never raises; failures are recorded on the delivery row."""
    import httpx
    from app.db.session import SessionLocal

    sessions = sessions or SessionLocal
    current = now or datetime.now(timezone.utc)
    sent = failed = retried = 0
    async with sessions() as db:
        due = (
            await db.scalars(
                select(WebhookDelivery)
                .where(WebhookDelivery.status == "pending", WebhookDelivery.next_attempt_at <= current)
                .order_by(WebhookDelivery.next_attempt_at)
                .limit(limit)
            )
        ).all()
        for delivery in due:
            hook = await db.get(Webhook, delivery.webhook_id)
            delivery.attempts += 1
            error: str | None = None
            if not hook or not hook.is_active:
                delivery.status = "failed"
                delivery.last_error = "Webhook was deleted or disabled."
                failed += 1
                continue
            try:
                await asyncio.to_thread(validate_webhook_url, hook.url)
                body = json.dumps(delivery.payload, separators=(",", ":"), sort_keys=True)
                timestamp = int(time.time())
                async with httpx.AsyncClient(timeout=10.0, transport=transport, follow_redirects=False) as client:
                    response = await client.post(
                        hook.url,
                        content=body,
                        headers={
                            "Content-Type": "application/json",
                            "User-Agent": "BrandCourt-Webhooks/1",
                            "X-BrandCourt-Event": delivery.event_type,
                            "X-BrandCourt-Delivery": delivery.id,
                            "X-BrandCourt-Signature": sign_payload(hook.secret, timestamp, body),
                        },
                    )
                if 200 <= response.status_code < 300:
                    delivery.status = "delivered"
                    delivery.delivered_at = current
                    delivery.last_error = None
                    sent += 1
                    continue
                error = f"Receiver answered HTTP {response.status_code}."
            except Exception as exc:  # noqa: BLE001
                error = f"{type(exc).__name__}: {str(exc)[:200]}"
            delivery.last_error = error
            if delivery.attempts >= MAX_ATTEMPTS:
                delivery.status = "failed"
                failed += 1
            else:
                delay = RETRY_DELAYS_MINUTES[delivery.attempts - 1]
                delivery.next_attempt_at = current + timedelta(minutes=delay)
                retried += 1
        await db.commit()
    return {"delivered": sent, "retrying": retried, "failed": failed}


async def run_webhook_cycle() -> None:
    created = await dispatch_pending_events()
    result = await deliver_due()
    if created or any(result.values()):
        logger.info("webhooks.cycle", extra={"queued": created, **result})
