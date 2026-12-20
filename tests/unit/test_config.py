"""Settings loading and validation (FR-014)."""

from pathlib import Path

import pytest

from sommelier.config import load_settings
from sommelier.errors import ConfigError

REQUIRED_ENV = {
    "LLM_MODEL": "claude-haiku-5-5",
    "POSTGRES_DB": "sommelier",
    "POSTGRES_USER": "sommelier",
    "POSTGRES_PASSWORD": "test-password",
}


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run in an empty folder so the developer's real .env is never read."""
    monkeypatch.chdir(tmp_path)
    for name in REQUIRED_ENV:
        monkeypatch.delenv(name, raising=False)


def set_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> None:
    for name, value in (REQUIRED_ENV | overrides).items():
        monkeypatch.setenv(name, value)


def test_valid_environment_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)
    settings = load_settings()
    assert settings.llm_model == "claude-haiku-5-5"
    assert settings.llm_effort == "medium"
    assert "connect_timeout=5" in settings.postgres_dsn


def test_missing_model_names_the_field(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)
    monkeypatch.delenv("LLM_MODEL")
    with pytest.raises(ConfigError, match="LLM_MODEL"):
        load_settings()


def test_invalid_value_names_the_field(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, LLM_EFFORT="magic")
    with pytest.raises(ConfigError, match="LLM_EFFORT"):
        load_settings()


def test_secrets_are_hidden_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)
    shown = repr(load_settings())
    assert "test-password" not in shown
