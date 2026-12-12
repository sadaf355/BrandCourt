def _login(api_client):
    return api_client(
        "POST",
        "/api/auth/login",
        json={"email": "creator-1@example.com", "password": "test-password-123"},
    )


def test_login_sets_httponly_refresh_cookie(api_client, workspace_users):
    response = _login(api_client)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "bc_refresh=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/auth" in cookie


def test_refresh_accepts_cookie_only_with_csrf_header(api_client, workspace_users):
    token = _login(api_client).json()["refresh_token"]
    cookie = {"Cookie": f"bc_refresh={token}"}

    missing_header = api_client("POST", "/api/auth/refresh", headers=cookie)
    assert missing_header.status_code == 403

    ok = api_client("POST", "/api/auth/refresh", headers={**cookie, "X-BrandCourt-CSRF": "1"})
    assert ok.status_code == 200
    assert ok.json()["access_token"]
    assert "bc_refresh=" in ok.headers["set-cookie"]


def test_refresh_without_any_token_is_unauthorized(api_client, workspace_users):
    assert api_client("POST", "/api/auth/refresh").status_code == 401


def test_logout_clears_cookie_and_revokes_token(api_client, workspace_users):
    token = _login(api_client).json()["refresh_token"]
    headers = {"Cookie": f"bc_refresh={token}", "X-BrandCourt-CSRF": "1"}
    out = api_client("POST", "/api/auth/logout", headers=headers)
    assert out.status_code == 200
    assert "bc_refresh=" in out.headers["set-cookie"]
    again = api_client("POST", "/api/auth/refresh", headers=headers)
    assert again.status_code == 401


def test_responses_carry_request_id_and_security_headers(api_client):
    response = api_client("GET", "/api/health", headers={"X-Request-ID": "trace-abc-12345"})
    assert response.headers["X-Request-ID"] == "trace-abc-12345"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    generated = api_client("GET", "/api/health")
    assert len(generated.headers["X-Request-ID"]) >= 8


def test_unsafe_request_id_is_replaced(api_client):
    response = api_client("GET", "/api/health", headers={"X-Request-ID": "bad id\twith spaces"})
    assert " " not in response.headers["X-Request-ID"]


def test_readiness_reports_queue_depth(api_client):
    response = api_client("GET", "/api/health/ready")
    assert response.status_code in (200, 503)
    body = response.json()
    assert "queue" in body and "database" in body
