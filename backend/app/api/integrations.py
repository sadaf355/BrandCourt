"""API keys, public check API, webhooks and document import."""
from __future__ import annotations

import asyncio
import hashlib
import secrets
from datetime import datetime, timezone
from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, select

from app.api.content import EDIT_ROLES, finding_view, item_view, revision_view, role_check
from app.api.demo_guard import forbid_in_demo
from app.api.deps import CurrentUser, DBSession, write_audit
from app.core.config import settings
from app.core.guideline_files import extract_guideline_text
from app.core.job_queue import enqueue_review_job
from app.core.rate_limit import enforce_analyze_rate_limit
from app.models.entities import (
    ApiKey,
    ClaimFinding,
    ContentItem,
    ContentRevision,
    FindingDecision,
    ReviewJob,
    User,
    Webhook,
    WebhookDelivery,
)
from app.services.claim_policy import decision_clears_approval_block, is_approval_blocker
from app.services.content_factory import create_content_with_revision
from app.services.webhooks import EVENT_TYPES, validate_webhook_url

router = APIRouter(tags=["integrations"])

CHANNEL_PATTERN = "^(website|instagram|facebook|linkedin|email|paid_ad|packaging|other)$"
KEY_PREFIX = "bc_live_"
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
DOCUMENT_SUFFIXES = {".pdf", ".docx", ".txt"}


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(403, "Only a guideline owner (admin) can manage integrations.")


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


# --------------------------------------------------------------------------- API keys
class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


def _key_view(key: ApiKey) -> dict:
    return {
        "id": key.id,
        "name": key.name,
        "prefix": key.prefix,
        "created_at": _iso(key.created_at),
        "last_used_at": _iso(key.last_used_at),
        "revoked_at": _iso(key.revoked_at),
    }


@router.post("/api-keys", status_code=201)
async def create_api_key(body: ApiKeyCreate, user: CurrentUser, db: DBSession):
    _require_admin(user)
    await forbid_in_demo(db, user, 'Creating API keys')
    secret = KEY_PREFIX + secrets.token_urlsafe(32)
    key = ApiKey(
        workspace_id=user.workspace_id,
        created_by=user.id,
        name=body.name.strip(),
        prefix=secret[:12],
        key_hash=_hash(secret),
    )
    db.add(key)
    await db.flush()
    await write_audit(db, user, "integration.api_key_created", {"api_key_id": key.id, "name": key.name})
    await db.commit()
    await db.refresh(key)
    # The full key is shown once. Only its hash is stored.
    return {**_key_view(key), "api_key": secret}


@router.get("/api-keys")
async def list_api_keys(user: CurrentUser, db: DBSession):
    _require_admin(user)
    rows = (
        await db.scalars(select(ApiKey).where(ApiKey.workspace_id == user.workspace_id).order_by(desc(ApiKey.created_at)))
    ).all()
    return [_key_view(row) for row in rows]


@router.delete("/api-keys/{key_id}")
async def revoke_api_key(key_id: str, user: CurrentUser, db: DBSession):
    _require_admin(user)
    key = await db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.workspace_id == user.workspace_id))
    if not key:
        raise HTTPException(404, "API key not found.")
    key.revoked_at = key.revoked_at or datetime.now(timezone.utc)
    await write_audit(db, user, "integration.api_key_revoked", {"api_key_id": key.id})
    await db.commit()
    return {"revoked": True}


async def get_api_key_user(request: Request, db: DBSession) -> tuple[ApiKey, User]:
    header = request.headers.get("x-api-key") or ""
    auth = request.headers.get("authorization") or ""
    if not header and auth.lower().startswith("bearer "):
        header = auth[7:].strip()
    if not header.startswith(KEY_PREFIX):
        raise HTTPException(401, "A valid BrandCourt API key is required.")
    key = await db.scalar(select(ApiKey).where(ApiKey.key_hash == _hash(header), ApiKey.revoked_at.is_(None)))
    owner = await db.get(User, key.created_by) if key else None
    if not key or not owner or not owner.is_active or owner.workspace_id != key.workspace_id:
        raise HTTPException(401, "A valid BrandCourt API key is required.")
    key.last_used_at = datetime.now(timezone.utc)
    return key, owner


ApiKeyPrincipal = Annotated[tuple[ApiKey, User], Depends(get_api_key_user)]


# --------------------------------------------------------------------------- public check API
class CheckRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    channel: str = Field(pattern=CHANNEL_PATTERN)
    caption: str = Field(default="", max_length=30000)
    alt_text: str = Field(default="", max_length=3000)
    campaign: str = Field(default="", max_length=200)
    is_ai_media: bool = False
    paid_gifted: bool = False


