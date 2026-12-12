# Zero-cost deployment: Neon + Render free + Vercel

Free-tier limits change. Check each provider's current limits before you rely on them. This layout is meant for a portfolio demo,
not for customers.

## What you accept

| Limit | Effect | What the repo does about it |
|---|---|---|
| Render free sleeps after about 15 minutes idle | First visit can take about a minute | The web app shows a "waking up" notice; an uptime pinger keeps it warm |
| Render's disk is wiped on restart | Uploaded files vanish | `ALLOW_LOCAL_STORAGE_IN_PRODUCTION=true`; the demo re-seeds itself on every wake-up and every 12 hours |
| No free background worker | Reviews run inside the API process | `JOB_WORKER_ENABLED=true` in `render.free.yaml` |
| Free email providers only send to yourself | No invitation emails | `EMAIL_PROVIDER=console`; the Team page shows a copy-link button |
| No GPU or Ollama | Live demo runs rules and code only | Run model paths on your laptop and publish those numbers |

## Steps

1. **Neon.** Create a project (Postgres 16). Copy the connection string. pgvector is created by the first migration.
2. **Render.** New > Blueprint > pick this repo > it reads `render.free.yaml`. Fill `DATABASE_URL` with the Neon string. Set
   `CORS_ORIGINS` and `APP_PUBLIC_URL` to your real Vercel URL. Note the service URL (for example `https://brandcourt-api.onrender.com`).
3. **Vercel.** Import the repo. Set `VITE_API_BASE_URL=/api` and `VITE_USE_MOCK=false`. In `vercel.json` replace
   `https://brandcourt-api.onrender.com` in the first rewrite with your real Render URL. Deploy. The rewrite proxies `/api` so the
   login cookie is same-site and works in Safari and Brave.
4. **Check it.** From `backend/`: `python -m scripts.smoke_test https://YOUR-SITE.vercel.app/api`. Every line should say PASS.
5. **Keep it warm.** Create an UptimeRobot (or similar) monitor for `https://YOUR-SITE.vercel.app/api/health` every 5 minutes.
   Optionally set the GitHub repository variable `API_HEALTH_URL` for `.github/workflows/keepalive.yml`.
6. **Look at it as a visitor.** Open the site in a private window. Check the browser console for blocked requests (the
   Content-Security-Policy lives in `vercel.json`). Try Demo login, a risky post, the evidence, the suggested fix, and the approval block.

## If something is wrong

| Symptom | Likely cause |
|---|---|
| Every `/api` call returns 404 from Vercel | The rewrite still points at the placeholder Render URL |
| `/api` calls time out on the first visit | Cold start longer than the proxy timeout. Wait and retry; the pinger prevents it |
| Signed out after 15 minutes | Cookie not sent: check `REFRESH_COOKIE_SAMESITE=lax` and that you use the `/api` proxy, not the Render URL directly |
| API fails to start with a storage error | `ALLOW_LOCAL_STORAGE_IN_PRODUCTION` is missing |
| API fails to start with a CORS error | `CORS_ORIGINS` still has localhost or a trailing slash |
| Out-of-memory restarts on image review | Free RAM is small; lower image size limits or turn image checks into "needs human review" for the live demo |
| `pgvector` error during migration | Use Neon's direct (non-pooled) connection string |
