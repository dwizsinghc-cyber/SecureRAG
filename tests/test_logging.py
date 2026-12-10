
import logging

from app.core.logging_config import configure_logging


def test_logging_configuration(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    captured = {}

    def fake_basic_config(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(logging, "basicConfig", fake_basic_config)

    configure_logging()

    assert captured["level"] == "DEBUG"
    assert "%(levelname)s" in captured["format"]
    assert "%(message)s" in captured["format"]
