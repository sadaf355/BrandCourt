"""Small in-memory fixed-window limiter used as a coarse per-IP guard on write requests.

It is per process, so it is a first line of defence against bursts and scripted abuse, not a
replacement for the database-backed login and analysis limits that already exist.
"""
from __future__ import annotations

import time


class FixedWindowLimiter:
    def __init__(self, window_seconds: int = 60, max_keys: int = 50_000):
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._windows: dict[str, tuple[float, int]] = {}

    def hit(self, key: str, limit: int, now: float | None = None) -> tuple[bool, int]:
        """Count one request. Returns (allowed, retry_after_seconds)."""
        if limit <= 0:
            return True, 0
        current = time.monotonic() if now is None else now
        started, count = self._windows.get(key, (current, 0))
        if current - started >= self.window_seconds:
            started, count = current, 0
        count += 1
        self._windows[key] = (started, count)
        if len(self._windows) > self.max_keys:
            self._prune(current)
        if count > limit:
            return False, max(1, int(self.window_seconds - (current - started)))
        return True, 0

    def _prune(self, current: float) -> None:
        stale = [k for k, (started, _) in self._windows.items() if current - started >= self.window_seconds]
        for key in stale:
            self._windows.pop(key, None)
        if len(self._windows) > self.max_keys:
            # Still too many live keys: drop the oldest half rather than grow without bound.
            ordered = sorted(self._windows.items(), key=lambda item: item[1][0])
            for key, _ in ordered[: len(ordered) // 2]:
                self._windows.pop(key, None)

    def reset(self) -> None:
        self._windows.clear()


ip_limiter = FixedWindowLimiter()
