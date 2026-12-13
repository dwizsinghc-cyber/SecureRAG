"""Bound HTTP bodies before FastAPI parses them or invokes dependencies."""

from tempfile import SpooledTemporaryFile

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.ingestion.loaders import MAX_FILE_SIZE

SMALL_BODY_LIMIT = 16 * 1024
UPLOAD_BODY_LIMIT = MAX_FILE_SIZE + 1024 * 1024
SPOOL_MEMORY_LIMIT = 64 * 1024
READ_SIZE = 64 * 1024


class RequestSizeMiddleware:
    """Spool bounded HTTP bodies before invoking the downstream application."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope["path"].rstrip("/")
        limit = UPLOAD_BODY_LIMIT if path == "/documents" else SMALL_BODY_LIMIT
        lengths = [
            value
            for name, value in scope["headers"]
            if name.lower() == b"content-length"
        ]
        if len(lengths) > 1 or (
            lengths and (not lengths[0] or not lengths[0].isdigit())
        ):
            await JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)(
                scope, receive, send
            )
            return
        if lengths:
            digits = lengths[0].lstrip(b"0") or b"0"
            if len(digits) > len(str(limit)) or int(digits) > limit:
                await JSONResponse(
                    {"detail": "Request body too large"}, status_code=413
                )(scope, receive, send)
                return
            expected = int(digits)
        else:
            expected = None

        with SpooledTemporaryFile(max_size=SPOOL_MEMORY_LIMIT) as body_file:
            size = 0
            on_disk = False
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body = message.get("body", b"")
                size += len(body)
                if size > limit:
                    await JSONResponse(
                        {"detail": "Request body too large"}, status_code=413
                    )(scope, receive, send)
                    return
                if body:
                    if size > SPOOL_MEMORY_LIMIT and not on_disk:
                        await run_in_threadpool(body_file.rollover)
                        on_disk = True
                    await run_in_threadpool(body_file.write, body)
                if not message.get("more_body", False):
                    break

            if expected is not None and size != expected:
                await JSONResponse(
                    {"detail": "Invalid Content-Length"}, status_code=400
                )(scope, receive, send)
                return
            await run_in_threadpool(body_file.seek, 0)
            remaining = size

            async def replay() -> Message:
                nonlocal remaining
                if remaining is None:
                    return await receive()
                data = await run_in_threadpool(
                    body_file.read, min(READ_SIZE, remaining)
                )
                remaining -= len(data)
                more_body = remaining > 0
                if not more_body:
                    remaining = None
                return {"type": "http.request", "body": data, "more_body": more_body}

            await self.app(scope, replay, send)
