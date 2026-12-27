"""
Finds the notes for a question. By meaning, because that scored best (evals/SEARCH_SCORES.md). By
words when there is no AI: that finds less, but it only needs our own database.
"""

import asyncio
import logging
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import AiError
from app.ai.embeddings import Embedder, Embedding
from app.core.exceptions import DailyLimitError
from app.models import Note
from app.repositories.note_repository import NoteRepository
from app.services.daily_budget import DailyBudget

logger = logging.getLogger(__name__)

PIECES = 50  # more than the notes we need, because a long note has several
PATIENCE = 5  # seconds. Somebody is waiting, and we have another way to search


class FoundBy(StrEnum):
    MEANING = "meaning"
    WORDS = "words"


@dataclass(frozen=True)
class Hit:
    note: Note
    text: str  # the best piece of the note, or all of it when it was found by words


class SearchService:
    def __init__(self, db: AsyncSession, embedder: Embedder | None, budget: DailyBudget) -> None:
        self._notes = NoteRepository(db)  # takes a connection only when it reads something
        self._embedder = embedder
        self._budget = budget

    async def search(
        self, question: str, *, device_ids: Collection[str], limit: int
    ) -> tuple[FoundBy, list[Hit]]:
        """The best note comes first, and each note comes once."""
        embedding = await self._try_embed(question)
        if embedding is None:
            return FoundBy.WORDS, await self.by_words(question, device_ids, limit)
        return FoundBy.MEANING, await self.by_meaning(embedding, device_ids, limit)

    async def by_words(self, question: str, device_ids: Collection[str], limit: int) -> list[Hit]:
        notes = await self._notes.find_by_words(question, device_ids=device_ids, limit=limit)
        return [Hit(note, note.content) for note in notes]

    async def by_meaning(
        self, embedding: Embedding, device_ids: Collection[str], limit: int
    ) -> list[Hit]:
        pieces = await self._notes.find_closest(embedding, device_ids=device_ids, limit=PIECES)
        best: dict[int, Hit] = {}
        for piece in pieces:  # the closest first
            best.setdefault(piece.note.id, Hit(piece.note, piece.chunk.text))
        return list(best.values())[:limit]

    async def _try_embed(self, question: str) -> Embedding | None:
        if self._embedder is None:
            return None
        try:
            self._budget.check()
            async with asyncio.timeout(PATIENCE):
                return await self._embedder.embed_question(question)
        except (AiError, DailyLimitError, TimeoutError) as error:
            reason = error.problem if isinstance(error, AiError) else type(error).__name__
            logger.warning("Search by words, because the AI failed: %s", reason)
            return None
