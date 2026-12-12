"""The public demo workspace signs every visitor in as an admin, so actions that could affect the
next visitor, or reach outside the app (email, outbound calls), are turned off there."""
from __future__ import annotations

from fastapi import HTTPException

from app.models.entities import User, Workspace


async def is_demo_workspace(db, workspace_id: str) -> bool:
    workspace = await db.get(Workspace, workspace_id)
    return bool(workspace and dict(workspace.settings or {}).get("is_demo") is True)


async def forbid_in_demo(db, user: User, action: str) -> None:
    """Raise 403 when ``user`` belongs to the shared demo workspace."""
    if await is_demo_workspace(db, user.workspace_id):
        raise HTTPException(
            403,
            f"{action} is turned off in the shared demo workspace. Register your own free workspace to try it.",
        )
