"""Application settings read from `.env` and validated at startup."""

from typing import Literal

from psycopg.conninfo import make_conninfo
from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from sommelier.errors import ConfigError

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class Settings(BaseSettings):
    """Every setting comes from an environment variable with the same name in upper case."""

    # env_ignore_empty: a variable left empty in .env means "not set" and takes the default.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    # Models run through Claude Code with the user's subscription: no URL or API key.
    llm_model: str
    llm_effort: Effort = "medium"
    llm_timeout_seconds: float = Field(default=120, gt=0)
    claude_cli: str = "claude"  # name or full path of the Claude Code executable

    # Judge model for evals; optional because the agent itself does not need it.
    eval_llm_model: str | None = None
    eval_llm_effort: Effort = "medium"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    @property
    def postgres_dsn(self) -> str:
        """Connection string for psycopg, with a connect timeout so a down database fails fast."""
        return make_conninfo(
            host=self.postgres_host,
            port=self.postgres_port,
            dbname=self.postgres_db,
            user=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            connect_timeout=5,
        )


def load_settings() -> Settings:
    """Load settings, turning validation errors into a `ConfigError` that names the fields."""
    try:
        # Values come from the environment, which pyright cannot see: hence the ignore.
        return Settings()  # pyright: ignore[reportCallIssue]
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in issue['loc']).upper()} {issue['msg']}"
            for issue in error.errors()
        )
        raise ConfigError(problems) from error
