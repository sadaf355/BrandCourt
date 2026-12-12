# Deployment guide

BrandCourt is three pieces: a static web app (Vercel), an API plus an optional separate review worker
(one Docker image, Render or any container host), and PostgreSQL with pgvector (Neon) plus S3-compatible
storage (Cloudflare R2 or S3).

## Layouts

| Layout | Blueprint | Notes |
|---|---|---|
| Production | `render.yaml` | API and worker are separate services. Paid plans. Migrations run as a pre-deploy command |
| Free | `render.free.yaml` | One service, worker in the API process, sleeps when idle. Optional `.github/workflows/keepalive.yml` |
| Staging | `render.staging.yaml` | Deploys the `staging` branch. Give it its own Neon database and bucket |

Check Render pricing before syncing the production or staging blueprints: web "starter" and background
workers are paid services.

## One image, four roles

`backend/docker-entrypoint.sh` chooses the process from `SERVICE_ROLE`:

| Role | Runs |
|---|---|
| `api` (default) | Uvicorn. Runs `alembic upgrade head` first unless `RUN_MIGRATIONS_ON_START=false` |
| `worker` | The review queue worker and the daily fact-expiry job (`python -m app.worker_main`) |
| `migrate` | `alembic upgrade head`, then exits |
| `expiry` | The fact-expiry job on its own |

When you run a separate worker, set `JOB_WORKER_ENABLED=false` on the API so jobs are not run twice.
Running two workers is safe: jobs are claimed with database leases.

## Environment variables

See `backend/.env.example`. The ones that matter most in production:

| Variable | Production value |
|---|---|
| `APP_ENV` | `production` (the app refuses weak secrets, non-Postgres DBs, local storage, localhost origins) |
| `SECRET_KEY`, `DATABASE_URL`, `CORS_ORIGINS`, `S3_*` | Your values |
| `RUN_MIGRATIONS_ON_START` | `false` (the blueprint uses `preDeployCommand`) |
| `REFRESH_COOKIE_SAMESITE` | `none` while web and API are on different sites |
| `EXPOSE_REFRESH_TOKEN_IN_BODY` | `false` |
| `LOG_FORMAT` | `json` |
| `IP_WRITE_LIMIT_PER_MINUTE`, `IP_AUTH_LIMIT_PER_MINUTE` | `120`, `30` |
| `SENTRY_DSN` | Your DSN (optional) |
| `EMAIL_PROVIDER` | `resend` or `smtp` for real email; `console` only logs |
| `ENABLE_API_DOCS` | `false` |

## Sign-in cookies

The web app keeps the access token in memory. The refresh token is an HttpOnly cookie scoped to
`/api/auth`. Cookie-based refresh and logout require the `X-BrandCourt-CSRF: 1` header, which forces a
CORS preflight that only your allowed origins pass.

When the web app (`*.vercel.app`) and the API (`*.onrender.com`) are different sites, the cookie must be
`SameSite=None; Secure`. Safari, Brave and some Chrome settings block such third-party cookies, and a person
using them will be asked to sign in again after the 15-minute access token expires. The robust fix is to make
the API same-site with the web app:

1. Put the API on a subdomain of your own domain (for example `app.example.com` and `api.example.com`),
   or proxy `/api` through Vercel with a rewrite in `vercel.json`:
   `{ "source": "/api/:path*", "destination": "https://YOUR-API.onrender.com/api/:path*" }`
   and set `VITE_API_BASE_URL=/api`.
2. Set `REFRESH_COOKIE_SAMESITE=lax`.
3. If you proxy through Vercel, update `connect-src` in the CSP (`'self'` already covers it).

## Content-Security-Policy

`vercel.json` sets a strict CSP (scripts from `self` only). `connect-src` allows `https://*.onrender.com`.
If your API is on another host, change that value. The theme bootstrap script is the external file
`frontend/public/theme-init.js` so no inline script is needed.

## First deploy checklist

1. Create the Neon database (direct, non-pooled URL for migrations) and the R2 or S3 bucket.
2. Sync the Render blueprint, fill in the `sync: false` secrets.
3. Set `DEMO_RESET_ON_START=true` for the first deploy only, then back to `false`.
4. Deploy Vercel with `VITE_API_BASE_URL`.
5. Check `GET /api/health` and `GET /api/health/ready` (database and queue depth), then sign in with Demo.
6. Run the Playwright suite against the deployed URLs before announcing it.
