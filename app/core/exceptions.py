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


class GenerationError(SecureRAGError):
    """Raised when the generation provider fails."""


class InvalidGenerationError(GenerationError):
    """Raised when a model response fails validation."""


class AuthorizationRecheckError(SecureRAGError):
    """Raised when current document permissions cannot be checked."""


class AuthenticationError(SecureRAGError):
    """Raised when an access token cannot be verified."""
