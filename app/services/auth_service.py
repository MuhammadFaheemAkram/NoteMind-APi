"""Accounts and logins. In the style of my other APIs."""

import logging
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    EmailTakenError,
    UnauthorizedError,
    WrongInviteCodeError,
    WrongPasswordError,
)
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.models import RefreshToken, User
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, SessionResponse, UserOut

logger = logging.getLogger(__name__)

SESSION_ENDED = "Your login has ended. Please log in again."


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._users = UserRepository(db)
        self._tokens = RefreshTokenRepository(db)

    async def register(self, request: RegisterRequest) -> SessionResponse:
        """A new account is logged in at once."""
        # First, so that nobody without the code can find out who has an account.
        if not _is_invited(request.invite_code):
            raise WrongInviteCodeError("The invitation code is wrong.")
        if await self._users.get_by_email(request.email) is not None:
            raise EmailTakenError("There is already an account with this email.")
        await self._db.commit()  # hashing takes a moment, and doesn't need the connection
        user = User(
            name=request.name,
            email=request.email,
            password_hash=await hash_password(request.password),
        )
        try:
            await self._users.add(user)
        except IntegrityError as error:  # two sign ups at the same moment
            raise EmailTakenError("There is already an account with this email.") from error
        return await self._start_session(user, uuid4())

    async def login(self, request: LoginRequest) -> SessionResponse:
        user = await self._users.get_by_email(request.email)
        await self._db.commit()
        right = await verify_password(request.password, user.password_hash if user else None)
        if user is None or not right:
            raise UnauthorizedError("The email or the password is wrong.")
        await self._tokens.delete_expired(user.id, _now())
        return await self._start_session(user, uuid4())

    async def refresh(self, refresh_token: str) -> SessionResponse:
        token = await self._tokens.lock(hash_refresh_token(refresh_token))
        if token is None or token.expires_at <= _now():
            raise UnauthorizedError(SESSION_ENDED)
        if token.ended_at is not None:
            logger.warning("A used refresh token came back. Login %s ends.", token.family_id)
            await self._tokens.end_family(token.family_id, _now())
            await self._db.commit()
            raise UnauthorizedError(SESSION_ENDED)
        user = await self._users.get(token.user_id)
        assert user is not None  # the tokens are deleted with the user
        token.ended_at = _now()
        return await self._start_session(user, token.family_id)

    async def logout(self, refresh_token: str) -> None:
        """Ends this login only. An unknown token is fine: then there is nothing to end."""
        token = await self._tokens.lock(hash_refresh_token(refresh_token))
        if token is not None:
            await self._tokens.end_family(token.family_id, _now())
            await self._db.commit()

    async def delete_account(self, user: User, password: str) -> None:
        """With the password, so that nobody can do it who only finds the phone unlocked."""
        if not await verify_password(password, user.password_hash):
            raise WrongPasswordError("The password is wrong.")
        await self._users.delete(user.id)
        await self._db.commit()

    async def set_password(self, email: str, password: str) -> bool:
        """For scripts/set_password.py. Every login ends. False when nobody has this email."""
        user = await self._users.get_by_email(email)
        if user is None:
            return False
        user.password_hash = await hash_password(password)
        await self._tokens.end_all(user.id, _now())
        await self._db.commit()
        return True

    async def _start_session(self, user: User, family_id: UUID) -> SessionResponse:
        refresh_token = new_refresh_token()
        lifetime = timedelta(days=settings.refresh_token_days)
        await self._tokens.add(
            RefreshToken(
                user_id=user.id,
                family_id=family_id,
                token_hash=hash_refresh_token(refresh_token),
                expires_at=_now() + lifetime,
            )
        )
        await self._db.commit()
        return SessionResponse(
            access_token=create_access_token(user.id),
            expires_in=settings.access_token_minutes * 60,
            refresh_token=refresh_token,
            refresh_expires_in=int(lifetime.total_seconds()),
            user=UserOut.model_validate(user),
        )


def _is_invited(code: str | None) -> bool:
    if settings.signup_code is None or not settings.signup_code.get_secret_value():
        return True
    right = settings.signup_code.get_secret_value()
    return secrets.compare_digest((code or "").strip().encode(), right.encode())


def _now() -> datetime:
    return datetime.now(UTC)
