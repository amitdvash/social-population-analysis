from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# backend/src/config.py -> repo root is two levels up.
REPO_ROOT = Path(__file__).resolve().parents[2]

# The .env file sits at the repo root, shared with docker compose.
ENV_FILE = REPO_ROOT / ".env"

# The JWT_SECRET value in .env.example. It is public, so anyone with the repository could
# sign an admin session with it; it is accepted only for local development over HTTP.
EXAMPLE_JWT_SECRET = "local-development-only-not-a-real-secret"


class Settings(BaseSettings):
    """Environment-specific configuration, read from env vars and the root .env file."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    postgres_host: str
    postgres_port: int
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str

    # HS256 needs at least 32 bytes of key (RFC 7518); a short secret fails at start-up.
    jwt_secret: SecretStr = Field(min_length=32)
    # Browsers drop Secure cookies over plain HTTP, so local development turns it off.
    session_cookie_secure: bool = True

    data_dir: Path = REPO_ROOT / "data"
    duckdb_memory_limit: str = "2GB"

    @model_validator(mode="after")
    def reject_example_jwt_secret_outside_local_http(self) -> Self:
        # Secure cookies mean HTTPS, i.e. not a developer's machine.
        if self.session_cookie_secure and (
            self.jwt_secret.get_secret_value() == EXAMPLE_JWT_SECRET
        ):
            raise ValueError(
                "JWT_SECRET is the public .env.example value; generate a real one with "
                "`openssl rand -base64 48`"
            )
        return self

    @property
    def duckdb_temp_dir(self) -> Path:
        """Scratch directory for DuckDB's out-of-core spill during large sorts."""
        return self.data_dir / "duckdb_tmp"

    @property
    def database_url(self) -> URL:
        """SQLAlchemy URL for PostgreSQL through the psycopg driver."""
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


# Pyright has no pydantic plugin, so it treats the fields as required arguments.
settings = Settings()  # pyright: ignore[reportCallIssue]
