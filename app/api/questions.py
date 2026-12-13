"""Question answering for the local development identity."""

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError

from app.api.dependencies import development_user
from app.api.schemas import AnswerResponse, QuestionRequest
from app.core.config import load_settings
from app.core.exceptions import (
    AuthorizationRecheckError,
    ConfigurationError,
    EmbeddingError,
    GenerationError,
    InvalidGenerationError,
)
from app.core.permissions import UserContext
from app.db.connection import connect_database
from app.embeddings.service import EmbeddingService
from app.generation.pipeline import answer_question
from app.generation.service import GenerationService

router = APIRouter()


@router.post("/questions", response_model=AnswerResponse)
def ask_question(
    payload: QuestionRequest, user: Annotated[UserContext, Depends(development_user)]
) -> AnswerResponse:
    try:
        settings = load_settings()
        try:
            QuestionRequest.model_validate(
                payload.model_dump(),
                context={"max_question_chars": settings.max_question_chars},
            )
        except ValidationError:
            raise HTTPException(status_code=422, detail="Invalid question") from None
        with (
            EmbeddingService(settings) as embeddings,
            GenerationService(settings) as generator,
            connect_database(settings) as connection,
        ):
            result = answer_question(
                connection, user, payload.question, embeddings, generator, settings
            )
        return AnswerResponse.model_validate(result, from_attributes=True)
    except ConfigurationError:
        raise HTTPException(
            status_code=503, detail="Required service unavailable"
        ) from None
    except AuthorizationRecheckError:
        raise HTTPException(
            status_code=503, detail="Authorization check unavailable"
        ) from None
    except InvalidGenerationError:
        raise HTTPException(
            status_code=502, detail="Invalid generation response"
        ) from None
    except (EmbeddingError, GenerationError):
        raise HTTPException(status_code=502, detail="AI service unavailable") from None
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
