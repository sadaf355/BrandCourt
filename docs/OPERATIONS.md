# Operations runbook

## Monitoring

| What | How |
|---|---|
| Is it up? | Point an uptime monitor (UptimeRobot, Better Stack) at `/api/health` |
| Is the queue healthy? | `GET /api/health/ready` returns `queue.queued`, `queue.running`, `queue.failed` and `oldest_queued_age_seconds`. Alert when the oldest queued job is older than about 120 seconds, or when `failed` keeps rising |
| Errors | Set `SENTRY_DSN` on the API and worker. PII is not sent |
| Logs | `LOG_FORMAT=json` writes one JSON line per request with `request_id`, `status`, `duration_ms`. Every response carries `X-Request-ID`; ask users for it when they report a problem |

## Migrations

Production runs `alembic upgrade head` as the Render `preDeployCommand`, so a migration failure stops the
deploy before new code serves traffic. Rules for writing migrations: make them backwards compatible with the
previous release (add columns as nullable, drop columns one release later). Roll back by redeploying the previous
image; only run `alembic downgrade` if the migration is known to be reversible.

## Backups

Use Neon point-in-time recovery (set the retention window you are willing to restore from). Object storage
holds uploaded guidelines, images and reports: enable bucket versioning.

### Restore drill (do this once before launch, then quarterly)

1. In Neon, create a branch from a time before the "incident".
2. Point a staging API at that branch (`DATABASE_URL`) with `RUN_MIGRATIONS_ON_START=false`.
3. Check `/api/health/ready`, sign in, open a recent review and download its PDF report.
4. Write down how long it took and what was missing. Delete the branch.

## Common incidents

| Symptom | Likely cause and fix |
|---|---|
| Reviews stay "queued" | Worker not running. Check the worker service, or `JOB_WORKER_ENABLED` on the API when no separate worker exists |
| Jobs fail repeatedly | Look up the job error in the audit trail and Sentry. Image jobs: confirm Tesseract is installed in the image |
| Many 429 responses | Per-IP limits (`IP_*_LIMIT_PER_MINUTE`) hit by a shared office network. Raise the limit |
| Users signed out after 15 minutes | Cookies blocked cross-site. See the sign-in cookies section in DEPLOYMENT.md |
| Cold start of about a minute | Free tier sleeping. Use the paid layout or the keep-alive workflow |

## Dependency hygiene

Dependabot opens weekly pull requests. CI runs `pip-audit` and `npm audit` as report-only jobs; review them
and fix high severity items. To pin exact Python versions with hashes run, from `backend/`:
`pip-compile --generate-hashes -o requirements.lock requirements.txt` on a machine with network access, and
install production images from the lock file.
