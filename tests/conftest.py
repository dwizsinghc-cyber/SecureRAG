"""Isolate the process-local limiter between tests."""

import pytest

from app.api.rate_limit import SlidingWindowLimiter
from app.main import app


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    app.state.rate_limiter = SlidingWindowLimiter()
    yield
