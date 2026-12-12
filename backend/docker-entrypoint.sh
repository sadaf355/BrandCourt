#!/bin/sh
# One image, several roles. Choose with SERVICE_ROLE: api (default), worker, migrate, expiry.
set -e
ROLE="${SERVICE_ROLE:-api}"

case "$ROLE" in
  api)
    # Migrations run on start by default. In production set RUN_MIGRATIONS_ON_START=false and run
    # "alembic upgrade head" as a release step instead (see docs/OPERATIONS.md).
    if [ "${RUN_MIGRATIONS_ON_START:-true}" = "true" ]; then
      alembic upgrade head
    fi
    exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
    ;;
  worker)
    exec python -m app.worker_main
    ;;
  migrate)
    exec alembic upgrade head
    ;;
  expiry)
    exec python -m scripts.expire_facts --watch
    ;;
  *)
    echo "Unknown SERVICE_ROLE: $ROLE (expected api, worker, migrate or expiry)" >&2
    exit 1
    ;;
esac
