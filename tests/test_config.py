
import pytest

from app.core.config import load_settings
from app.core.exceptions import ConfigurationError


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("LOG_LEVEL", raising=False)


def test_default_settings():
    settings = load_settings()

    assert settings.app_name == "SecureRAG"
    assert settings.app_env == "development"
    assert settings.log_level == "INFO"


def test_environment_override(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")

    settings = load_settings()

    assert settings.app_env == "production"


def test_invalid_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "banana")

    with pytest.raises(ConfigurationError):
        load_settings()


def test_invalid_log_level(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "HELLO")

    with pytest.raises(ConfigurationError):
        load_settings()


def test_configuration_normalization(monkeypatch):
    monkeypatch.setenv("APP_ENV", "PRODUCTION")
    monkeypatch.setenv("LOG_LEVEL", "debug")

    settings = load_settings()

    assert settings.app_env == "production"
    assert settings.log_level == "DEBUG"
