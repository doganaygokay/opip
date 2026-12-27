"""Application settings, read from OPIP_* environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPIP_", extra="ignore")

    environment: Literal["local", "test", "nonprod", "prod"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Host names accepted in requests; blocks DNS rebinding against the local API.
    allowed_hosts: list[str] = ["localhost", "127.0.0.1", "backend"]

    # Container paths. Folder sources must be inside import_dir.
    import_dir: Path = Path("/data/incoming")
    synthetic_dir: Path = Path("/data/synthetic")
    ground_truth_dir: Path = Path("/data/ground_truth")

    import_max_file_bytes: int = 512 * 1024**2
    import_max_uncompressed_bytes: int = 8 * 1024**3
    import_max_invalid_ratio: float = Field(default=0.2, ge=0, le=1)
    synthetic_max_records: int = 15_000_000

    db_host: str = "localhost"
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = "opip"
    db_user: str = "opip"
    db_password: SecretStr
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_connect_timeout_seconds: int = Field(default=3, ge=1, le=60)
    db_statement_timeout_ms: int = Field(default=30_000, ge=100)

    # Login (ADR 013). "none": no login, everyone may do everything; only for local use.
    auth_mode: Literal["none", "ldap"] = "none"
    # User names (as typed at login) that are always administrators, so access can be set up and
    # cannot be lost. Kept in a Secret, not in Git.
    auth_admin_users: list[str] = []
    session_hours: float = Field(default=12, gt=0, le=168)
    session_idle_minutes: int = Field(default=120, ge=5, le=10080)
    # Browsers send Secure cookies over HTTPS and to http://localhost only.
    cookie_secure: bool = True
    login_max_failures: int = Field(default=5, ge=1, le=100)
    login_lock_minutes: int = Field(default=15, ge=1, le=1440)

    ldap_url: str | None = None  # ldaps://host:636, or ldap://host:389 with ldap_start_tls
    ldap_start_tls: bool = False
    ldap_validate_certs: bool = True
    ldap_ca_file: Path | None = None
    ldap_bind_dn: str | None = None
    ldap_bind_password: SecretStr | None = None
    ldap_base_dn: str = ""
    ldap_group_base_dn: str | None = None
    ldap_user_filter: str = "(&(objectClass=user)(sAMAccountName={username}))"
    ldap_display_name_attribute: str = "displayName"
    ldap_email_attribute: str = "mail"
    ldap_group_attribute: str = "memberOf"
    # Active Directory only: also groups the user belongs to through other groups.
    ldap_nested_groups: bool = True
    ldap_timeout_seconds: int = Field(default=5, ge=1, le=60)
    # Shown on the login page; given at deployment, never kept in Git (the repository is public).
    brand_name: str | None = Field(default=None, max_length=80)
    # A PNG, SVG or WebP of at most 512 KiB, e.g. from a ConfigMap; served at /api/v1/auth/logo.
    brand_logo_file: Path | None = None

    def login_problem(self) -> str | None:
        """Why the API must not start with these login settings. Workers do not check this."""
        if self.environment in ("nonprod", "prod") and self.auth_mode == "none":
            return "OPIP_AUTH_MODE must be ldap outside local and test environments"
        if self.auth_mode == "ldap" and not (self.ldap_url and self.ldap_base_dn):
            return "LDAP login needs OPIP_LDAP_URL and OPIP_LDAP_BASE_DN"
        return None

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
