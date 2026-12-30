"""
Our own error types, and how every error becomes an HTTP response.

Services raise plain Python errors, and every error has one shape:

    {"detail": "No such page.", "code": "NOT_FOUND", "requestId": "5f2c9a..."}

Validation errors add "errors": [{"field", "location", "message"}].
`code` is the contract for the apps; `detail` is for people.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for every error we raise on purpose."""

    status_code = status.HTTP_400_BAD_REQUEST
    code = "BAD_REQUEST"
    headers: dict[str, str] | None = None

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnauthorizedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "UNAUTHORIZED"
    headers = {"WWW-Authenticate": "Bearer"}


class WrongPasswordError(AppError):
    """Not a 401, because the login is still good and the app would ask for a new one."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "WRONG_PASSWORD"


class WrongInviteCodeError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "WRONG_INVITE_CODE"


class EmailTakenError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "EMAIL_TAKEN"


class TooManyNotesError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "TOO_MANY_NOTES"


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"


class RecordingTooLargeError(AppError):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "RECORDING_TOO_LARGE"


class UnsupportedRecordingError(AppError):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    code = "UNSUPPORTED_RECORDING"


class NoSpeechError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "NO_SPEECH"


class AiUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "AI_UNAVAILABLE"


class DatabaseUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "UNAVAILABLE"


class AiFailedError(AppError):
    """The model didn't give a usable answer. The code is the same as in a stream."""

    status_code = status.HTTP_502_BAD_GATEWAY

    def __init__(self, code: str) -> None:
        super().__init__("The AI could not answer. Please try again.")
        self.code = code


class DailyLimitError(AppError):
    """Retry-After says in how many seconds the next day starts."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "DAILY_LIMIT_REACHED"

    def __init__(
        self, retry_after_seconds: int, message: str = "The AI has reached its limit for today."
    ) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
        self.headers = {"Retry-After": str(retry_after_seconds)}


class TooManyRequestsError(AppError):
    """Retry-After says when the next one is fine."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "TOO_MANY_REQUESTS"

    def __init__(
        self,
        retry_after_seconds: int,
        message: str = "Too many questions in one minute. Please wait a moment.",
    ) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
        self.headers = {"Retry-After": str(retry_after_seconds)}


# Codes for errors raised by FastAPI and Starlette themselves.
CODES_BY_STATUS = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    422: "VALIDATION_ERROR",
}


def error_response(
    status_code: int,
    code: str,
    detail: str,
    headers: dict[str, str] | None = None,
    errors: list[dict[str, str | None]] | None = None,
) -> JSONResponse:
    """Build the one error shape. Every handler below goes through here."""
    request_id = request_id_var.get()
    content: dict[str, object] = {"detail": detail, "code": code}
    if errors is not None:
        content["errors"] = errors
    content["requestId"] = request_id
    # Set here too: the answer to an unexpected error doesn't pass our middleware.
    all_headers = {"X-Request-ID": request_id, **(headers or {})}
    return JSONResponse(status_code=status_code, content=content, headers=all_headers)


def describe_validation_errors(error: RequestValidationError) -> list[dict[str, str | None]]:
    """A short, safe list. The raw errors hold the input, which can be the text of a note."""
    return [
        {
            "field": ".".join(str(part) for part in raw["loc"][1:]) or None,
            "location": str(raw["loc"][0]) if raw["loc"] else None,
            "message": raw["msg"].removeprefix("Value error, "),
        }
        for raw in error.errors()
    ]


def register_exception_handlers(app: FastAPI) -> None:
    """Attach the handlers to the app (called once from main.py)."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, error: AppError) -> JSONResponse:
        return error_response(error.status_code, error.code, error.message, headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        return error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            errors=describe_validation_errors(error),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        code = CODES_BY_STATUS.get(error.status_code, "HTTP_ERROR")
        headers = dict(error.headers or {})
        return error_response(error.status_code, code, str(error.detail), headers=headers)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
        """A bug: log the traceback for us, send the client nothing internal."""
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "Something went wrong on our side. Please try again later.",
        )
