# Deployment Guide (Neon + Render Free + Vercel)

BrandCourt runs on a zero-cost stack: **Vercel** (React frontend + `/api` proxy), **Render free** (FastAPI API + in-process worker), and **Neon free** (PostgreSQL 16 + pgvector).

> Free-tier services sleep after ~15 minutes of inactivity. The first request after idle takes ~45–60s; the UI displays a waking-up notice while `/api/health` warms up.

## 1. Database (Neon)

1. Create a Neon project (PostgreSQL 16).
2. Copy the **direct (non-pooled)** connection string (`postgresql://user:pass@ep-...neon.tech/neondb?sslmode=require`).
3. The backend normalizes `postgresql://` to `postgresql+asyncpg://` and maps `sslmode` for `asyncpg`. The first Alembic migration enables `pgvector`.

## 2. Backend (Render Free)

Create a Web Service from this repository (mirrors [render.yaml](../render.yaml)):
- **Name**: `brandcourt`
- **Root Directory**: `backend`
- **Runtime**: Docker (`backend/Dockerfile`)
- **Health Check Path**: `/api/health`

Set secrets and environment variables in Render:

| Variable | Value / Notes |
|---|---|
| `DATABASE_URL` | Direct Neon connection string |
| `SECRET_KEY` | Random 32+ char secret |
| `CORS_ORIGINS` | Your Vercel URL (no trailing slash), e.g. `https://brandcourt.vercel.app` |
| `APP_PUBLIC_URL` | Same Vercel URL |
| `APP_ENV` | `production` |
| `RUN_MIGRATIONS_ON_START` | `true` |
| `JOB_WORKER_ENABLED` | `true` (runs review worker in-process) |
| `STORAGE_BACKEND` | `local` |
| `ALLOW_LOCAL_STORAGE_IN_PRODUCTION` | `true` (required on ephemeral free disk) |
| `DEMO_LOGIN_ENABLED` | `true` |
| `DEMO_RESET_ON_START` | `true` |
| `DEMO_RESET_INTERVAL_HOURS` | `12` |
| `MODEL_MODE` | `deterministic` (no GPU/Ollama on free tier) |
| `REFRESH_COOKIE_SAMESITE` | `lax` |
| `EXPOSE_REFRESH_TOKEN_IN_BODY` | `false` |
| `EMAIL_PROVIDER` | `console` (Team page provides copy-invite links) |

## 3. Frontend (Vercel) & Cookie Proxy

1. Import the repo in Vercel (`vercel.json` sets `installCommand`, `buildCommand`, `outputDirectory`).
2. Set `VITE_API_BASE_URL=/api` and `VITE_USE_MOCK=false`.
3. `vercel.json` rewrites `/api/:path*` to `https://brandcourt.onrender.com/api/:path*`.

**Why proxy `/api`?** Refresh tokens are stored in `HttpOnly`, `SameSite=Lax` cookies (`bc_refresh`), while access tokens stay in memory only. Proxying `/api` through Vercel keeps the frontend and API on the same origin so cookies work reliably across browsers (including Safari and Brave).

## 4. Verification & Monitoring

Run the smoke test against your deployed URL:
```bash
cd backend
python -m scripts.smoke_test https://your-site.vercel.app/api
```
All checks should report `PASS`. To prevent cold starts, configure an uptime pinger (e.g. UptimeRobot) on `https://your-site.vercel.app/api/health` every 5 minutes.

## Troubleshooting

| Symptom | Likely Cause & Fix |
|---|---|
| `/api/*` returns 404 on Vercel | `vercel.json` rewrite destination does not match your Render URL. |
| Signed out after 15 minutes | Cookie not sent; ensure `VITE_API_BASE_URL=/api` and `REFRESH_COOKIE_SAMESITE=lax`. |
| API fails boot with storage error | Set `ALLOW_LOCAL_STORAGE_IN_PRODUCTION=true` when `STORAGE_BACKEND=local`. |
| API fails boot with CORS error | Ensure `CORS_ORIGINS` has no trailing slash and uses `https://`. |
| `pgvector` migration error | Use Neon's **direct** (non-pooled) connection string. |
