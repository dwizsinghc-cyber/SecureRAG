class SecureRAGError(Exception):
    """Base exception for SecureRAG application errors."""


class ConfigurationError(SecureRAGError):
    """Raised when application configuration is invalid."""


class IngestionError(SecureRAGError):
    """Raised when document ingestion fails."""


class UnsupportedFileTypeError(IngestionError):
    """Raised when an unsupported document type is provided."""


class EmbeddingError(SecureRAGError):
    """Raised when embedding generation fails."""
