"""Stand-alone review worker.

Run it as its own always-on service so review jobs keep running while the API restarts or sleeps:

    python -m app.worker_main

It uses the same database-backed queue (leases, heartbeats, retries) as the in-process worker and
also runs the daily fact-expiry job. Set JOB_WORKER_ENABLED=false on the API service when you run it.
"""
from __future__ import annotations

import asyncio
import logging
import signal

from app.core.observability import init_sentry, setup_logging


async def _run() -> None:
    from app.core.job_worker import worker_loop

    logger = logging.getLogger("brandcourt.worker")
    task = asyncio.create_task(worker_loop(), name="brandcourt-review-worker")
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, task.cancel)
        except NotImplementedError:  # Windows
            pass
    logger.info("worker.started")
    try:
        await task
    except asyncio.CancelledError:
        logger.info("worker.stopped")


def main() -> None:
    setup_logging()
    init_sentry()
    asyncio.run(_run())


if __name__ == "__main__":
    main()
