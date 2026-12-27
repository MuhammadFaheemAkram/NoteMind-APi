from collections.abc import Collection
from uuid import UUID

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Question


class QuestionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def add(self, question: Question) -> None:
        self._db.add(question)
        await self._db.flush()

    async def rate(self, user_id: UUID, id: UUID, rating: str | None) -> bool:
        """False when this user has no such question."""
        result = await self._db.execute(
            update(Question)
            .where(Question.id == id, Question.user_id == user_id)
            .values(rating=rating)
        )
        return result.rowcount > 0

    async def delete_with_notes(self, note_ids: Collection[int]) -> None:
        """Also when the answer didn't use the note: better one rating less than a leak."""
        await self._db.execute(
            delete(Question).where(Question.source_note_ids.overlap(list(note_ids)))
        )

    async def delete_all(self, user_id: UUID, device_id: str) -> None:
        await self._db.execute(
            delete(Question).where(Question.user_id == user_id, Question.device_id == device_id)
        )
