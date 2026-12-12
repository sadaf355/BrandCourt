"""Team management: invitations, password reset, member deactivation, comment resolving, data export."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update

from app.api.auth import _new_refresh_token, _set_refresh_cookie, token_view, user_view
from app.api.demo_guard import forbid_in_demo
from app.api.deps import CurrentUser, DBSession, write_audit
from app.core.config import settings
from app.core.security import hash_password
from app.models.entities import (
    AuditEvent,
    BrandAsset,
    ClaimFinding,
    ContentItem,
    ContentRevision,
    Fact,
    FindingDecision,
    Invitation,
    Notification,
    PasswordResetToken,
    Precedent,
    RefreshToken,
    ReviewComment,
    Rule,
    User,
    Workspace,
)
from app.services.email import send_email

router = APIRouter(tags=["team"])

INVITE_DAYS = 7
RESET_MINUTES = 60
ROLE_PATTERN = "^(creator|reviewer|manager|admin)$"
COMMENT_ROLES = {"creator", "reviewer", "manager", "admin"}
_MENTION = re.compile(r"(?<![\w.])@([A-Za-z0-9._-]{2,64})")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(403, "Only a guideline owner (admin) can manage the team.")


def _invitation_view(invite: Invitation, *, invite_url: str | None = None) -> dict:
    view = {
        "id": invite.id,
        "email": invite.email,
        "role": invite.role,
        "expires_at": _aware(invite.expires_at).isoformat(),
        "created_at": _aware(invite.created_at).isoformat(),
        "status": _invitation_status(invite),
    }
    if invite_url:
        view["invite_url"] = invite_url
    return view


def _invitation_status(invite: Invitation) -> str:
    if invite.accepted_at:
        return "accepted"
    if invite.revoked_at:
        return "revoked"
    if _aware(invite.expires_at) <= datetime.now(timezone.utc):
        return "expired"
    return "pending"


# --------------------------------------------------------------------------- invitations
class InviteCreate(BaseModel):
    email: EmailStr
    role: str = Field(pattern=ROLE_PATTERN)


@router.post("/team/invitations", status_code=201)
async def create_invitation(body: InviteCreate, user: CurrentUser, db: DBSession):
    _require_admin(user)
    await forbid_in_demo(db, user, 'Inviting teammates')
    email = body.email.lower().strip()
    if await db.scalar(select(User.id).where(User.workspace_id == user.workspace_id, User.email == email)):
        raise HTTPException(409, "This email already belongs to a member of this workspace.")
    now = datetime.now(timezone.utc)
    pending = (
        await db.scalars(
            select(Invitation).where(
                Invitation.workspace_id == user.workspace_id,
                Invitation.email == email,
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
            )
        )
    ).all()
    for old in pending:
        old.revoked_at = now
    token = secrets.token_urlsafe(32)
    invite = Invitation(
        workspace_id=user.workspace_id,
        email=email,
        role=body.role,
        token_hash=_hash(token),
        invited_by=user.id,
        expires_at=now + timedelta(days=INVITE_DAYS),
    )
    db.add(invite)
    await db.flush()
    await write_audit(db, user, "workspace.invitation_created", {"invitation_id": invite.id, "role": body.role})
    workspace = await db.get(Workspace, user.workspace_id)
    await db.commit()
    await db.refresh(invite)
    link = f"{settings.app_public_url.rstrip('/')}/accept-invite?token={token}"
    workspace_name = workspace.name if workspace else "a BrandCourt workspace"
    await send_email(
        email,
        f"{user.full_name} invited you to {workspace_name} on BrandCourt",
        f"{user.full_name} invited you to join {workspace_name} as {body.role}.\n\nAccept the invitation: {link}\n\nThe link expires in {INVITE_DAYS} days.",
    )
    # With the console provider nothing is emailed, so the admin gets the link to share by hand.
    return _invitation_view(invite, invite_url=link if settings.email_provider == "console" else None)


@router.get("/team/invitations")
async def list_invitations(user: CurrentUser, db: DBSession):
    _require_admin(user)
    rows = (
        await db.scalars(
            select(Invitation).where(Invitation.workspace_id == user.workspace_id).order_by(Invitation.created_at.desc()).limit(100)
        )
    ).all()
    return [_invitation_view(row) for row in rows]


@router.delete("/team/invitations/{invitation_id}")
async def revoke_invitation(invitation_id: str, user: CurrentUser, db: DBSession):
    _require_admin(user)
    invite = await db.scalar(
        select(Invitation).where(Invitation.id == invitation_id, Invitation.workspace_id == user.workspace_id)
    )
    if not invite:
        raise HTTPException(404, "Invitation not found.")
    if invite.accepted_at:
        raise HTTPException(409, "This invitation was already accepted.")
    invite.revoked_at = invite.revoked_at or datetime.now(timezone.utc)
    await write_audit(db, user, "workspace.invitation_revoked", {"invitation_id": invite.id})
    await db.commit()
    return {"revoked": True}


async def _valid_invitation(db, token: str) -> Invitation:
    invite = await db.scalar(select(Invitation).where(Invitation.token_hash == _hash(token)))
    if not invite or _invitation_status(invite) != "pending":
        raise HTTPException(404, "This invitation is invalid, expired or already used.")
    return invite


@router.get("/auth/invitation")
async def preview_invitation(token: str, db: DBSession):
    invite = await _valid_invitation(db, token)
    workspace = await db.get(Workspace, invite.workspace_id)
    return {"email": invite.email, "role": invite.role, "workspace_name": workspace.name if workspace else ""}


class AcceptInvite(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)


@router.post("/auth/accept-invite", status_code=201)
async def accept_invitation(body: AcceptInvite, response: Response, db: DBSession):
    invite = await _valid_invitation(db, body.token)
    if await db.scalar(select(User.id).where(User.workspace_id == invite.workspace_id, User.email == invite.email)):
        raise HTTPException(409, "This email already belongs to a member of this workspace.")
    member = User(
        workspace_id=invite.workspace_id,
        email=invite.email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role=invite.role,
    )
    db.add(member)
    await db.flush()
    invite.accepted_at = datetime.now(timezone.utc)
    db.add(AuditEvent(workspace_id=member.workspace_id, actor_id=member.id, type="workspace.invitation_accepted", payload={"invitation_id": invite.id, "role": member.role}))
    refresh_token, refresh_record = _new_refresh_token(member)
    db.add(refresh_record)
    await db.commit()
    await db.refresh(member)
    _set_refresh_cookie(response, refresh_token)
    return token_view(member, refresh_token)


# --------------------------------------------------------------------------- password reset
class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/auth/forgot-password", status_code=202)
async def forgot_password(body: ForgotPassword, db: DBSession):
    """Always answers the same way so the endpoint cannot be used to discover accounts."""
    email = body.email.lower().strip()
    users = (await db.scalars(select(User).where(User.email == email, User.is_active.is_(True)))).all()
    now = datetime.now(timezone.utc)
    outgoing: list[tuple[str, str]] = []
    for member in users:
        workspace = await db.get(Workspace, member.workspace_id)
        if workspace and dict(workspace.settings or {}).get("is_demo"):
            continue  # the shared public demo accounts must not be reset by strangers
        await db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == member.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(user_id=member.id, token_hash=_hash(token), expires_at=now + timedelta(minutes=RESET_MINUTES))
        )
        outgoing.append((workspace.name if workspace else "BrandCourt", token))
    await db.commit()
    for workspace_name, token in outgoing:
        link = f"{settings.app_public_url.rstrip('/')}/reset-password?token={token}"
        await send_email(
            email,
            "Reset your BrandCourt password",
            f"Someone asked to reset the password for your {workspace_name} account.\n\nChoose a new password: {link}\n\nThe link works once and expires in {RESET_MINUTES} minutes. If this was not you, ignore this email.",
        )
    return {"status": "ok", "message": "If that email has an account, a reset link is on its way."}


@router.post("/auth/reset-password")
async def reset_password(body: ResetPassword, db: DBSession):
    now = datetime.now(timezone.utc)
    record = await db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash(body.token)))
    if not record or record.used_at is not None or _aware(record.expires_at) <= now:
        raise HTTPException(400, "This reset link is invalid or has expired.")
    member = await db.get(User, record.user_id)
    if not member or not member.is_active:
        raise HTTPException(400, "This reset link is invalid or has expired.")
    member.password_hash = hash_password(body.new_password)
    record.used_at = now
    await db.execute(
        update(RefreshToken).where(RefreshToken.user_id == member.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=now)
    )
    db.add(AuditEvent(workspace_id=member.workspace_id, actor_id=member.id, type="auth.password_reset", payload={}))
    await db.commit()
    return {"status": "ok"}


# --------------------------------------------------------------------------- member lifecycle
async def _active_admin_count(db, workspace_id: str) -> int:
    rows = (
        await db.scalars(select(User.id).where(User.workspace_id == workspace_id, User.role == "admin", User.is_active.is_(True)))
    ).all()
    return len(rows)


@router.post("/users/{user_id}/deactivate")
async def deactivate_member(user_id: str, user: CurrentUser, db: DBSession):
    _require_admin(user)
    await forbid_in_demo(db, user, 'Deactivating members')
    member = await db.scalar(select(User).where(User.id == user_id, User.workspace_id == user.workspace_id))
    if not member:
        raise HTTPException(404, "Member not found in this workspace.")
    if member.id == user.id:
        raise HTTPException(400, "You cannot deactivate your own account.")
    if member.role == "admin" and member.is_active and await _active_admin_count(db, user.workspace_id) <= 1:
        raise HTTPException(409, "A workspace must keep at least one active guideline owner.")
    member.is_active = False
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == member.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    await write_audit(db, user, "workspace.member_deactivated", {"member_id": member.id})
    await db.commit()
    await db.refresh(member)
    return user_view(member)


@router.post("/users/{user_id}/reactivate")
async def reactivate_member(user_id: str, user: CurrentUser, db: DBSession):
    _require_admin(user)
    await forbid_in_demo(db, user, 'Reactivating members')
    member = await db.scalar(select(User).where(User.id == user_id, User.workspace_id == user.workspace_id))
    if not member:
        raise HTTPException(404, "Member not found in this workspace.")
    member.is_active = True
    await write_audit(db, user, "workspace.member_reactivated", {"member_id": member.id})
    await db.commit()
    await db.refresh(member)
    return user_view(member)


# --------------------------------------------------------------------------- comments
async def notify_mentions(db, author: User, body: str, *, content_id: str, comment_id: str) -> int:
    """Create an in-app notification for each @name that matches a teammate's email prefix."""
    handles = {match.lower() for match in _MENTION.findall(body or "")}
    if not handles:
        return 0
    members = (
        await db.scalars(select(User).where(User.workspace_id == author.workspace_id, User.is_active.is_(True)))
    ).all()
    count = 0
    for member in members:
        if member.id == author.id or member.email.split("@")[0].lower() not in handles:
            continue
        db.add(
            Notification(
                workspace_id=author.workspace_id,
                user_id=member.id,
                type="comment_mention",
                title=f"{author.full_name} mentioned you in a comment",
                body=(body or "").strip()[:240],
                payload={"content_id": content_id, "comment_id": comment_id},
            )
        )
        count += 1
    return count


