import time
import uuid
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.logging import request_id_var


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Request IDs, secure headers and a small in-process rate limiter.

    The limiter is per-process on purpose (no Redis dependency in the MVP); put a real
    gateway/limiter in front of multi-instance deployments.
    """

    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _limited(self, key: str, limit: int) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return True
        q.append(now)
        return False

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request_id_var.set(rid)
        request.state.request_id = rid
        s = get_settings()
        ip = request.client.host if request.client else "unknown"
        is_auth = request.url.path.startswith("/api/v1/auth/")
        limit = s.auth_rate_limit_per_minute if is_auth else s.rate_limit_per_minute
        if request.method != "OPTIONS" and self._limited(f"{ip}:{'auth' if is_auth else 'api'}", limit):
            return JSONResponse(
                status_code=429,
                content={"error": {"code": "rate_limited", "message": "Too many requests. Try again shortly."}},
                headers={"x-request-id": rid, "retry-after": "60"},
            )
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["x-frame-options"] = "DENY"
        response.headers["referrer-policy"] = "no-referrer"
        response.headers["cache-control"] = "no-store"
        return response
