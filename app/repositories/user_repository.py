from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


class UserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get(self, id: UUID) -> User | None:
        return await self._db.get(User, id)

    async def get_by_email(self, email: str) -> User | None:
        """The email has to be in small letters already: the schemas do that."""
        return await self._db.scalar(select(User).where(User.email == email))

    async def add(self, user: User) -> None:
        self._db.add(user)
        await self._db.flush()

    async def delete(self, id: UUID) -> None:
        """The database deletes the notes, their pieces, the questions and the logins with it."""
        await self._db.execute(delete(User).where(User.id == id))
