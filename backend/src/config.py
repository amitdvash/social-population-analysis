from enum import StrEnum
from pathlib import Path
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

# backend/src/config.py -> repo root is two levels up.
REPO_ROOT = Path(__file__).resolve().parents[2]

# The .env file sits at the repo root, shared with docker compose.
ENV_FILE = REPO_ROOT / ".env"

# The JWT_SECRET value in .env.example. It is public, so anyone with the repository could
# sign an admin session with it; it is accepted only for local development over HTTP.
EXAMPLE_JWT_SECRET = "local-development-only-not-a-real-secret"
# The API_KEYS_SECRET value in .env.example. It is public, so users' keys encrypted with it
# would be readable to anyone who gets a database dump.
EXAMPLE_API_KEYS_SECRET = "local-development-only-not-a-real-api-keys-secret"
API_KEYS_SECRET_MIN_LENGTH = 32
# The POSTGRES_APP_PASSWORD value in .env.example, public for the JWT secret's reason.
EXAMPLE_POSTGRES_APP_PASSWORD = "app"


class Environment(StrEnum):
    DEVELOPMENT = "development"
    PRODUCTION = "production"


class UpdateChannel(StrEnum):
    RELEASES = "releases"
    MAIN = "main"


class LLMModel(BaseModel):
    """A local model researchers may choose for a run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # A name in clients.llm.registry.PROVIDERS.
    provider: str
    model: str
    label: str


class Settings(BaseSettings):
    """Environment-specific configuration, read from env vars and the root .env file."""

    # hide_input_in_errors: a validation error would otherwise print every setting it
    # was given, secrets included, into the start-up log.
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True)

    postgres_host: str
    postgres_port: int
    postgres_db: str
    # The app connects as its own non-superuser role (infra/db/create-app-role.sh), never
    # as the superuser in POSTGRES_USER, whose password docker compose keeps from it.
    postgres_app_user: str
    postgres_app_password: SecretStr

    redis_host: str
    redis_port: int

    # docker-compose.prod.yml sets production on every backend service, which overrides
    # .env, so copying .env.example to the server cannot switch the checks below off.
    environment: Environment = Environment.DEVELOPMENT

    # What `git describe` said when the image was built (backend/Dockerfile). Empty in development.
    app_version: str = ""
    # What ./setup.sh updates to. New versions are announced only to who updates to them.
    update_channel: UpdateChannel = UpdateChannel.RELEASES

    # HS256 needs at least 32 bytes of key (RFC 7518); a short secret fails at start-up.
    jwt_secret: SecretStr = Field(min_length=32)
    # Browsers drop Secure cookies over plain HTTP, so local development turns it off.
    session_cookie_secure: bool = True

    # Encrypts the users' LLM API keys (accounts/security.py). Required: the empty default only
    # lets the validator below explain how to set it.
    api_keys_secret: SecretStr = Field(default=SecretStr(""), validate_default=True)

    ollama_url: str = "http://127.0.0.1:11434"
    # Ollama counts the cores of the whole host, also in a container that may use only some of
    # them. 0 lets it choose.
    ollama_num_threads: int = Field(default=0, ge=0)
    # Requests the local model answers at the same time, for all runs together. The ollama service
    # reads the same variable, and gives each one its own context memory.
    ollama_num_parallel: int = Field(default=1, ge=1)
    # In the environment, a JSON list.
    llm_models: list[LLMModel] = [
        LLMModel(provider="ollama", model="llama3.1:8b", label="Llama 3.1 8B (local)")
    ]

    # The outside providers users may send posts to with their own key, by their names in
    # clients.llm.registry.PROVIDERS. Empty: no post leaves the server. In the environment,
    # names separated by commas.
    llm_providers: Annotated[list[str], NoDecode] = []
    # Requests one run may have at an outside provider at the same time. A run on a free plan
    # always sends one at a time.
    llm_parallel_requests: int = Field(default=8, ge=1)

    data_dir: Path = REPO_ROOT / "data"
    duckdb_memory_limit: str = "2GB"

    # Layout: <models_dir>/<org>/<name>/<revision>/<file>. Filled by the emotions feature's
    # setup job (#196); the emotions processor only opens files from here and never downloads.
    models_dir: Path = REPO_ROOT / "models"
    # onnxruntime ignores the OMP_NUM_THREADS variable itself, so the processor reads the
    # value here. None fits the container's CPU limit (shared/cpu.py).
    omp_num_threads: int | None = Field(default=None, ge=1)

    # Jobs one user may have queued or running at once, so one person's long runs cannot
    # take every light worker.
    max_active_jobs_per_user: int = Field(default=2, ge=1)

    # Where password reset links point: the address users open the site at.
    public_base_url: str = "http://localhost:5173"
    # Outgoing mail for password reset links. An empty host turns the emails off; the
    # admin reset is the fallback. Port 465 is implicit TLS, any other port STARTTLS.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")

    @field_validator("update_channel", mode="before")
    @classmethod
    def default_empty_update_channel(cls, value: object) -> object:
        # ./setup.sh reads an empty line in .env the same way.
        return value or UpdateChannel.RELEASES

    @field_validator("llm_providers", mode="before")
    @classmethod
    def split_llm_providers(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        # Once each, in order: a repeated name would offer its models twice.
        return list(dict.fromkeys(name.strip() for name in value.split(",") if name.strip()))

    @field_validator("api_keys_secret")
    @classmethod
    def require_api_keys_secret(cls, secret: SecretStr) -> SecretStr:
        if len(secret.get_secret_value()) < API_KEYS_SECRET_MIN_LENGTH:
            raise ValueError(
                "API_KEYS_SECRET is missing or shorter than "
                f"{API_KEYS_SECRET_MIN_LENGTH} characters; run ./setup.sh, which adds a missing "
                "one to .env, or generate a value with `openssl rand -hex 48`"
            )
        return secret

    @model_validator(mode="after")
    def reject_development_values_in_production(self) -> Self:
        if self.environment is not Environment.PRODUCTION:
            return self
        if self.jwt_secret.get_secret_value() == EXAMPLE_JWT_SECRET:
            raise ValueError(
                "JWT_SECRET is the public .env.example value; generate a real one with "
                "`openssl rand -base64 48`"
            )
        if self.api_keys_secret.get_secret_value() == EXAMPLE_API_KEYS_SECRET:
            raise ValueError(
                "API_KEYS_SECRET is the public .env.example value; generate a real one with "
                "`openssl rand -hex 48`"
            )
        if self.postgres_app_password.get_secret_value() == EXAMPLE_POSTGRES_APP_PASSWORD:
            raise ValueError(
                "POSTGRES_APP_PASSWORD is the public .env.example value; set a real one"
            )
        if not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE must be true in production (HTTPS only)")
        if not self.public_base_url.startswith("https://"):
            raise ValueError("PUBLIC_BASE_URL must be an https:// address in production")
        return self

    @property
    def duckdb_temp_dir(self) -> Path:
        """Scratch directory for DuckDB's out-of-core spill during large sorts."""
        return self.data_dir / "duckdb_tmp"

    @property
    def redis_url(self) -> str:
        """URL of the Redis database that holds the job queues."""
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    @property
    def database_url(self) -> URL:
        """SQLAlchemy URL for PostgreSQL through the psycopg driver."""
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_app_user,
            password=self.postgres_app_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


# Pyright has no pydantic plugin, so it treats the fields as required arguments.
settings = Settings()  # pyright: ignore[reportCallIssue]
