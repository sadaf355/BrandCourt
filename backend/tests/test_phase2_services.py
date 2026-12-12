import asyncio

import httpx
import pytest

from app.core.config import Settings
from app.core.ip_rate_limit import FixedWindowLimiter
from app.services import email as email_service
from app.services.semantic_retrieval import (
    OpenAICompatibleEmbeddingProvider,
    cosine,
    embedding_provider_for,
    openai_compatible_embeddings,
)


def test_ip_limiter_blocks_after_limit_and_resets_after_window():
    limiter = FixedWindowLimiter(window_seconds=60)
    assert all(limiter.hit("ip", 3, now=100.0)[0] for _ in range(3))
    allowed, retry_after = limiter.hit("ip", 3, now=101.0)
    assert allowed is False and 1 <= retry_after <= 60
    assert limiter.hit("ip", 3, now=161.0)[0] is True  # new window
    assert limiter.hit("other", 3, now=101.0)[0] is True  # keys are independent


def test_ip_limiter_zero_limit_disables_and_memory_is_bounded():
    limiter = FixedWindowLimiter(window_seconds=60, max_keys=10)
    assert limiter.hit("ip", 0)[0] is True
    for index in range(100):
        limiter.hit(f"ip-{index}", 5, now=10.0)
    assert len(limiter._windows) <= 10


def test_cosine_never_scores_vectors_of_different_size():
    assert cosine([1.0, 0.0], [1.0, 0.0, 0.0]) == 0.0
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)


def test_openai_compatible_embeddings_normalise_and_keep_order():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/embeddings")
        assert request.headers["authorization"] == "Bearer key"
        return httpx.Response(200, json={"data": [
            {"index": 1, "embedding": [0.0, 2.0]},
            {"index": 0, "embedding": [3.0, 4.0]},
        ]})

    result = asyncio.run(openai_compatible_embeddings(
        ["a", "b"], "https://example.test/v1", "key", "m", transport=httpx.MockTransport(handler)
    ))
    assert result["status"] == "completed"
    assert result["embeddings"][0] == pytest.approx([0.6, 0.8])
    assert result["embeddings"][1] == pytest.approx([0.0, 1.0])


def test_openai_compatible_embeddings_fail_closed():
    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    def mismatched(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0]}]})

    for handler in (broken, mismatched):
        result = asyncio.run(openai_compatible_embeddings(
            ["a", "b"], "https://example.test/v1", "key", "m", transport=httpx.MockTransport(handler)
        ))
        assert result["status"] == "needs_human_review"
        assert "embeddings" not in result


def test_provider_selection_defaults_to_local_behaviour():
    assert embedding_provider_for("deterministic", "http://o", "m").name != "openai"
    assert embedding_provider_for("ollama", "http://o", "m").name == "ollama"
    hosted = embedding_provider_for(
        "ollama", "http://o", "m", provider="openai", api_base_url="https://x/v1", api_key="k", api_model="e"
    )
    assert isinstance(hosted, OpenAICompatibleEmbeddingProvider)


def test_settings_reject_unsafe_combinations():
    base = {"secret_key": "x" * 40}
    with pytest.raises(ValueError):
        Settings(_env_file=None, refresh_cookie_samesite="none", refresh_cookie_secure=False, **base)
    with pytest.raises(ValueError):
        Settings(_env_file=None, embedding_provider="openai", **base)
    with pytest.raises(ValueError):
        Settings(_env_file=None, email_provider="resend", **base)
    ok = Settings(_env_file=None, refresh_cookie_samesite="none", refresh_cookie_secure=True, **base)
    assert ok.cookie_secure is True


def test_docs_are_hidden_in_production_unless_enabled():
    assert Settings(_env_file=None, app_env="development").docs_enabled is True
    assert Settings.model_construct(app_env="production", enable_api_docs=False).docs_enabled is False
    assert Settings.model_construct(app_env="production", enable_api_docs=True).docs_enabled is True


def test_resend_email_posts_to_provider_and_failures_return_false(monkeypatch):
    monkeypatch.setattr(email_service.settings, "email_provider", "resend")
    monkeypatch.setattr(email_service.settings, "resend_api_key", "re_test")
    seen = {}

    def ok(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"id": "1"})

    assert asyncio.run(email_service.send_email("a@b.co", "s", "t", transport=httpx.MockTransport(ok))) is True
    assert seen["auth"] == "Bearer re_test"

    def fail(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    assert asyncio.run(email_service.send_email("a@b.co", "s", "t", transport=httpx.MockTransport(fail))) is False


def test_email_disabled_and_console_do_not_raise(monkeypatch):
    monkeypatch.setattr(email_service.settings, "email_provider", "disabled")
    assert asyncio.run(email_service.send_email("a@b.co", "s", "t")) is False
    monkeypatch.setattr(email_service.settings, "email_provider", "console")
    assert asyncio.run(email_service.send_email("a@b.co", "s", "t")) is True


def test_fact_expiry_digest_escapes_html():
    subject, text, html_body = email_service.fact_expiry_digest("Acme <b>", [("Fact <x>", "ends & done")])
    assert "1 approved fact update " in subject
    assert "&lt;x&gt;" in html_body and "&amp;" in html_body and "<x>" not in html_body
    assert "Fact <x>" in text
