"""Request correlation and access logging."""

import logging
import re
from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import uuid4

from fastapi import Request, Response
from fastapi.responses import JSONResponse

logger = logging.getLogger("app.access")

# Every page is meant to answer faster than this, even under load.
SLOW_REQUEST_MS = 2000
REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_PROBE_PATHS = frozenset({"/api/v1/health", "/api/v1/ready"})


async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Attach a request ID, log one line per request, and turn crashes into a JSON 500."""
    supplied = request.headers.get(REQUEST_ID_HEADER, "")
    request_id = supplied if _VALID_REQUEST_ID.fullmatch(supplied) else uuid4().hex
    # Query strings are deliberately not logged: they may carry user input.
    fields: dict[str, object] = {
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
    }
    started = perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request_failed", extra=fields)
        response = JSONResponse({"detail": "Internal server error"}, status_code=500)

    response.headers[REQUEST_ID_HEADER] = request_id
    duration_ms = round((perf_counter() - started) * 1000, 2)
    fields |= {"status": response.status_code, "duration_ms": duration_ms}
    level, message = logging.INFO, "request"
    if response.status_code >= 500:
        level = logging.WARNING
    elif duration_ms >= SLOW_REQUEST_MS:
        level, message = logging.WARNING, "slow_request"
    elif request.url.path in _PROBE_PATHS and response.status_code < 400:
        level = logging.DEBUG
    logger.log(level, message, extra=fields)
    return response


async def reject_cross_site(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Stop other websites from changing data through the user's browser.

    There is no login yet, so the browser's own statement about the origin is the only barrier.
    Clients that are not browsers do not send the header.
    """
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get(
        "Sec-Fetch-Site", "same-origin"
    ) not in ("same-origin", "none"):
        return JSONResponse({"detail": "Cross-site requests are not allowed"}, status_code=403)
    return await call_next(request)
