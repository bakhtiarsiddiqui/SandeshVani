import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_CSRF_SECRETS = {
    "",
    "change-me",
    "changeme",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SandeshVani"
    app_env: str = "production"
    deployment_environment: Literal["development", "production"] = "production"
    enable_local_mail_sink: bool = False
    # Local-only SMTP delivery for the Mailpit development inbox
    dev_mail_smtp_host: str = ""
    dev_mail_smtp_port: int = Field(default=1025, gt=0, le=65535)
    dev_mail_smtp_starttls: bool = False
    dev_mail_smtp_username: str = ""
    dev_mail_smtp_password: str = ""
    dev_mail_from: str = "no-reply@sandeshvani.local"
    # Production transactional email (Resend)
    ai_embedded_worker: bool = True
    gmail_client_id: str = ""
    gmail_client_secret: str = Field(default="", repr=False)
    gmail_redirect_uri: str = ""
    gmail_token_key: str = Field(default="", repr=False)
    gmail_live_enabled: bool = False
    resend_api_key: str = ""
    auth_email_from: str = ""
    frontend_base_url: str = "https://sandeshvani.vercel.app"
    auth_recovery_email_limit: int = Field(default=5, gt=0)
    auth_recovery_ip_limit: int = Field(default=30, gt=0)
    auth_recovery_rate_window_seconds: int = Field(default=900, gt=0)
    auth_login_email_limit: int = Field(default=5, gt=0)
    auth_login_ip_limit: int = Field(default=30, gt=0)
    auth_login_rate_window_seconds: int = Field(default=900, gt=0)
    audience_import_storage_dir: Path = Path("./var/private/audience-imports")
    audience_import_max_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    audience_import_max_rows: int = Field(default=100_000, gt=0)
    audience_import_chunk_size: int = Field(default=500, gt=0, le=5000)
    audience_import_worker_lease_seconds: int = Field(default=120, gt=0, le=3600)
    audience_import_retention_days: int = Field(default=30, gt=0, le=3650)
    api_v1_prefix: str = "/api/v1"
    version: str = "0.1.0"

    # Runtime database — used by FastAPI
    database_url: str = ""
    postgres_db: str = "sandeshvani"
    postgres_user: str = "sandeshvani_app"
    postgres_password: str = Field(default="", repr=False)
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Migration database — used exclusively by Alembic
    migration_database_url: str = ""
    migration_database_role: str = ""

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT / Cryptography Configuration
    # Supported algorithms: RS256 (RSA 2048+), EdDSA (Ed25519)
    # The decision between RS256 and EdDSA is configurable pending key-management review
    jwt_algorithm: str = "RS256"
    jwt_private_key_pem: str = ""
    jwt_public_key_pem: str = ""
    jwt_issuer: str = "sandeshvani-api"
    jwt_audience: str = "sandeshvani-api"
    access_token_expire_minutes: int = 10
    refresh_token_expire_days: int = 7

    # Cookie & CSRF Security
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_domain: str | None = None
    csrf_secret: str = Field(default="", repr=False)

    # CORS
    allowed_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:3000",
    ]

    @model_validator(mode="after")
    def validate_security_configuration(self):
        self.jwt_algorithm = self.jwt_algorithm.upper()
        self.cookie_samesite = self.cookie_samesite.lower()
        if self.jwt_algorithm not in {"RS256", "EDDSA"}:
            raise ValueError("JWT_ALGORITHM must be RS256 or EDDSA")
        if self.cookie_samesite not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE must be lax, strict, or none")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("SameSite=None cookies require COOKIE_SECURE=true")
        if self.deployment_environment == "production":
            if self.app_env == "local":
                raise ValueError("APP_ENV=local is not allowed in production")
            self._validate_jwt_key_pair()
            if (
                self.csrf_secret.strip().lower() in _INSECURE_CSRF_SECRETS
                or self.csrf_secret.strip().lower().startswith("dev_csrf_")
                or len(self.csrf_secret.encode()) < 32
            ):
                raise ValueError(
                    "CSRF_SECRET must be a configured secret of at least 32 bytes "
                    "in production"
                )
            if not self.cookie_secure:
                raise ValueError(
                    "Production cookies require COOKIE_SECURE=true and a valid "
                    "COOKIE_SAMESITE policy"
                )
            self._validate_production_origins()
            if self.enable_local_mail_sink:
                raise ValueError(
                    "ENABLE_LOCAL_MAIL_SINK must be disabled in production"
                )
        elif not self.csrf_secret or self.csrf_secret == "<generate-random-secret>":
            self.csrf_secret = secrets.token_urlsafe(32)
        return self

    def _validate_jwt_key_pair(self) -> None:
        """Reject invalid or algorithm-incompatible production signing keys."""
        if not self.jwt_private_key_pem.strip() or not self.jwt_public_key_pem.strip():
            raise ValueError("JWT private and public keys are required in production")
        try:
            private_key = serialization.load_pem_private_key(
                self.jwt_private_key_pem.encode("utf-8"), password=None
            )
            public_key = serialization.load_pem_public_key(
                self.jwt_public_key_pem.encode("utf-8")
            )
        except (TypeError, ValueError) as err:
            raise ValueError("JWT signing keys are not valid PEM keys") from err

        if self.jwt_algorithm == "RS256":
            expected_type = rsa.RSAPrivateKey
            expected_public_type = rsa.RSAPublicKey
        else:
            expected_type = ed25519.Ed25519PrivateKey
            expected_public_type = ed25519.Ed25519PublicKey
        if not isinstance(private_key, expected_type) or not isinstance(
            public_key, expected_public_type
        ):
            raise ValueError("JWT signing keys do not match JWT_ALGORITHM")
        if self.jwt_algorithm == "RS256" and private_key.key_size < 2048:
            raise ValueError("RS256 private key must be at least 2048 bits")
        derived_public = private_key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        configured_public = public_key.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        if derived_public != configured_public:
            raise ValueError("JWT private and public keys are not a matching pair")

    def _validate_production_origins(self) -> None:
        if not self.allowed_origins:
            raise ValueError(
                "ALLOWED_ORIGINS must contain at least one HTTPS origin in production"
            )
        for origin in self.allowed_origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme != "https"
                or not parsed.netloc
                or parsed.username
                or parsed.password
                or parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "ALLOWED_ORIGINS must contain exact HTTPS origins in production"
                )

    @property
    def is_auth_email_delivery_configured(self) -> bool:
        if self.is_local_mail_sink_enabled:
            return True
        return bool(
            self.resend_api_key.strip()
            and self.auth_email_from.strip()
            and self.frontend_base_url.startswith("https://")
        )

    @property
    def is_local_development(self) -> bool:
        return self.app_env == "local"

    @property
    def is_local_mail_sink_enabled(self) -> bool:
        return (
            self.deployment_environment == "development"
            and self.is_local_development
            and self.enable_local_mail_sink
        )

    def get_database_url(self) -> str:
        """Return the restricted runtime database URL."""
        if self.database_url:
            return self.database_url

        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    def get_migration_database_url(self) -> str:
        """Return the dedicated Alembic migration database URL."""
        if not self.migration_database_url:
            raise ValueError("MIGRATION_DATABASE_URL must be configured for Alembic")

        return self.migration_database_url

    def get_migration_database_role(self) -> str | None:
        """Return a validated optional role for migration-only SET LOCAL ROLE."""
        role = self.migration_database_role.strip()
        if not role:
            return None
        if not role.replace("_", "").isalnum() or role[0].isdigit():
            raise ValueError(
                "MIGRATION_DATABASE_ROLE must be a simple PostgreSQL role name"
            )
        return role


@lru_cache
def get_settings() -> Settings:
    return Settings()
