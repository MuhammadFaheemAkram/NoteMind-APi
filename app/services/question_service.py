"""Saves the questions to all notes, and what I thought of the answers."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import Question
from app.repositories.question_repository import QuestionRepository


class QuestionService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._questions = QuestionRepository(db)

    async def save(self, question: Question) -> UUID:
        await self._questions.add(question)
        await self._db.commit()
        return question.id

    async def rate(self, user_id: UUID, id: UUID, rating: str | None) -> None:
        if not await self._questions.rate(user_id, id, rating):
            raise NotFoundError("This question is not on the server any more.")
        await self._db.commit()
