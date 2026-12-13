"""FastAPI application and health endpoints."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.auth import router as auth_router
from app.api.documents import router as documents_router
from app.api.questions import router as questions_router
from app.api.rate_limit import LoginRateLimitMiddleware, SlidingWindowLimiter
from app.api.request_size import RequestSizeMiddleware
from app.api.schemas import HealthResponse, ReadinessResponse
from app.core.config import load_settings
from app.core.exceptions import ConfigurationError
from app.core.runtime import validate_runtime_configuration
from app.db.connection import check_database


async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path == "/auth/login":
        return JSONResponse(
            status_code=422,
            content={"detail": "Invalid login request"},
            headers={"Cache-Control": "no-store"},
        )
    if request.url.path == "/questions":
        return JSONResponse(
            status_code=422, content={"detail": "Invalid question request"}
        )
    return await request_validation_exception_handler(request, exc)


def health() -> HealthResponse:
    """Report application liveness."""
    return HealthResponse()


async def ready():
    """Check configuration and database access without contacting Gemini."""
    try:
        settings = load_settings()
        validate_runtime_configuration(settings)
        await check_database(settings)
    except Exception:  # noqa: BLE001 — readiness must not disclose internal failures
        return JSONResponse(status_code=503, content={"status": "not ready"})
    return ReadinessResponse(status="ready")


def create_app() -> FastAPI:
    """Construct the application with documentation appropriate to its environment."""
    production = os.getenv("APP_ENV", "development").lower() == "production"

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        settings = load_settings()
        if (settings.app_env == "production") != production:
            raise ConfigurationError("APP_ENV changed after application creation")
        if production:
            validate_runtime_configuration(settings)
        yield

    application = FastAPI(
        title="SecureRAG",
        description="Permission-aware RAG backend.",
        openapi_url=None if production else "/openapi.json",
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
        lifespan=lifespan,
    )
    application.state.rate_limiter = SlidingWindowLimiter()
    application.add_middleware(LoginRateLimitMiddleware)
    application.add_middleware(RequestSizeMiddleware)
    application.include_router(documents_router)
    application.include_router(questions_router)
    application.include_router(auth_router)
    application.add_exception_handler(RequestValidationError, validation_error)
    application.add_api_route(
        "/health", health, methods=["GET"], response_model=HealthResponse
    )
    application.add_api_route(
        "/ready", ready, methods=["GET"], response_model=ReadinessResponse
    )
    return application


app = create_app()
