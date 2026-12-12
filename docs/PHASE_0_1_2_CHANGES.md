# Hardening pass: phases 0, 1 and 2

This file lists what changed, where, and what has **not** been verified. Nothing here was run in the
environment that produced it (no network, no installed dependencies), so the first thing to do after
pulling these changes is run the full suite.

## Run this first

```bash
cd backend && pip install -r requirements-dev.txt && pytest -q
cd ../frontend && npm ci && npm run lint && npm test -- --run && npm run build && npx playwright test
```

Then push and confirm the `backend`, `frontend` and `docker` CI jobs pass. If a test fails, the most likely
causes are listed under "Where to look if something breaks" at the end.

## Phase 0: clean-up

| Change | Where |
|---|---|
| Removed committed SQLite test database files (about 4.7 MB) and ignored `*.db`, `*.db-wal`, `*.db-shm` | `.gitignore` |
| Runtime and development dependencies split; `httpx` kept in runtime because the app uses it | `backend/requirements.txt`, `backend/requirements-dev.txt`, root copies |
| `/docs`, `/redoc`, `/openapi.json` off in production unless `ENABLE_API_DOCS=true` | `backend/app/main.py`, `config.py` |
| Mock service can no longer be enabled in a production build | `frontend/src/lib/api.ts` (`USE_MOCK`) |
| `LICENSE` (MIT, change it if you prefer another), `SECURITY.md`, `CONTRIBUTING.md` | repo root |
| Seed fact `FACT-RESULTS` was valid only to 2026-12-31, which would have flipped the golden tests to "outdated" after that date; now 2027-12-31 | `seed_glowserum.py`, `demo_workspace.py` |

## Phase 1: make the claims true

| Change | Where |
|---|---|
| "No source, no error flag" enforced in code: an unsupported, contradicted or outdated claim finding with no cited fact, rule, policy-pack code or term list becomes Needs human review (still blocks approval) | `backend/app/services/source_guard.py`, applied in `api/content.py` |
| Policy-pack and term-list evidence now carries a version | `claim_policy.py` (`POLICY_PACK_VERSION`), `content.py` |
| Evaluation reports two source measures: strict (fact or rule only) and grounded (also policy pack and term list) | `scripts/evaluate_api.py`, `scripts/score_eval.py` |
| Hosted, multilingual embeddings through any OpenAI-compatible endpoint (off by default); vectors of different sizes are never compared | `services/semantic_retrieval.py`, `EMBEDDING_*` settings |
| Held-out protocol, rule freeze and verify script, `--gold` option, OCR measurement script | `docs/HOLDOUT_EVALUATION.md`, `scripts/freeze_rules.py`, `scripts/ocr_check.py`, `data/holdout/` |

**Not done, because it needs people or machines this pass did not have:** writing and labelling the held-out
posts, running Ollama or a hosted model, running OCR on real posters, and re-measuring the numbers. The
earlier "12 of 19 error findings cited a source" figure is **not** updated; re-measure it with the
evaluation commands. Do not quote a new number until you have run them.

## Phase 2: deploy-ready infrastructure

| Change | Where |
|---|---|
| Separate review worker; one image with `SERVICE_ROLE` (api, worker, migrate, expiry); non-root container | `app/worker_main.py`, `backend/docker-entrypoint.sh`, both Dockerfiles, `docker-compose.yml` (profile `split`) |
| Render blueprints: production (API + worker, pre-deploy migrations), free, staging | `render.yaml`, `render.free.yaml`, `render.staging.yaml` |
| Refresh token in an HttpOnly cookie with CSRF header; access token kept in memory; silent session restore; server-side logout | `api/auth.py`, `frontend/src/lib/api.ts`, `App.tsx` |
| Content-Security-Policy and security headers (web and API) | `vercel.json`, `frontend/nginx.conf`, `main.py`, `frontend/public/theme-init.js` |
| Per-IP rate limits on writes and credential routes (off unless configured) | `core/ip_rate_limit.py`, `main.py` |
| Transactional email service (console, Resend, SMTP) and fact-expiry digest emails | `services/email.py`, `scripts/expire_facts.py` |
| Request IDs, JSON logs, optional Sentry, readiness probe with queue depth | `core/observability.py`, `api/health.py` |
| Dependabot, report-only `pip-audit` and `npm audit`, Docker build job, optional keep-alive workflow | `.github/` |
| Deployment and operations guides, backup restore drill | `docs/DEPLOYMENT.md`, `docs/OPERATIONS.md` |

**Not done:** invitations, password reset and email verification (they need new tables and screens, so they
belong with the team-management work in phase 3); a generated Python lock file (needs network, command is in
OPERATIONS.md); Sentry in the web app; a "waking up" screen for cold starts; a staging Neon database and bucket
(accounts only you can create).

## Behaviour changes to know about

- Risky claims with no matching approved fact and no policy-pack hit used to be shown as an `unsupported`
  error. They are now Needs human review with an explanatory note. They still block approval.
- The login response omits `refresh_token` when `EXPOSE_REFRESH_TOKEN_IN_BODY=false` (set in the Render
  blueprints). Local development and the test suite keep the old behaviour.
- In production builds the web app no longer stores the access token in `localStorage`. After a reload it
  restores the session from the cookie. A browser that blocks third-party cookies will need to sign in again
  after 15 minutes unless you use the same-site setup in DEPLOYMENT.md.
- Free-tier users: the Dockerfile now runs as a non-root user and the entrypoint replaced the inline `CMD`.

## Where to look if something breaks

1. A golden or analysis test expecting `unsupported` for a claim with no policy hit: it is now
   `needs_human_review` by design (`source_guard.py`). Update the expectation, do not remove the guard.
2. Frontend lint or type errors in `api.ts`/`App.tsx`: these were written without running `tsc`.
3. A Playwright test that sets `brandcourt-token` in localStorage still works in dev builds (the suite uses
   `npm run dev`), but not against a production build.
4. CSP blocking something on Vercel: open the browser console, add the blocked origin to `vercel.json`.
