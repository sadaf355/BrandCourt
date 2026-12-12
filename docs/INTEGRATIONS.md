# Integrating with BrandCourt

Two ways for other tools (a CMS, a scheduler, an AI agent) to work with BrandCourt: the **check API** and **webhooks**.
Create keys and webhooks in the app under **API & Data** (workspace admins only).

## Check API

Authenticate with `X-API-Key: bc_live_...` (or `Authorization: Bearer bc_live_...`). The key acts as the admin who created it
and every call is written to the audit log with the key's ID.

```bash
curl -X POST https://YOUR-API/api/v1/check \
  -H "X-API-Key: $BRANDCOURT_KEY" -H "Content-Type: application/json" \
  -d '{"title":"Diwali post","channel":"instagram","caption":"GlowSerum hydrates for 4 weeks."}'
# 202 {"content_id":"...","job_id":"...","status":"queued","status_url":"/api/v1/check/..."}

curl https://YOUR-API/api/v1/check/CONTENT_ID -H "X-API-Key: $BRANDCOURT_KEY"
```

The response of `GET /api/v1/check/{content_id}` has `analysis_status` (`queued`, `running`, `completed`, `failed`),
`blocking_findings`, the findings with their evidence, and `can_publish`.

**Publish only when `can_publish` is `true`.** That means a human manager approved the content and locked the revision.
A completed check with no blocking findings is not an approval.

Channels: `website`, `instagram`, `facebook`, `linkedin`, `email`, `paid_ad`, `packaging`, `other`. Text up to 30,000 characters.
Checks share the workspace's review rate limit.

## Webhooks

Events: `review.completed`, `content.submitted`, `content.approved`, `content.rejected`, `content.reopened` (and `webhook.test`).
Only HTTPS endpoints that resolve to public addresses are accepted. Redirects are not followed. Event payload:

```json
{ "id": "audit-event-id", "type": "content.approved", "created_at": "2026-12-05T10:00:00+00:00",
  "workspace_id": "...", "data": { "content_id": "...", "action": "approve", "status": "approved" } }
```

Headers: `X-BrandCourt-Event`, `X-BrandCourt-Delivery` (unique per attempt series), `X-BrandCourt-Signature: t=<unix>,v1=<hex>`.

Verify the signature: HMAC-SHA256 of `"<t>.<raw body>"` with your signing secret, compare in constant time, and reject
timestamps older than 5 minutes.

```python
import hmac, hashlib, time

def valid(secret: str, header: str, raw_body: bytes) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    if abs(time.time() - int(parts["t"])) > 300:
        return False
    expected = hmac.new(secret.encode(), f"{parts['t']}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts["v1"])
```

```js
const crypto = require('crypto')
function valid(secret, header, rawBody) {
  const p = Object.fromEntries(header.split(',').map(s => s.split('=')))
  if (Math.abs(Date.now() / 1000 - Number(p.t)) > 300) return false
  const expected = crypto.createHmac('sha256', secret).update(`${p.t}.${rawBody}`).digest('hex')
  return crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(p.v1))
}
```

Delivery: any 2xx is success. Otherwise it retries after 1, 5, 30 minutes, 2 hours and 12 hours, then is marked failed. Deliveries
are at-least-once, so make your handler idempotent using the event `id`. Events are produced by the worker process, so the
worker must be running.

## Other endpoints added in phase 3

| Route | Who | Purpose |
|---|---|---|
| `POST/GET /api/team/invitations`, `DELETE /api/team/invitations/{id}` | admin | Invite, list, revoke |
| `GET /api/auth/invitation?token=`, `POST /api/auth/accept-invite` | public | Preview and accept an invitation |
| `POST /api/auth/forgot-password`, `POST /api/auth/reset-password` | public | Password reset by email (same answer for unknown emails) |
| `POST /api/users/{id}/deactivate`, `/reactivate` | admin | Member lifecycle (last admin is protected) |
| `POST /api/comments/{id}/resolve`, `/reopen` | members | Comment resolving |
| `POST /api/content/from-document` | creator, manager, admin | Import a .pdf, .docx or .txt (2 MB, text only) |
| `GET /api/workspace/export` | admin | JSON export without passwords or tokens |
| `POST/GET/DELETE /api/api-keys`, `/api/webhooks...` | admin | Integrations |
