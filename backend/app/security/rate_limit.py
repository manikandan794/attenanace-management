import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Simple per-IP sliding-window limiter. This is best-effort, in-process
    protection - it resets on restart and does not coordinate across
    multiple workers/replicas (require --workers 1 unless backed by Redis
    plus a reverse-proxy/WAF rate limiter in front of production).
    """

    def __init__(self, app, max_requests: int = 120, window_seconds: int = 60, kiosk_max_requests: int = 600):
        super().__init__(app)
        self.max_requests = max_requests
        self.kiosk_max_requests = kiosk_max_requests
        self.window_seconds = window_seconds
        self._hits: dict = defaultdict(deque)

    async def dispatch(self, request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        is_kiosk = request.url.path.startswith("/api/v1/attendance/kiosk/")
        bucket_key = (client_ip, "kiosk") if is_kiosk else client_ip
        limit = self.kiosk_max_requests if is_kiosk else self.max_requests

        now = time.monotonic()
        bucket = self._hits[bucket_key]

        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()

        if len(bucket) >= limit:
            return JSONResponse(
                status_code=429,
                content={"success": False, "error": {
                    "code": "RATE_LIMITED",
                    "message": "Too many requests. Please slow down and try again shortly.",
                }},
            )

        bucket.append(now)
        return await call_next(request)