async def _set_comment_resolved(comment_id: str, resolved: bool, user: User, db) -> dict:
    if user.role not in COMMENT_ROLES:
        raise HTTPException(403, "Your workspace role does not permit this action.")
    comment = await db.scalar(
        select(ReviewComment).where(ReviewComment.id == comment_id, ReviewComment.workspace_id == user.workspace_id)
    )
    if not comment:
        raise HTTPException(404, "Comment not found.")
    comment.resolved = resolved
    await write_audit(
        db, user, "review.comment_resolved" if resolved else "review.comment_reopened",
        {"comment_id": comment.id, "content_id": comment.content_id},
    )
    await db.commit()
    return {"id": comment.id, "resolved": comment.resolved}


@router.post("/comments/{comment_id}/resolve")
async def resolve_comment(comment_id: str, user: CurrentUser, db: DBSession):
    return await _set_comment_resolved(comment_id, True, user, db)


@router.post("/comments/{comment_id}/reopen")
async def reopen_comment(comment_id: str, user: CurrentUser, db: DBSession):
    return await _set_comment_resolved(comment_id, False, user, db)


# --------------------------------------------------------------------------- data export
_EXPORT_SKIP = {"password_hash", "token_hash", "vector_json", "secret", "key_hash"}


def _row(obj) -> dict:
    return {
        column.name: getattr(obj, column.name)
        for column in obj.__table__.columns
        if column.name not in _EXPORT_SKIP
    }


