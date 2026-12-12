import asyncio
import json
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select

from app.models.entities import AuditEvent, Notification, Webhook, WebhookDelivery
from app.services import webhooks as webhook_service
from app.services.webhooks import (
    deliver_due,
    dispatch_pending_events,
    event_for_audit,
    sign_payload,
    validate_webhook_url,
)


def _token_from(text: str) -> str:
    return re.search(r"token=([\w-]+)", text).group(1)


# ------------------------------------------------------------------ invitations
def test_admin_invites_member_who_accepts_and_signs_in(api_client, auth_headers):
    admin = auth_headers(1, "admin")
    created = api_client("POST", "/api/team/invitations", headers=admin, json={"email": "New.Person@example.com", "role": "reviewer"})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["email"] == "new.person@example.com" and body["status"] == "pending"
    token = _token_from(body["invite_url"])

    preview = api_client("GET", f"/api/auth/invitation?token={token}")
    assert preview.status_code == 200
    assert preview.json()["workspace_name"] == "Workspace One" and preview.json()["role"] == "reviewer"

    accepted = api_client("POST", "/api/auth/accept-invite", json={"token": token, "full_name": "New Person", "password": "a-strong-pass-1"})
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["user"]["role"] == "reviewer"
    assert "bc_refresh=" in accepted.headers["set-cookie"]

    login = api_client("POST", "/api/auth/login", json={"email": "new.person@example.com", "password": "a-strong-pass-1"})
    assert login.status_code == 200

    reused = api_client("POST", "/api/auth/accept-invite", json={"token": token, "full_name": "Again", "password": "a-strong-pass-1"})
    assert reused.status_code == 404


def test_only_admins_manage_invitations_and_duplicates_are_rejected(api_client, auth_headers):
    for role in ("creator", "reviewer", "manager"):
        denied = api_client("POST", "/api/team/invitations", headers=auth_headers(1, role), json={"email": "x@example.com", "role": "creator"})
        assert denied.status_code == 403
    exists = api_client("POST", "/api/team/invitations", headers=auth_headers(1, "admin"), json={"email": "creator-1@example.com", "role": "creator"})
    assert exists.status_code == 409


def test_revoked_invitation_cannot_be_accepted(api_client, auth_headers):
    admin = auth_headers(1, "admin")
    created = api_client("POST", "/api/team/invitations", headers=admin, json={"email": "gone@example.com", "role": "creator"}).json()
    assert api_client("DELETE", f"/api/team/invitations/{created['id']}", headers=admin).status_code == 200
    token = _token_from(created["invite_url"])
    assert api_client("GET", f"/api/auth/invitation?token={token}").status_code == 404
    listing = api_client("GET", "/api/team/invitations", headers=admin).json()
    assert listing[0]["status"] == "revoked"


def test_inviting_again_revokes_the_previous_link(api_client, auth_headers):
    admin = auth_headers(1, "admin")
    first = api_client("POST", "/api/team/invitations", headers=admin, json={"email": "twice@example.com", "role": "creator"}).json()
    second = api_client("POST", "/api/team/invitations", headers=admin, json={"email": "twice@example.com", "role": "manager"}).json()
    assert api_client("GET", f"/api/auth/invitation?token={_token_from(first['invite_url'])}").status_code == 404
    assert api_client("GET", f"/api/auth/invitation?token={_token_from(second['invite_url'])}").status_code == 200


# ------------------------------------------------------------------ password reset
def test_password_reset_flow(api_client, workspace_users, monkeypatch):
    sent = []

    async def fake_send(to, subject, text, html_body=None, **_kw):
        sent.append((to, text))
        return True

    monkeypatch.setattr("app.api.team.send_email", fake_send)
    asked = api_client("POST", "/api/auth/forgot-password", json={"email": "creator-1@example.com"})
    assert asked.status_code == 202 and len(sent) == 1
    token = _token_from(sent[0][1])

    reset = api_client("POST", "/api/auth/reset-password", json={"token": token, "new_password": "brand-new-pass-9"})
    assert reset.status_code == 200
    assert api_client("POST", "/api/auth/login", json={"email": "creator-1@example.com", "password": "test-password-123"}).status_code == 401
    assert api_client("POST", "/api/auth/login", json={"email": "creator-1@example.com", "password": "brand-new-pass-9"}).status_code == 200
    again = api_client("POST", "/api/auth/reset-password", json={"token": token, "new_password": "another-pass-77"})
    assert again.status_code == 400


