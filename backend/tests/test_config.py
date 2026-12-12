from app.core.config import normalize_database_url


def test_normalize_neon_postgres_url_and_sslmode():
    value = "postgres://user:pass@host.example/db?sslmode=require&channel_binding=require"
    assert normalize_database_url(value) == (
        "postgresql+asyncpg://user:pass@host.example/db?ssl=require"
    )


def test_normalize_postgresql_url_without_query():
    assert normalize_database_url("postgresql://user:pass@host/db") == (
        "postgresql+asyncpg://user:pass@host/db"
    )


def test_leave_sqlite_url_unchanged():
    value = "sqlite+aiosqlite:///./brandcourt.db"
    assert normalize_database_url(value) == value


def test_normalize_neon_postgresql_url_for_asyncpg():
    import asyncpg.connect_utils as cu
    from sqlalchemy.ext.asyncio import create_async_engine
    from app.core.config import Settings

    raw = "postgresql://user:pass@ep-xxx.region.aws.neon.tech/db?sslmode=require&channel_binding=require"
    normalized = normalize_database_url(raw)
    assert normalized == "postgresql+asyncpg://user:pass@ep-xxx.region.aws.neon.tech/db?ssl=require"

    settings = Settings(_env_file=None, database_url=raw)
    assert settings.database_url == normalized

    engine = create_async_engine(settings.database_url)
    try:
        args, kwargs = engine.dialect.create_connect_args(engine.url)
        assert args == []
        assert kwargs["host"] == "ep-xxx.region.aws.neon.tech"
        assert kwargs["database"] == "db"
        assert kwargs["ssl"] == "require"
        assert "sslmode" not in kwargs
        assert "channel_binding" not in kwargs

        _, params = cu._parse_connect_dsn_and_args(
            dsn=None,
            host=kwargs["host"],
            port=kwargs.get("port"),
            user=kwargs["user"],
            password=kwargs["password"],
            passfile=None,
            database=kwargs["database"],
            ssl=kwargs["ssl"],
            service=None,
            servicefile=None,
            direct_tls=False,
            server_settings=None,
            target_session_attrs=None,
            krbsrvname=None,
            gsslib=None,
        )
        assert params.ssl is not None
    finally:
        engine.sync_engine.dispose()


def test_documented_access_token_setting_is_within_supported_range():
    from pydantic import ValidationError
    from app.core.config import Settings

    assert Settings(_env_file=None, access_token_minutes=30).access_token_minutes == 30
    try:
        Settings(_env_file=None, access_token_minutes=720)
    except ValidationError:
        pass
    else:
        raise AssertionError("ACCESS_TOKEN_MINUTES above 60 must be rejected")
