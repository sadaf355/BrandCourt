from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(value: str) -> str:
    """Normalize provider PostgreSQL URLs for SQLAlchemy's asyncpg driver.

    Neon commonly supplies ``postgres://`` or ``postgresql://`` URLs with
    ``sslmode=require``. The application uses SQLAlchemy asyncio, so the
    driver scheme must be ``postgresql+asyncpg`` and asyncpg expects ``ssl``.
    """
    raw = value.strip()
    if not raw:
        return raw
    parsed = urlsplit(raw)
    scheme = parsed.scheme.lower()
    if scheme in {"postgres", "postgresql"}:
        scheme = "postgresql+asyncpg"
    elif scheme != "postgresql+asyncpg":
        return raw

    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    normalized_query: list[tuple[str, str]] = []
    for key, item in query_items:
        if key == "sslmode":
            normalized_query.append(("ssl", "require" if item in {"require", "verify-ca", "verify-full"} else item))
        elif key == "channel_binding":
            # libpq-only option; asyncpg negotiates channel binding itself.
            continue
        else:
            normalized_query.append((key, item))
    return urlunsplit((scheme, parsed.netloc, parsed.path, urlencode(normalized_query), parsed.fragment))


class Settings(BaseSettings):
    app_name: str = "BrandCourt API"
    app_env: str = "development"
    app_version: str = "2.0.0"
    api_prefix: str = "/api"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    database_url: str = "sqlite+aiosqlite:///./brandcourt.db"
    secret_key: str = "CHANGE_ME_TO_A_LONG_RANDOM_SECRET_BEFORE_DEPLOYMENT"
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_days: int = Field(default=30, ge=1, le=90)
    login_max_failures: int = Field(default=10, ge=1, le=100)
    login_window_minutes: int = Field(default=15, ge=1, le=1440)
    analyze_max_requests: int = Field(default=20, ge=1, le=1000)
    analyze_window_minutes: int = Field(default=10, ge=1, le=1440)
    ocr_confidence_threshold: float = Field(default=0.7, ge=0, le=1)
    upload_dir: str = "./uploads"
    storage_backend: str = "local"
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_region: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    job_worker_enabled: bool = False
    job_poll_seconds: float = Field(default=2.0, gt=0, le=60)
    job_lease_seconds: int = Field(default=60, ge=10, le=3600)
    job_heartbeat_seconds: int = Field(default=15, ge=1, le=600)
    job_max_attempts: int = Field(default=3, ge=1, le=20)
    job_timeout_seconds: int = Field(default=900, ge=1, le=86400)
    demo_login_enabled: bool = True
    demo_admin_email: str = "demo-admin@glowserum.com"
    demo_reset_on_start: bool = False
    model_mode: str = "deterministic"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_embedding_model: str = "nomic-embed-text"

    # --- API surface -------------------------------------------------------
    # Free-hosting demo only: lets production start with uploads on the container disk (lost on restart).
    allow_local_storage_in_production: bool = False
    # Re-seed the shared demo workspace every N hours (0 = off). DEMO_RESET_ON_START also resets on every boot.
    demo_reset_interval_hours: float = Field(default=0, ge=0, le=168)
    enable_api_docs: bool = False  # /docs, /redoc and /openapi.json stay off in production unless set

    # --- Auth cookies (refresh token travels in an HttpOnly cookie) ---------
    refresh_cookie_name: str = "bc_refresh"
    refresh_cookie_samesite: str = "lax"  # lax | strict | none (none is needed when API and web are on different sites)
    refresh_cookie_secure: bool | None = None  # None means secure in production only
    refresh_cookie_domain: str | None = None
    # When false the refresh token is only ever sent as a cookie, never in the JSON body.
    expose_refresh_token_in_body: bool = True

    # --- Observability -------------------------------------------------------
    log_format: str = "text"  # text | json
    log_level: str = "INFO"
    sentry_dsn: str | None = None
    sentry_environment: str | None = None
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0, le=1)

    # --- Per-IP rate limits on write requests (0 disables). In-memory per process. ---
    ip_write_limit_per_minute: int = Field(default=0, ge=0, le=100000)
    ip_auth_limit_per_minute: int = Field(default=0, ge=0, le=100000)

    # --- Transactional email -------------------------------------------------
    email_provider: str = "console"  # console | resend | smtp | disabled
    email_from: str = "BrandCourt <no-reply@localhost>"
    resend_api_key: str | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    app_public_url: str = "http://localhost:5173"

    # --- Retrieval embeddings (used only when a workspace enables model-assisted checks) ---
    embedding_provider: str = "ollama"  # ollama | openai (any OpenAI-compatible /embeddings endpoint)
    embedding_api_base_url: str | None = None
    embedding_api_key: str | None = None
    embedding_api_model: str = "text-embedding-3-small"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False)

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url_field(cls, value: str) -> str:
        return normalize_database_url(value)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = []
        for raw in str(value).split(","):
            origin = raw.strip()
            if not origin:
                continue
            origin = origin.rstrip("/")
            parsed = urlsplit(origin)
            if (
                origin == "*"
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError("CORS origins must be explicit HTTP(S) origins without paths or credentials.")
            origins.append(origin)
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.app_env.lower() == "production":
            if self.secret_key.startswith("CHANGE_ME") or len(self.secret_key.encode()) < 32:
                raise ValueError("Production requires a secret key of at least 32 bytes.")
            if not self.database_url.startswith("postgresql+asyncpg://"):
                raise ValueError("Production requires a PostgreSQL DATABASE_URL (Neon URLs are normalized automatically).")
            if self.storage_backend != "s3" and not self.allow_local_storage_in_production:
                raise ValueError("Production requires STORAGE_BACKEND=s3 so uploads survive container replacement.")
            if not self.allowed_origins or any("localhost" in origin or "127.0.0.1" in origin for origin in self.allowed_origins):
                raise ValueError("Production CORS_ORIGINS must contain the exact deployed frontend origin(s), not localhost.")
        return self

    @field_validator("storage_backend")
    @classmethod
    def validate_storage_backend(cls, value: str) -> str:
        backend = value.lower()
        if backend not in {"local", "s3"}:
            raise ValueError("STORAGE_BACKEND must be 'local' or 's3'.")
        return backend

    @model_validator(mode="after")
    def require_s3_bucket(self):
        if self.storage_backend == "s3" and not self.s3_bucket:
            raise ValueError("S3_BUCKET is required when STORAGE_BACKEND=s3.")
        if self.job_heartbeat_seconds >= self.job_lease_seconds:
            raise ValueError("JOB_HEARTBEAT_SECONDS must be less than JOB_LEASE_SECONDS.")
        return self

    @field_validator("refresh_cookie_samesite")
    @classmethod
    def validate_cookie_samesite(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("REFRESH_COOKIE_SAMESITE must be lax, strict or none.")
        return normalized

    @field_validator("log_format")
    @classmethod
    def validate_log_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"text", "json"}:
            raise ValueError("LOG_FORMAT must be text or json.")
        return normalized

    @field_validator("email_provider")
    @classmethod
    def validate_email_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"console", "resend", "smtp", "disabled"}:
            raise ValueError("EMAIL_PROVIDER must be console, resend, smtp or disabled.")
        return normalized

    @field_validator("embedding_provider")
    @classmethod
    def validate_embedding_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"ollama", "openai"}:
            raise ValueError("EMBEDDING_PROVIDER must be ollama or openai.")
        return normalized

    @model_validator(mode="after")
    def validate_phase2_settings(self):
        if self.refresh_cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("REFRESH_COOKIE_SAMESITE=none requires a Secure cookie (REFRESH_COOKIE_SECURE=true or APP_ENV=production).")
        if self.embedding_provider == "openai" and not (self.embedding_api_base_url and self.embedding_api_key):
            raise ValueError("EMBEDDING_PROVIDER=openai requires EMBEDDING_API_BASE_URL and EMBEDDING_API_KEY.")
        if self.email_provider == "resend" and not self.resend_api_key:
            raise ValueError("EMAIL_PROVIDER=resend requires RESEND_API_KEY.")
        if self.email_provider == "smtp" and not self.smtp_host:
            raise ValueError("EMAIL_PROVIDER=smtp requires SMTP_HOST.")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def cookie_secure(self) -> bool:
        if self.refresh_cookie_secure is not None:
            return self.refresh_cookie_secure
        return self.is_production

    @property
    def docs_enabled(self) -> bool:
        return self.enable_api_docs or not self.is_production

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
