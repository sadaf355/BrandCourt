"""End-to-end smoke test against a running BrandCourt API (local or deployed). Standard library only.

    python -m scripts.smoke_test https://your-site.vercel.app/api        # through the Vercel proxy
    python -m scripts.smoke_test http://localhost:8000/api

Checks: health, readiness, demo sign-in and cookie flags, refresh via cookie, demo guard, a full review
(create, analyse, poll job, read findings). Exit code is 0 only when every check passes.
Cold free hosting can take about a minute for the first call, so the first request retries.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

PASS, FAIL = "PASS", "FAIL"
results: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, detail: str = "") -> bool:
    results.append((PASS if ok else FAIL, name, detail))
    print(f"[{PASS if ok else FAIL}] {name}" + (f"  ({detail})" if detail else ""), flush=True)
    return ok


def call(base: str, method: str, path: str, *, token: str | None = None, body: dict | None = None,
         headers: dict | None = None, timeout: float = 70.0):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)
    request.add_header("Accept", "application/json")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode() or "null"
            return response.status, json.loads(raw), response.headers
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode() or "null"
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"raw": raw[:200]}
        return exc.code, parsed, exc.headers


def wait_for_health(base: str, budget: float = 150.0) -> bool:
    started = time.time()
    while time.time() - started < budget:
        try:
            status, _body, _h = call(base, "GET", "/health", timeout=20)
            if status == 200:
                return True
        except Exception:  # noqa: BLE001 - still waking up
            pass
        print("  waiting for the server to wake up...", flush=True)
        time.sleep(5)
    return False


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    base = argv[1]
    t0 = time.time()
    if not record("health responds (waits for cold start)", wait_for_health(base), f"{time.time() - t0:.0f}s"):
        return 1

    status, body, _ = call(base, "GET", "/health")
    record("health says ok", status == 200 and body.get("status") == "ok", str(body)[:80])
    status, body, _ = call(base, "GET", "/health/ready")
    record("readiness reports database and queue", status == 200 and "queue" in body, str(body)[:120])

    status, body, headers = call(base, "POST", "/auth/demo-login", body={"role": "admin"})
    if not record("demo login works", status == 200 and bool(body.get("access_token")), f"HTTP {status}"):
        return 1
    token = body["access_token"]
    cookie = headers.get("Set-Cookie", "") or ""
    record("refresh token is an HttpOnly cookie", "httponly" in cookie.lower() and "bc_refresh=" in cookie)
    record("refresh token is not in the JSON body (production setting)", body.get("refresh_token") in (None, ""),
           "visible in body; set EXPOSE_REFRESH_TOKEN_IN_BODY=false" if body.get("refresh_token") else "")

    cookie_value = cookie.split(";", 1)[0] if cookie else ""
    if cookie_value:
        status, body2, _ = call(base, "POST", "/auth/refresh", headers={"Cookie": cookie_value, "X-BrandCourt-CSRF": "1"})
        record("session refresh through the cookie works", status == 200 and bool(body2.get("access_token")), f"HTTP {status}")
        status, _b, _ = call(base, "POST", "/auth/refresh", headers={"Cookie": cookie_value})
        record("cookie refresh without the CSRF header is rejected", status == 403, f"HTTP {status}")

    status, me, _ = call(base, "GET", "/me", token=token)
    record("signed-in user can be read", status == 200 and me.get("role") == "admin")

    for label, method, path, payload in (
        ("demo blocks invitations", "POST", "/team/invitations", {"email": "smoke@example.com", "role": "creator"}),
        ("demo blocks API keys", "POST", "/api-keys", {"name": "smoke test key"}),
        ("demo blocks webhooks", "POST", "/webhooks", {"url": "https://example.com/h", "events": ["review.completed"]}),
    ):
        status, _b, _ = call(base, method, path, token=token, body=payload)
        record(label, status == 403, f"HTTP {status}")

    status, item, _ = call(base, "POST", "/content", token=token, body={
        "title": "Smoke test post", "channel": "instagram",
        "caption": "GlowSerum is India's #1 serum and cures acne in 7 days!",
    })
    if not record("review item is created", status == 201 and bool(item.get("id")), f"HTTP {status}"):
        return 1
    status, job, _ = call(base, "POST", f"/content/{item['id']}/analyze", token=token, body={})
    if not record("analysis is queued", status == 202 and bool(job.get("job_id")), f"HTTP {status}"):
        return 1

    final = None
    for _ in range(60):
        status, state, _ = call(base, "GET", f"/jobs/{job['job_id']}", token=token)
        if state.get("status") in {"completed", "failed"}:
            final = state
            break
        time.sleep(2)
    record("analysis job completes within 2 minutes", bool(final) and final.get("status") == "completed", str(final)[:100])

    status, findings, _ = call(base, "GET", f"/content/{item['id']}/findings", token=token)
    rows = findings if isinstance(findings, list) else findings.get("findings", []) if isinstance(findings, dict) else []
    record("risky claims produce findings", status == 200 and len(rows) > 0, f"{len(rows)} findings")
    with_evidence = [row for row in rows if row.get("evidence")]
    record("findings carry evidence", bool(rows) and len(with_evidence) > 0, f"{len(with_evidence)} of {len(rows)}")

    failed = [r for r in results if r[0] == FAIL]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed in {time.time() - t0:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
