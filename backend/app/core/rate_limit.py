"""A small in-memory sliding-window rate limiter.

How it works (example with limit=3 per 60s):
    t=0s  request -> [0]            allowed
    t=5s  request -> [0, 5]         allowed
    t=9s  request -> [0, 5, 9]      allowed
    t=20s request -> 3 hits in window -> 429, retry after 40s
    t=61s request -> 0s dropped out -> [5, 9, 61] allowed

Trade-off: state lives in one process. That's fine for a single Render
instance; with several instances you would move this to Redis.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import RateLimitError


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: int = 60):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = int(self.window - (now - hits[0])) + 1
                raise RateLimitError(f"Too many requests. Try again in {retry_after}s.", retry_after)
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_settings = get_settings()
chat_limiter = SlidingWindowLimiter(_settings.rate_limit_chat_per_minute)
upload_limiter = SlidingWindowLimiter(_settings.rate_limit_upload_per_minute)
auth_limiter = SlidingWindowLimiter(_settings.rate_limit_auth_per_minute)


def client_ip(request: Request) -> str:
    # Render/Vercel put the real client IP in X-Forwarded-For.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce(limiter: SlidingWindowLimiter, key: str) -> None:
    if get_settings().rate_limit_enabled:
        limiter.check(key)
