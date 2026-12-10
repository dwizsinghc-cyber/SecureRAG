
import pytest

from app.core.exceptions import (
    SecureRAGError,
    ConfigurationError,
    IngestionError,
    UnsupportedFileTypeError,
)


def test_configuration_error_inheritance():
    assert issubclass(ConfigurationError, SecureRAGError)


def test_ingestion_error_inheritance():
    assert issubclass(IngestionError, SecureRAGError)


def test_unsupported_file_error_inheritance():
    assert issubclass(UnsupportedFileTypeError, IngestionError)


def test_base_exception_catches_child_exception():
    with pytest.raises(SecureRAGError):
        raise UnsupportedFileTypeError("Unsupported file")
