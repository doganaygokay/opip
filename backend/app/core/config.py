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
