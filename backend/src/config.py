from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# The .env file sits at the repo root, shared with docker compose.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Environment-specific configuration, read from env vars and the root .env file."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    postgres_host: str
    postgres_port: int
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str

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
