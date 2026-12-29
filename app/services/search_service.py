"""
Finds the notes for a question. By meaning, because that scored best (evals/SEARCH_SCORES.md). By
words when there is no AI: that finds less, but it only needs our own database.
"""

import asyncio
import logging
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import AiError
from app.ai.embeddings import Embedder, Embedding
from app.ai.ranking import combine_by_place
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
        self,
        *questions: str,
        device_ids: Collection[str],
        limit: int,
        user_id: UUID | None = None,
        combine: Callable[[Sequence[Sequence[int]]], list[int]] = combine_by_place,
    ) -> tuple[FoundBy, list[Hit]]:
        """
        The best note comes first, and each note comes once. Several questions are the same one
        in other words: a note that is high for all of them wins. `combine` can change that. Only
        notes of this user are found, and without a user only those of the evals.
        """
        embeddings = await self._try_embed(questions)
        if embeddings is None:
            return FoundBy.WORDS, await self.by_words(
                " ".join(questions), device_ids, limit, user_id
            )
        found = [await self.by_meaning(one, device_ids, PIECES, user_id) for one in embeddings]
        hits: dict[int, Hit] = {}
        for hit in (hit for ranking in found for hit in ranking):
            hits.setdefault(hit.note.id, hit)
        order = combine([[hit.note.id for hit in ranking] for ranking in found])
        return FoundBy.MEANING, [hits[id] for id in order[:limit]]

    async def by_words(
        self,
        question: str,
        device_ids: Collection[str],
        limit: int,
        user_id: UUID | None = None,
    ) -> list[Hit]:
        notes = await self._notes.find_by_words(
            question, device_ids=device_ids, limit=limit, user_id=user_id
        )
        return [Hit(note, note.content) for note in notes]

    async def by_meaning(
        self,
        embedding: Embedding,
        device_ids: Collection[str],
        limit: int,
        user_id: UUID | None = None,
    ) -> list[Hit]:
        pieces = await self._notes.find_closest(
            embedding, device_ids=device_ids, limit=PIECES, user_id=user_id
        )
        best: dict[int, Hit] = {}
        for piece in pieces:  # the closest first
            best.setdefault(piece.note.id, Hit(piece.note, piece.chunk.text))
        return list(best.values())[:limit]

    async def _try_embed(self, questions: Collection[str]) -> list[Embedding] | None:
        if self._embedder is None:
            return None
        try:
            self._budget.check()
            async with asyncio.timeout(PATIENCE):
                return await asyncio.gather(*map(self._embedder.embed_question, questions))
        except (AiError, DailyLimitError, TimeoutError) as error:
            reason = error.problem if isinstance(error, AiError) else type(error).__name__
            logger.warning("Search by words, because the AI failed: %s", reason)
            return None