@router.get("/workspace/export")
async def export_workspace(user: CurrentUser, db: DBSession):
    """Admin-only copy of the workspace's data as JSON (for portability and data-access requests)."""
    _require_admin(user)
    workspace = await db.get(Workspace, user.workspace_id)
    out: dict = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "workspace": _row(workspace) if workspace else {},
    }
    for key, model in (
        ("members", User),
        ("rules", Rule),
        ("facts", Fact),
        ("brand_assets", BrandAsset),
        ("content_items", ContentItem),
        ("content_revisions", ContentRevision),
        ("findings", ClaimFinding),
        ("finding_decisions", FindingDecision),
        ("comments", ReviewComment),
        ("precedents", Precedent),
    ):
        rows = (await db.scalars(select(model).where(model.workspace_id == user.workspace_id))).all()
        out[key] = [_row(row) for row in rows]
    audit = (
        await db.scalars(
            select(AuditEvent).where(AuditEvent.workspace_id == user.workspace_id).order_by(AuditEvent.created_at.desc()).limit(5000)
        )
    ).all()
    out["audit_events"] = [_row(row) for row in audit]
    await write_audit(db, user, "workspace.exported", {"counts": {k: len(v) for k, v in out.items() if isinstance(v, list)}})
    await db.commit()
    return out