@router.post("/v1/check", status_code=202)
async def submit_check(body: CheckRequest, principal: ApiKeyPrincipal, db: DBSession):
    """Submit text for review before publishing. Poll GET /v1/check/{content_id} for the result."""
    key, owner = principal
    if not body.caption.strip():
        raise HTTPException(422, "caption must contain the text to check.")
    item, revision = await create_content_with_revision(
        db,
        owner,
        title=body.title,
        channel=body.channel,
        campaign=body.campaign,
        caption=body.caption,
        alt_text=body.alt_text,
        is_ai_media=body.is_ai_media,
        paid_gifted=body.paid_gifted,
        audit_extra={"via_api_key": key.id},
    )
    await enforce_analyze_rate_limit(db, owner)
    job = await enqueue_review_job(db, owner, item, revision)
    await write_audit(db, owner, "claim_court.analysis_queued", {"content_id": item.id, "revision_id": revision.id, "job_id": job.id, "via_api_key": key.id})
    await db.commit()
    return {
        "content_id": item.id,
        "job_id": job.id,
        "status": job.status,
        "status_url": f"{settings.api_prefix}/v1/check/{item.id}",
    }


async def _blocking_findings(db, workspace_id: str, item: ContentItem) -> list[ClaimFinding]:
    revision = await db.scalar(
        select(ContentRevision).where(
            ContentRevision.content_id == item.id,
            ContentRevision.workspace_id == workspace_id,
            ContentRevision.version == item.current_revision,
        )
    )
    if not revision:
        return []
    findings = (
        await db.scalars(
            select(ClaimFinding).where(
                ClaimFinding.content_id == item.id,
                ClaimFinding.workspace_id == workspace_id,
                ClaimFinding.revision_id == revision.id,
            )
        )
    ).all()
    blocking = []
    for finding in findings:
        if not is_approval_blocker(finding.verdict, finding.severity):
            continue
        latest = await db.scalar(
            select(FindingDecision)
            .where(FindingDecision.finding_id == finding.id, FindingDecision.workspace_id == workspace_id)
            .order_by(desc(FindingDecision.created_at))
        )
        if not latest or not decision_clears_approval_block(latest.action, finding.evidence or []):
            blocking.append(finding)
    return blocking


@router.get("/v1/check/{content_id}")
async def get_check(content_id: str, principal: ApiKeyPrincipal, db: DBSession):
    """Result of a check. Publish only when ``can_publish`` is true: a human manager has approved it."""
    _key, owner = principal
    item = await db.scalar(
        select(ContentItem).where(ContentItem.id == content_id, ContentItem.workspace_id == owner.workspace_id)
    )
    if not item:
        raise HTTPException(404, "Check not found.")
    job = await db.scalar(
        select(ReviewJob)
        .where(ReviewJob.content_id == item.id, ReviewJob.workspace_id == owner.workspace_id)
        .order_by(desc(ReviewJob.created_at))
    )
    blocking = await _blocking_findings(db, owner.workspace_id, item)
    analysed = bool(job and job.status == "completed")
    findings = []
    if analysed:
        rows = (
            await db.scalars(
                select(ClaimFinding).where(ClaimFinding.content_id == item.id, ClaimFinding.workspace_id == owner.workspace_id)
            )
        ).all()
        findings = [finding_view(row) for row in rows]
    await db.commit()  # records last_used_at
    return {
        "content_id": item.id,
        "title": item.title,
        "content_status": item.status,
        "analysis_status": job.status if job else "not_started",
        "analysis_error": job.error if job and job.status == "failed" else None,
        "blocking_findings": len(blocking) if analysed else None,
        "can_publish": item.status == "approved",
        "findings": findings,
    }


