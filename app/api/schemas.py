"""Response models for the local API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator


class HealthResponse(BaseModel):
    """Application liveness status."""

    status: Literal["ok"] = "ok"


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
