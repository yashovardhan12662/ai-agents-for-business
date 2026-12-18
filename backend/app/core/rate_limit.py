from collections import defaultdict, deque
import time
from typing import Deque, Dict, Tuple

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class SlidingWindowRateLimiter:
    """In-memory sliding window rate limiter (Redis-compatible interface)."""

    def __init__(self, max_requests: int = 240, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
            return False, retry_after
        bucket.append(now)
        return True, 0


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_requests_per_minute: int = 240):
        super().__init__(app)
        self.limiter = SlidingWindowRateLimiter(max_requests=max_requests_per_minute, window_seconds=60)

    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/health", "/docs", "/openapi.json"):
            return await call_next(request)
        client_host = request.client.host if request.client else "unknown"
        key = f"{client_host}:{request.url.path.split('/')[1] if '/' in request.url.path else 'root'}"
        allowed, retry_after = self.limiter.check(key)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Retry later.", "retry_after_seconds": retry_after},
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)
