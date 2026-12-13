"""Bounded, process-local sliding-window limits."""

import hashlib
import json
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.dependencies import authenticated_user
from app.core.permissions import UserContext

WINDOW_SECONDS = 60
MAX_TRACKED_IDENTITIES = 10_000
LIMITS = {"login": 5, "documents": 5, "questions": 15}


class SlidingWindowLimiter:
    """Track recent requests with a fixed cap on identity-policy entries."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        capacity: int = MAX_TRACKED_IDENTITIES,
    ) -> None:
        if capacity < 1:
            raise ValueError("Rate-limit capacity must be positive")
        self._clock = clock
        self._capacity = capacity
        self._entries: dict[tuple[str, bytes], deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, policy: str, identity: tuple[str, ...]) -> int:
        """Return zero if accepted, otherwise the retry delay in seconds."""
        digest = hashlib.sha256(
            json.dumps(identity, ensure_ascii=True).encode("ascii")
        ).digest()
        key = (policy, digest)
        limit = LIMITS[policy]
        with self._lock:
            now = self._clock()
            for existing, timestamps in list(self._entries.items()):
                while timestamps and timestamps[0] <= now - WINDOW_SECONDS:
                    timestamps.popleft()
                if not timestamps:
                    del self._entries[existing]
            timestamps = self._entries.get(key)
            if timestamps is None:
                if len(self._entries) >= self._capacity:
                    earliest_release = (
                        min(entry[-1] for entry in self._entries.values())
                        + WINDOW_SECONDS
                    )
                    return max(1, math.ceil(earliest_release - now))
                timestamps = self._entries[key] = deque()
            if len(timestamps) >= limit:
                return max(1, math.ceil(timestamps[0] + WINDOW_SECONDS - now))
            timestamps.append(now)
            return 0


class LoginRateLimitMiddleware:
    """Rate-limit login by the client address supplied by the ASGI server."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] == "POST"
            and scope["path"] == "/auth/login"
        ):
            client = scope.get("client")
            address = client[0] if client else "unknown"
            retry = scope["app"].state.rate_limiter.check("login", (address,))
            if retry:
                response = JSONResponse(
                    {"detail": "Too many requests"},
                    status_code=429,
                    headers={"Retry-After": str(retry), "Cache-Control": "no-store"},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def enforce_user_limit(request: Request, user: UserContext, policy: str) -> None:
    retry = request.app.state.rate_limiter.check(policy, (user.tenant_id, user.user_id))
    if retry:
        raise HTTPException(
            status_code=429,
            detail="Too many requests",
            headers={"Retry-After": str(retry)},
        )


def document_user(
    request: Request, user: Annotated[UserContext, Depends(authenticated_user)]
) -> UserContext:
    enforce_user_limit(request, user, "documents")
    return user


def question_user(
    request: Request, user: Annotated[UserContext, Depends(authenticated_user)]
) -> UserContext:
    enforce_user_limit(request, user, "questions")
    return user
