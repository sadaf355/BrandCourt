# Portfolio pass: demo safety, free deployment, evidence and prompts

Like the earlier passes, this was **not executed** (no network, no installed packages). Python compiles, YAML and JSON parse, and a
TypeScript syntax check found no syntax errors. Use `docs/ANTIGRAVITY_PROMPTS.md` to run, fix and deploy.

| Change | Where |
|---|---|
| Shared demo blocks invitations, member add/deactivate/role change, API keys and webhooks | `backend/app/api/demo_guard.py` and the routes that call it |
| Demo workspace re-seeds on every wake-up and optionally every N hours | `DEMO_RESET_ON_START`, `DEMO_RESET_INTERVAL_HOURS`, `services/demo_workspace.py`, `main.py` |
| Production can run on the free container disk when explicitly allowed | `ALLOW_LOCAL_STORAGE_IN_PRODUCTION` in `core/config.py` |
| Zero-cost Render blueprint | `render.free.yaml` |
| Vercel proxies `/api` so the login cookie is same-site | `vercel.json` (replace the Render URL), `VITE_API_BASE_URL=/api` |
| "Server is waking up" notice and "shared demo" banner | `frontend/src/components/common/StatusBanners.tsx` |
| Post-deploy smoke test (standard library only) | `backend/scripts/smoke_test.py` |
| Tests for the demo guard | `backend/tests/test_demo_guard.py` |
| Portfolio README section, case study, resume and interview notes | `README.md`, `docs/CASE_STUDY.md`, `docs/RESUME_AND_INTERVIEW.md` |
| Free deployment guide | `docs/FREE_DEPLOY.md` |
| Agent rules and ordered prompts | `AGENTS.md`, `docs/ANTIGRAVITY_PROMPTS.md` |

## Things you must edit by hand
- `vercel.json`: replace `https://brandcourt-api.onrender.com` with your real Render URL.
- `render.free.yaml`: set `CORS_ORIGINS` and `APP_PUBLIC_URL` to your real Vercel URL.
- `README.md`: add the live URL. `docs/CASE_STUDY.md` and `docs/RESUME_AND_INTERVIEW.md`: fill brackets with measured numbers only.

## Known risks
- The Vercel proxy has a request time limit; a very slow cold start can make the first call fail. The waking-up notice retries `/health`.
- The per-IP limiter reads the client address from forwarded headers; behind Vercel and Render that value can be spoofed.
  Fine for a demo, not for a hostile environment.
- Webhook signing secrets are stored in plain text because the server must sign with them.
- The demo banner recognises the demo by its `@glowserum.com` addresses. The server-side guard is the real protection.
