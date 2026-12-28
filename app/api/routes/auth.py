from fastapi import APIRouter, Request, status

from app.api.deps import Db
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest, SessionResponse
from app.schemas.errors import ErrorResponse
from app.services.auth_service import AuthService
from app.services.rate_limit import LoginLimit

TOO_MANY = {
    "model": ErrorResponse,
    "description": "Too many tries (`TOO_MANY_REQUESTS`). `Retry-After` has the seconds to wait.",
}

router = APIRouter(
    prefix="/auth",
    tags=["Accounts"],
    responses={503: {"model": ErrorResponse, "description": "No database (`UNAVAILABLE`)."}},
)


def limit_of(request: Request) -> LoginLimit:
    """Counts the address. Behind Nginx, uvicorn needs `--proxy-headers` to see the real one."""
    limit: LoginLimit = request.app.state.login_limit
    limit.check_address(request.client.host if request.client else "unknown")
    return limit


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"model": ErrorResponse, "description": "The email has an account (`EMAIL_TAKEN`)."},
        422: {
            "model": ErrorResponse,
            "description": "The invitation code is wrong (`WRONG_INVITE_CODE`), or a field is "
            "invalid.",
        },
        429: TOO_MANY,
    },
)
async def register(body: RegisterRequest, request: Request, db: Db) -> SessionResponse:
    """Make an account, and log in at once."""
    limit_of(request)
    return await AuthService(db).register(body)


@router.post(
    "/login",
    responses={
        401: {"model": ErrorResponse, "description": "The email or the password is wrong."},
        429: TOO_MANY,
    },
)
async def login(body: LoginRequest, request: Request, db: Db) -> SessionResponse:
    limit_of(request).check_email(body.email)
    return await AuthService(db).login(body)


@router.post(
    "/refresh",
    responses={401: {"model": ErrorResponse, "description": "The login has ended."}},
)
async def refresh(body: RefreshRequest, db: Db) -> SessionResponse:
    """
    New tokens for the old refresh token, which then stops working. Never send the same one
    twice: that looks like a thief, and ends the login.
    """
    return await AuthService(db).refresh(body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshRequest, db: Db) -> None:
    """End this login. Other phones of the user stay logged in."""
    await AuthService(db).logout(body.refresh_token)
