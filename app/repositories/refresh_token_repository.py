from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken


class RefreshTokenRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def add(self, token: RefreshToken) -> None:
        self._db.add(token)
        await self._db.flush()

    async def lock(self, token_hash: str) -> RefreshToken | None:
        """
        Nobody else can use this token until our commit. So of two refreshes at the same moment,
        the second one sees that the token was used.
        """
        return await self._db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        )

    async def end_family(self, family_id: UUID, now: datetime) -> None:
        await self._end(RefreshToken.family_id == family_id, now)

    async def end_all(self, user_id: UUID, now: datetime) -> None:
        await self._end(RefreshToken.user_id == user_id, now)

    async def _end(self, which: ColumnElement[bool], now: datetime) -> None:
        await self._db.execute(
            update(RefreshToken).where(which, RefreshToken.ended_at.is_(None)).values(ended_at=now)
        )

    async def delete_expired(self, user_id: UUID, now: datetime) -> None:
        await self._db.execute(
            delete(RefreshToken).where(
                RefreshToken.user_id == user_id, RefreshToken.expires_at <= now
            )
        )
