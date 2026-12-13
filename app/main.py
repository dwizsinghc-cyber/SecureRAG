"""Local FastAPI application."""

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.auth import router as auth_router
from app.api.documents import router as documents_router
from app.api.questions import router as questions_router
from app.api.schemas import HealthResponse

app = FastAPI(title="SecureRAG", description="Permission-aware RAG backend.")
app.include_router(documents_router)
app.include_router(questions_router)
app.include_router(auth_router)


@app.exception_handler(RequestValidationError)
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


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Report application liveness."""
    return HealthResponse()
