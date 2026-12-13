"""Response models for the local API."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationInfo,
    field_validator,
)


class HealthResponse(BaseModel):
    """Application liveness status."""

    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not ready"]


class DocumentUploadResponse(BaseModel):
    """Metadata for a successfully persisted upload."""

    document_id: str
    filename: str
    chunk_count: int


class QuestionRequest(BaseModel):
    """Question supplied by the local caller."""

    model_config = ConfigDict(extra="forbid")
    question: str

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str, info: ValidationInfo) -> str:
        limit = info.context.get("max_question_chars") if info.context else None
        if not value.strip() or (limit is not None and len(value) > limit):
            raise ValueError("Question is empty or exceeds the character limit")
        return value


class CitationResponse(BaseModel):
    source_id: str
    chunk_id: str
    document_id: str
    filename: str
    page_number: int | None


class AnswerResponse(BaseModel):
    answer: str
    citations: list[CitationResponse]
    abstained: bool


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(min_length=1, max_length=128)
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=1024)

    @field_validator("tenant_id", "username")
    @classmethod
    def valid_identity(cls, value: str) -> str:
        if value != value.strip() or "\x00" in value:
            raise ValueError("Invalid identity")
        return value

    @field_validator("password")
    @classmethod
    def valid_password(cls, value: SecretStr) -> SecretStr:
        try:
            if len(value.get_secret_value().encode("utf-8")) > 1024:
                raise ValueError("Invalid password")
        except UnicodeEncodeError:
            raise ValueError("Invalid password") from None
        return value


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