def test_forgot_password_does_not_reveal_unknown_accounts(api_client, workspace_users, monkeypatch):
    sent = []

    async def fake_send(*args, **kwargs):
        sent.append(args)
        return True

    monkeypatch.setattr("app.api.team.send_email", fake_send)
    known = api_client("POST", "/api/auth/forgot-password", json={"email": "creator-1@example.com"})
    unknown = api_client("POST", "/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(sent) == 1


def test_reset_with_garbage_token_is_rejected(api_client):
    response = api_client("POST", "/api/auth/reset-password", json={"token": "x" * 30, "new_password": "brand-new-pass-9"})
    assert response.status_code == 400


# ------------------------------------------------------------------ member lifecycle
def test_deactivate_and_reactivate_member(api_client, auth_headers, workspace_users):
    users, _content_id, _ws = workspace_users
    admin = auth_headers(1, "admin")
    target = users[(1, "creator")]
    off = api_client("POST", f"/api/users/{target}/deactivate", headers=admin)
    assert off.status_code == 200 and off.json()["is_active"] is False
    assert api_client("POST", "/api/auth/login", json={"email": "creator-1@example.com", "password": "test-password-123"}).status_code == 401
    on = api_client("POST", f"/api/users/{target}/reactivate", headers=admin)
    assert on.json()["is_active"] is True
    assert api_client("POST", "/api/auth/login", json={"email": "creator-1@example.com", "password": "test-password-123"}).status_code == 200


def test_cannot_deactivate_self_or_cross_workspace_member(api_client, auth_headers, workspace_users):
    users, _content_id, _ws = workspace_users
    admin = auth_headers(1, "admin")
    assert api_client("POST", f"/api/users/{users[(1, 'admin')]}/deactivate", headers=admin).status_code == 400
    assert api_client("POST", f"/api/users/{users[(2, 'creator')]}/deactivate", headers=admin).status_code == 404
    assert api_client("POST", f"/api/users/{users[(1, 'creator')]}/deactivate", headers=auth_headers(1, "manager")).status_code == 403


# ------------------------------------------------------------------ comments
def test_comment_mentions_and_resolving(api_client, auth_headers, workspace_users, test_database):
    users, content_id, _ws = workspace_users
    posted = api_client("POST", f"/api/content/{content_id}/comments", headers=auth_headers(1, "reviewer"), json={"body": "Please check the number, @creator-1 and @nobody"})
    assert posted.status_code == 201
    assert posted.json()["resolved"] is False

    async def mentions():
        async with test_database() as session:
            return (await session.scalars(select(Notification).where(Notification.type == "comment_mention"))).all()

    rows = asyncio.run(mentions())
    assert [row.user_id for row in rows] == [users[(1, "creator")]]

    comment_id = posted.json()["id"]
    resolved = api_client("POST", f"/api/comments/{comment_id}/resolve", headers=auth_headers(1, "creator"))
    assert resolved.json() == {"id": comment_id, "resolved": True}
    listing = api_client("GET", f"/api/content/{content_id}/comments", headers=auth_headers(1, "creator")).json()
    assert listing[0]["resolved"] is True
    assert api_client("POST", f"/api/comments/{comment_id}/reopen", headers=auth_headers(1, "creator")).json()["resolved"] is False
    assert api_client("POST", f"/api/comments/{comment_id}/resolve", headers=auth_headers(2, "creator")).status_code == 404


# ------------------------------------------------------------------ export
def test_workspace_export_is_admin_only_and_has_no_secrets(api_client, auth_headers, workspace_users):
    assert api_client("GET", "/api/workspace/export", headers=auth_headers(1, "manager")).status_code == 403
    response = api_client("GET", "/api/workspace/export", headers=auth_headers(1, "admin"))
    assert response.status_code == 200
    data = response.json()
    assert len(data["members"]) == 4 and data["content_items"]
    text = json.dumps(data)
    assert "password_hash" not in text and "token_hash" not in text
    assert all(member["email"].endswith("-1@example.com") for member in data["members"])


# ------------------------------------------------------------------ API keys and check API
def _new_key(api_client, auth_headers, name="CI bot"):
    created = api_client("POST", "/api/api-keys", headers=auth_headers(1, "admin"), json={"name": name})
    assert created.status_code == 201, created.text
    return created.json()


def test_api_key_is_shown_once_and_only_hash_is_listed(api_client, auth_headers, workspace_users):
    created = _new_key(api_client, auth_headers)
    assert created["api_key"].startswith("bc_live_")
    listing = api_client("GET", "/api/api-keys", headers=auth_headers(1, "admin")).json()
    assert listing[0]["prefix"] == created["api_key"][:12]
    assert "api_key" not in listing[0] and "key_hash" not in listing[0]
    assert api_client("POST", "/api/api-keys", headers=auth_headers(1, "manager"), json={"name": "nope nope"}).status_code == 403


def test_public_check_api_queues_a_review_and_reports_status(api_client, auth_headers, workspace_users):
    key = _new_key(api_client, auth_headers)["api_key"]
    submitted = api_client(
        "POST", "/api/v1/check", headers={"X-API-Key": key},
        json={"title": "Agent post", "channel": "instagram", "caption": "GlowSerum hydrates for 7 days."},
    )
    assert submitted.status_code == 202, submitted.text
    content_id = submitted.json()["content_id"]

    status = api_client("GET", f"/api/v1/check/{content_id}", headers={"Authorization": f"Bearer {key}"})
    assert status.status_code == 200
    body = status.json()
    assert body["analysis_status"] in {"queued", "running", "completed"}
    assert body["can_publish"] is False and body["content_status"] == "draft"
    # The check is visible in the normal workspace too.
    assert any(item["id"] == content_id for item in api_client("GET", "/api/content", headers=auth_headers(1, "creator")).json())


def test_public_check_api_rejects_bad_empty_and_revoked_keys(api_client, auth_headers, workspace_users):
    payload = {"title": "Agent post", "channel": "instagram", "caption": "Text"}
    assert api_client("POST", "/api/v1/check", json=payload).status_code == 401
    assert api_client("POST", "/api/v1/check", headers={"X-API-Key": "bc_live_notreal"}, json=payload).status_code == 401
    created = _new_key(api_client, auth_headers)
    key = created["api_key"]
    assert api_client("POST", "/api/v1/check", headers={"X-API-Key": key}, json={**payload, "caption": "   "}).status_code == 422
    assert api_client("DELETE", f"/api/api-keys/{created['id']}", headers=auth_headers(1, "admin")).status_code == 200
    assert api_client("POST", "/api/v1/check", headers={"X-API-Key": key}, json=payload).status_code == 401


def test_api_keys_cannot_read_other_workspaces_checks(api_client, auth_headers, workspace_users):
    users, content_id, _ws = workspace_users
    key = api_client("POST", "/api/api-keys", headers=auth_headers(2, "admin"), json={"name": "Other ws"}).json()["api_key"]
    assert api_client("GET", f"/api/v1/check/{content_id}", headers={"X-API-Key": key}).status_code == 404


# ------------------------------------------------------------------ document import
def test_document_import_creates_review_item(api_client, auth_headers, workspace_users):
    response = api_client(
        "POST", "/api/content/from-document", headers=auth_headers(1, "creator"),
        files={"file": ("launch.txt", b"GlowSerum hydration lasts 4 weeks.", "text/plain")},
        data={"channel": "website", "title": "Launch copy"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["title"] == "Launch copy" and body["revision"]["caption"].startswith("GlowSerum")


def test_document_import_rejects_bad_files(api_client, auth_headers, workspace_users):
    headers = auth_headers(1, "creator")
    bad_type = api_client("POST", "/api/content/from-document", headers=headers, files={"file": ("x.exe", b"MZ", "application/octet-stream")}, data={"channel": "website"})
    assert bad_type.status_code == 422
    empty = api_client("POST", "/api/content/from-document", headers=headers, files={"file": ("x.txt", b"   ", "text/plain")}, data={"channel": "website"})
    assert empty.status_code == 422
    fake_pdf = api_client("POST", "/api/content/from-document", headers=headers, files={"file": ("x.pdf", b"not a pdf", "application/pdf")}, data={"channel": "website"})
    assert fake_pdf.status_code == 422
    reviewer = api_client("POST", "/api/content/from-document", headers=auth_headers(1, "reviewer"), files={"file": ("x.txt", b"hello", "text/plain")}, data={"channel": "website"})
    assert reviewer.status_code == 403


# ------------------------------------------------------------------ webhooks
def test_webhook_url_validation_blocks_private_and_insecure_targets():
    public = lambda host: ["93.184.216.34"]
    private = lambda host: ["10.0.0.5"]
    mixed = lambda host: ["93.184.216.34", "127.0.0.1"]
    assert validate_webhook_url("https://hooks.example.com/x", resolver=public)
    for bad_resolver in (private, mixed):
        with pytest.raises(ValueError):
            validate_webhook_url("https://hooks.example.com/x", resolver=bad_resolver)
    with pytest.raises(ValueError):
        validate_webhook_url("http://hooks.example.com/x", resolver=public)
    with pytest.raises(ValueError):
        validate_webhook_url("ftp://hooks.example.com/x", resolver=public)
    with pytest.raises(ValueError):
        validate_webhook_url("https://user:pw@hooks.example.com/x", resolver=public)
    with pytest.raises(ValueError):
        validate_webhook_url("https://169.254.169.254/latest", resolver=lambda host: ["169.254.169.254"])


def test_event_mapping_and_signature():
    assert event_for_audit("claim_court.analysis_completed", {}) == "review.completed"
    assert event_for_audit("content.workflow_changed", {"action": "approve"}) == "content.approved"
    assert event_for_audit("content.workflow_changed", {"action": "start_review"}) is None
    assert event_for_audit("rule.created", {}) is None
    signature = sign_payload("secret", 1700000000, "{}")
    assert signature == sign_payload("secret", 1700000000, "{}")
    assert signature.startswith("t=1700000000,v1=") and signature != sign_payload("other", 1700000000, "{}")


def test_webhook_api_validates_and_hides_secret_after_creation(api_client, auth_headers, workspace_users):
    admin = auth_headers(1, "admin")
    bad_event = api_client("POST", "/api/webhooks", headers=admin, json={"url": "http://localhost:9/hook", "events": ["nonsense"]})
    assert bad_event.status_code == 422
    private = api_client("POST", "/api/webhooks", headers=admin, json={"url": "https://169.254.169.254/x", "events": ["review.completed"]})
    assert private.status_code == 422
    created = api_client("POST", "/api/webhooks", headers=admin, json={"url": "http://localhost:9/hook", "events": ["review.completed", "content.approved"]})
    assert created.status_code == 201, created.text
    assert created.json()["signing_secret"].startswith("whsec_")
    listing = api_client("GET", "/api/webhooks", headers=admin).json()
    assert "signing_secret" not in listing[0] and listing[0]["events"] == ["content.approved", "review.completed"]
    assert api_client("GET", "/api/webhooks", headers=auth_headers(1, "manager")).status_code == 403


def test_webhooks_dispatch_deliver_sign_and_retry(test_database, workspace_users):
    users, _content_id, ws = workspace_users
    workspace_id = ws[1]
    past = datetime.now(timezone.utc) - timedelta(minutes=5)

    async def setup():
        async with test_database() as db:
            hook = Webhook(
                workspace_id=workspace_id, created_by=users[(1, "admin")], url="http://localhost:9/hook",
                secret="whsec_test", events=["content.approved"], last_event_at=past,
            )
            db.add(hook)
            db.add(AuditEvent(workspace_id=workspace_id, actor_id=users[(1, "manager")], type="content.workflow_changed",
                              payload={"content_id": "c1", "action": "approve", "reason": "private note", "status": "approved"}))
            db.add(AuditEvent(workspace_id=workspace_id, actor_id=users[(1, "manager")], type="content.workflow_changed",
                              payload={"content_id": "c2", "action": "reject", "reason": "x", "status": "rejected"}))
            await db.commit()
            return hook.id

    hook_id = asyncio.run(setup())
    assert asyncio.run(dispatch_pending_events(test_database)) == 1
    assert asyncio.run(dispatch_pending_events(test_database)) == 0  # idempotent

    seen = {}

    def ok(request: httpx.Request) -> httpx.Response:
        seen["event"] = request.headers["x-brandcourt-event"]
        seen["body"] = request.content.decode()
        seen["sig"] = request.headers["x-brandcourt-signature"]
        return httpx.Response(200)

    result = asyncio.run(deliver_due(test_database, transport=httpx.MockTransport(ok)))
    assert result == {"delivered": 1, "retrying": 0, "failed": 0}
    assert seen["event"] == "content.approved"
    payload = json.loads(seen["body"])
    assert payload["data"]["content_id"] == "c1" and "reason" not in payload["data"]
    timestamp = int(seen["sig"].split(",")[0][2:])
    assert seen["sig"] == sign_payload("whsec_test", timestamp, seen["body"])

    async def queue_failure():
        async with test_database() as db:
            db.add(WebhookDelivery(workspace_id=workspace_id, webhook_id=hook_id, audit_event_id="evt-fail", event_type="webhook.test", payload={"id": "evt-fail"}))
            await db.commit()

    asyncio.run(queue_failure())
    failed = asyncio.run(deliver_due(test_database, transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    assert failed == {"delivered": 0, "retrying": 1, "failed": 0}

    async def state():
        async with test_database() as db:
            return (await db.scalars(select(WebhookDelivery).where(WebhookDelivery.audit_event_id == "evt-fail"))).one()

    row = asyncio.run(state())
    assert row.status == "pending" and row.attempts == 1 and "500" in row.last_error
    exhausted_at = datetime.now(timezone.utc) + timedelta(days=2)
    for _ in range(webhook_service.MAX_ATTEMPTS):
        asyncio.run(deliver_due(test_database, transport=httpx.MockTransport(lambda r: httpx.Response(500)), now=exhausted_at))
        exhausted_at += timedelta(days=2)
    assert asyncio.run(state()).status == "failed"
