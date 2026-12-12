import asyncio

from app.core.config import Settings
from app.models.entities import Workspace


def _mark_demo(test_database, workspace_id):
    async def run():
        async with test_database() as db:
            workspace = await db.get(Workspace, workspace_id)
            workspace.settings = {**dict(workspace.settings or {}), "is_demo": True}
            await db.commit()

    asyncio.run(run())


def test_shared_demo_blocks_actions_that_affect_other_visitors(api_client, auth_headers, workspace_users, test_database):
    users, _content_id, ws = workspace_users
    _mark_demo(test_database, ws[1])
    admin = auth_headers(1, "admin")
    target = users[(1, "creator")]

    blocked = [
        api_client("POST", "/api/team/invitations", headers=admin, json={"email": "x@example.com", "role": "creator"}),
        api_client("POST", f"/api/users/{target}/deactivate", headers=admin),
        api_client("POST", f"/api/users/{target}/reactivate", headers=admin),
        api_client("POST", "/api/api-keys", headers=admin, json={"name": "visitor key"}),
        api_client("POST", "/api/webhooks", headers=admin, json={"url": "http://localhost:9/h", "events": ["review.completed"]}),
        api_client("POST", "/api/users", headers=admin, json={"email": "new@example.com", "full_name": "New Person", "password": "a-strong-pass-1", "role": "admin"}),
        api_client("PATCH", f"/api/users/{target}/role?role=admin", headers=admin),
    ]
    for response in blocked:
        assert response.status_code == 403, response.text
        assert "shared demo" in response.json()["detail"]

    # The demo still works for the things a visitor should try.
    assert api_client("GET", "/api/users", headers=admin).status_code == 200
    assert api_client("GET", "/api/workspace/export", headers=admin).status_code == 200


def test_other_workspaces_are_not_affected_by_the_demo_guard(api_client, auth_headers, workspace_users, test_database):
    _users, _content_id, ws = workspace_users
    _mark_demo(test_database, ws[1])
    admin_two = auth_headers(2, "admin")
    created = api_client("POST", "/api/team/invitations", headers=admin_two, json={"email": "ok@example.com", "role": "creator"})
    assert created.status_code == 201


def test_production_can_use_ephemeral_storage_only_when_explicitly_allowed():
    base = dict(
        _env_file=None,
        app_env="production",
        secret_key="x" * 48,
        database_url="postgresql+asyncpg://u:p@h/db",
        cors_origins="https://demo.example.com",
        storage_backend="local",
    )
    try:
        Settings(**base)
    except ValueError as exc:
        assert "STORAGE_BACKEND=s3" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("production must reject local storage by default")
    assert Settings(**base, allow_local_storage_in_production=True).storage_backend == "local"
