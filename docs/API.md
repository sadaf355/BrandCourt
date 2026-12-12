# API & Integrations Reference

Base path: `/api` (proxied via Vercel in production). Interactive OpenAPI docs (`/docs`, `/redoc`) are disabled in production unless `ENABLE_API_DOCS=true`.

## Core Routes

| Group | Endpoints | Notes |
|---|---|---|
| **Health** | `GET /api/health`, `GET /api/health/ready` | Liveness and DB/queue readiness. |
| **Auth** | `POST /api/auth/register-workspace`, `POST /api/auth/login`, `POST /api/auth/demo-login`, `POST /api/auth/refresh`, `POST /api/auth/logout` | Refresh token in `HttpOnly` cookie (`bc_refresh`); `/refresh` requires `X-BrandCourt-CSRF: 1`. |
| **Content & Reviews** | `GET/POST /api/content`, `GET /api/content/{id}`, `POST /api/content/{id}/analyze`, `GET /api/jobs/{job_id}`, `GET /api/content/{id}/findings` | Async Claim Court analysis via lease-locked job queue. |
| **Workflow & Decisions** | `POST /api/findings/{id}/decision`, `POST /api/content/{id}/workflow`, `GET /api/content/{id}/report` | `approve` blocked on server (`409`) while blocking findings are unresolved. |
| **Brand Knowledge** | `GET/POST /api/guidelines`, `GET/POST /api/rules`, `GET/POST /api/facts`, `GET /api/insights/guideline-health` | Versioned rules, dated facts, and contradiction checks. |
| **Team & Workspace** | `GET/POST /api/team/invitations`, `POST /api/team/accept-invite`, `POST /api/auth/forgot-password`, `POST /api/auth/reset-password`, `GET /api/workspace/export` | Admin-only team management; blocked in shared demo (`403`). |

## Public Check API (API Keys)

Create an API key in **Settings → API & Data** (`POST /api/api-keys`). Pass it in `X-API-Key`:

```bash
curl -X POST https://your-site.vercel.app/api/v1/check \
  -H "X-API-Key: bc_live_..." \
  -H "Content-Type: application/json" \
  -d '{"title": "Launch post", "channel": "instagram", "text": "GlowSerum hydrates for 24 hours."}'
```

Poll `GET /api/v1/check/{content_id}` until `status` is `analyzed`. Publish only when `can_publish` is `true`.

## Webhooks & Signature Verification

Register HTTPS webhook endpoints (`POST /api/webhooks`) for events such as `review.completed` and `content.approved`. In production, private/loopback/link-local addresses are blocked by an SSRF guard.

Every delivery includes `X-BrandCourt-Signature: sha256=<hex>` (HMAC-SHA256 over the raw JSON body using your webhook signing secret):

```python
import hashlib, hmac

def verify_signature(secret: str, raw_body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)
```