# --------------------------------------------------------------------------- webhooks
class WebhookCreate(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    events: list[str] = Field(min_length=1)


def _webhook_view(hook: Webhook) -> dict:
    return {
        "id": hook.id,
        "url": hook.url,
        "events": list(hook.events or []),
        "is_active": hook.is_active,
        "created_at": _iso(hook.created_at),
    }


@router.get("/webhooks/events")
async def list_webhook_events(user: CurrentUser):
    _require_admin(user)
    return sorted(EVENT_TYPES - {"webhook.test"})


@router.post("/webhooks", status_code=201)
async def create_webhook(body: WebhookCreate, user: CurrentUser, db: DBSession):
    _require_admin(user)
    await forbid_in_demo(db, user, 'Adding webhooks')
    unknown = [event for event in body.events if event not in EVENT_TYPES or event == "webhook.test"]
    if unknown:
        raise HTTPException(422, f"Unsupported event types: {', '.join(unknown)}")
    try:
        url = await asyncio.to_thread(validate_webhook_url, body.url)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    secret = "whsec_" + secrets.token_urlsafe(32)
    hook = Webhook(
        workspace_id=user.workspace_id,
        created_by=user.id,
        url=url,
        secret=secret,
        events=sorted(set(body.events)),
    )
    db.add(hook)
    await db.flush()
    await write_audit(db, user, "integration.webhook_created", {"webhook_id": hook.id, "url": url})
    await db.commit()
    await db.refresh(hook)
    return {**_webhook_view(hook), "signing_secret": secret}


@router.get("/webhooks")
async def list_webhooks(user: CurrentUser, db: DBSession):
    _require_admin(user)
    rows = (
        await db.scalars(select(Webhook).where(Webhook.workspace_id == user.workspace_id).order_by(desc(Webhook.created_at)))
    ).all()
    return [_webhook_view(row) for row in rows]


@router.delete("/webhooks/{webhook_id}")
async def delete_webhook(webhook_id: str, user: CurrentUser, db: DBSession):
    _require_admin(user)
    hook = await db.scalar(select(Webhook).where(Webhook.id == webhook_id, Webhook.workspace_id == user.workspace_id))
    if not hook:
        raise HTTPException(404, "Webhook not found.")
    hook.is_active = False
    await write_audit(db, user, "integration.webhook_deleted", {"webhook_id": hook.id})
    await db.commit()
    return {"deleted": True}


@router.get("/webhooks/{webhook_id}/deliveries")
async def list_deliveries(webhook_id: str, user: CurrentUser, db: DBSession):
    _require_admin(user)
    hook = await db.scalar(select(Webhook).where(Webhook.id == webhook_id, Webhook.workspace_id == user.workspace_id))
    if not hook:
        raise HTTPException(404, "Webhook not found.")
    rows = (
        await db.scalars(
            select(WebhookDelivery)
            .where(WebhookDelivery.webhook_id == hook.id)
            .order_by(desc(WebhookDelivery.created_at))
            .limit(50)
        )
    ).all()
    return [
        {
            "id": row.id,
            "event_type": row.event_type,
            "status": row.status,
            "attempts": row.attempts,
            "last_error": row.last_error,
            "created_at": _iso(row.created_at),
            "delivered_at": _iso(row.delivered_at),
        }
        for row in rows
    ]


@router.post("/webhooks/{webhook_id}/test", status_code=202)
async def send_test_event(webhook_id: str, user: CurrentUser, db: DBSession):
    _require_admin(user)
    hook = await db.scalar(
        select(Webhook).where(Webhook.id == webhook_id, Webhook.workspace_id == user.workspace_id, Webhook.is_active.is_(True))
    )
    if not hook:
        raise HTTPException(404, "Webhook not found.")
    event_id = secrets.token_hex(16)
    db.add(
        WebhookDelivery(
            workspace_id=user.workspace_id,
            webhook_id=hook.id,
            audit_event_id=event_id,
            event_type="webhook.test",
            payload={
                "id": event_id,
                "type": "webhook.test",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "workspace_id": user.workspace_id,
                "data": {"message": "This is a test event from BrandCourt."},
            },
        )
    )
    await db.commit()
    return {"queued": True}


# --------------------------------------------------------------------------- document import
@router.post("/content/from-document", status_code=201)
async def create_content_from_document(
    user: CurrentUser,
    db: DBSession,
    file: UploadFile = File(...),
    title: str = Form(default=""),
    channel: str = Form(default="other"),
    campaign: str = Form(default=""),
):
    """Create a review item from the text of a PDF, Word (.docx) or text file."""
    role_check(user, EDIT_ROLES)
    import re

    if not re.match(CHANNEL_PATTERN, channel):
        raise HTTPException(422, "Unsupported channel.")
    name = PurePath(file.filename or "document").name
    suffix = PurePath(name).suffix.lower()
    if suffix not in DOCUMENT_SUFFIXES:
        raise HTTPException(422, "Upload a .pdf, .docx or .txt file.")
    raw = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "The document is larger than 2 MB.")
    try:
        text = (await asyncio.to_thread(extract_guideline_text, suffix, raw)).strip()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not text:
        raise HTTPException(422, "No readable text was found in this document. Scanned PDFs need OCR and are not supported here.")
    if len(text) > 30000:
        raise HTTPException(422, "The document has more than 30,000 characters. Split it into smaller pieces.")
    item, revision = await create_content_with_revision(
        db,
        user,
        title=(title.strip() or PurePath(name).stem)[:200] or "Imported document",
        channel=channel,
        campaign=campaign[:200],
        caption=text,
        audit_extra={"source_file": name[:200]},
    )
    await db.commit()
    await db.refresh(item)
    return {**item_view(item), "revision": revision_view(revision), "characters": len(text)}
