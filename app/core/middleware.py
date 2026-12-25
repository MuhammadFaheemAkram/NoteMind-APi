"""
Runs around every request: request id in, X-Request-ID out, one log line.

Plain ASGI instead of `app.middleware("http")`, unlike my other APIs. That
wrapper sits between the server and a streamed answer, so the endpoint may
not notice at once that the caller has gone. Here every message passes
straight through, and the log line comes when the stream really ends.
"""

import logging
import re
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.logging import request_id_var

REQUEST_ID_HEADER = "X-Request-ID"
VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

logger = logging.getLogger("app.requests")


def choose_request_id(incoming: str | None) -> str:
    """Keep the caller's id when it is safe to log, so both sides see the same one."""
    if incoming is not None and VALID_REQUEST_ID.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = choose_request_id(Headers(scope=scope).get(REQUEST_ID_HEADER))
        request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500  # what the caller gets when nothing was sent before a crash

        async def send_with_headers(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                if scope["path"].startswith(settings.api_v1_prefix):
                    # Answers are about private notes: nobody in between may keep them.
                    headers.setdefault("Cache-Control", "private, no-store")
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            log_request(scope, status_code, started)


def log_request(scope: Scope, status_code: int, started: float) -> None:
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    # The path only: a query string can hold search text, and headers hold the token.
    method, path = scope["method"], scope["path"]
    logger.info(
        "%s %s %s %sms",
        method,
        path,
        status_code,
        duration_ms,
        extra={"method": method, "path": path, "status": status_code, "duration_ms": duration_ms},
    )
