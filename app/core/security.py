"""Passwords, access tokens (JWT) and refresh tokens. Who the user is: app/api/deps.py."""

import asyncio
import hashlib
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.config import settings

ALGORITHM = "HS256"

_hasher = PasswordHash.recommended()  # Argon2id
# Hashing is slow on purpose, so not on the event loop. Only two at once, so that many logins
# leave the CPU to the streams.
_threads = ThreadPoolExecutor(max_workers=2, thread_name_prefix="password")
_NOBODY = _hasher.hash("nobody has this password")


class InvalidTokenError(Exception):
    """Not from us, changed, or too old."""


async def _in_thread[T](work: Callable[..., T], *args: str) -> T:
    return await asyncio.get_running_loop().run_in_executor(_threads, work, *args)


def _is_right(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password, password_hash)
    except UnknownHashError:
        return False


async def hash_password(password: str) -> str:
    return await _in_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    """
    None: there is no such user. That takes as long as a wrong password, so the time doesn't
    tell who has an account.
    """
    right = await _in_thread(_is_right, password, password_hash or _NOBODY)
    return right and password_hash is not None


def create_access_token(user_id: UUID, *, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm=ALGORITHM)


def read_access_token(token: str) -> UUID:
    """The id of the user, or InvalidTokenError."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[ALGORITHM],  # never what the token itself says
            options={"require": ["sub", "iat", "exp"]},
        )
        return UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError) as error:
        raise InvalidTokenError from error


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Fast is fine here: nobody can guess 48 random bytes. The database only has the hash."""
    return hashlib.sha256(token.encode()).hexdigest()
