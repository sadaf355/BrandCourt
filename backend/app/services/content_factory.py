"""Create a content item with its first revision (shared by the web API, API keys and imports)."""
from __future__ import annotations

from app.api.deps import write_audit
from app.models.entities import ContentItem, ContentRevision, User
from app.services.text_intelligence import detect_language


async def create_content_with_revision(
    db,
    user: User,
    *,
    title: str,
    channel: str,
    campaign: str = "",
    caption: str = "",
    alt_text: str = "",
    is_ai_media: bool = False,
    paid_gifted: bool = False,
    audit_extra: dict | None = None,
) -> tuple[ContentItem, ContentRevision]:
    item = ContentItem(
        workspace_id=user.workspace_id,
        title=title.strip(),
        channel=channel,
        campaign=campaign.strip(),
        status="draft",
        current_revision=1,
        created_by=user.id,
    )
    db.add(item)
    await db.flush()
    revision = ContentRevision(
        workspace_id=user.workspace_id,
        content_id=item.id,
        version=1,
        caption=caption,
        alt_text=alt_text,
        is_ai_media=is_ai_media,
        paid_gifted=paid_gifted,
        detected_language=detect_language(caption)["language"],
        created_by=user.id,
    )
    db.add(revision)
    await db.flush()
    await write_audit(
        db,
        user,
        "content.created",
        {"content_id": item.id, "revision_id": revision.id, "version": 1, **(audit_extra or {})},
    )
    return item, revision
