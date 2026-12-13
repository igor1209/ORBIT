"""HTTP edge: request ids, in-process request metrics and rate limiting."""

import time
import uuid
from collections import defaultdict
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from orbit.core.context import bind

REQUESTS: dict[tuple[str, str], int] = defaultdict(int)  # (method, status class) -> count
LATENCY: dict[str, float] = defaultdict(float)  # sum and count of seconds
_WINDOWS: dict[str, tuple[int, int]] = {}  # key -> (minute, count)
_MAX_KEYS = 50_000  # bound memory under key churn


def rate_limited(key: str, limit: int) -> int | None:
    """Fixed one-minute window. Returns seconds to wait when over the limit.

    shortcut: counts live in this process, so N API replicas allow N x limit; move to Redis
    or a Postgres counter when the API runs more than one replica behind a balancer.
    """
    if limit <= 0:
        return None
    now = time.time()
    minute = int(now // 60)
    current, count = _WINDOWS.get(key, (minute, 0))
    if current != minute:
        count = 0
        if len(_WINDOWS) > _MAX_KEYS:
            _WINDOWS.clear()
    if count >= limit:
        return 60 - int(now % 60)
    _WINDOWS[key] = (minute, count + 1)
    return None


def _client_key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth:
        return "k:" + auth[-16:]  # the key's tail is enough to tell keys apart
    return "ip:" + (request.client.host if request.client else "?")


async def edge(request: Request, call_next: Any) -> Response:
    request_id = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex
    bind(request_id=request_id)
    settings = request.app.state.settings
    path = request.url.path
    if path.startswith("/hooks/"):
        wait = rate_limited("h:" + path, settings.webhook_rate_limit_per_minute)
    elif path.startswith("/api/"):
        wait = rate_limited(_client_key(request), settings.rate_limit_per_minute)
    else:
        wait = None
    started = time.perf_counter()
    if wait is not None:
        response: Response = JSONResponse(
            {"error": {"code": "rate_limited", "message": "Too many requests", "details": None}},
            status_code=429,
            headers={"Retry-After": str(wait)},
        )
    else:
        response = await call_next(request)
    REQUESTS[(request.method, f"{response.status_code // 100}xx")] += 1
    LATENCY["sum"] += time.perf_counter() - started
    LATENCY["count"] += 1
    response.headers["X-Request-ID"] = request_id
    return response
