"""
Answers a question from all notes: make it complete, search with it in both languages, give the
AI what was found, and save the answer so that it can be rated.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, Collection, Sequence
from contextlib import aclosing
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.ask_notes import FoundPiece, stream_answer_from_notes
from app.ai.client import AiClient, AiError
from app.ai.full_question import FullQuestion, Turn, complete_question, without_ai
from app.ai.ranking import combine_by_place, take_turns
from app.ai.splitting import MOST_CHARS
from app.core.sse import Event
from app.models import Question
from app.schemas.notes import without_nul
from app.schemas.search import Source
from app.services.ai_service import stream_events
from app.services.question_service import QuestionService
from app.services.search_service import Hit, SearchService
from app.services.second_try import with_second_try

logger = logging.getLogger(__name__)

PATIENCE = 5  # seconds, for making the question complete and for saving it
# Making it complete takes about 1 second, but one call in seven needs over 2, and some hang.
SECOND_TRY = 2
NOTES = 5  # the search was scored on the first five


class AskService:
    def __init__(self, db: AsyncSession, search: SearchService, ai: AiClient) -> None:
        self._db = db
        self._search = search
        self._ai = ai

    async def ask(
        self,
        question: str,
        device_ids: Sequence[str],
        history: Sequence[Turn] = (),
        *,
        user_id: UUID | None = None,
    ) -> AsyncGenerator[Event]:
        """The search is done when this returns, so without a database there is a real 503."""
        full = await self.complete(question, history)
        hits = await self.find(full, device_ids, user_id)
        await self._db.close()  # the answer takes seconds, and doesn't need the connection
        sources = [Source.numbered(number, hit) for number, hit in enumerate(hits, start=1)]
        return self._stream(
            sources,
            as_pieces(hits),
            full,
            Question(
                user_id=user_id,
                device_id=device_ids[0],
                question=question,
                full_question=full.text,
                source_note_ids=[hit.note.id for hit in hits],
            ),
        )

    async def complete(self, question: str, history: Sequence[Turn] = ()) -> FullQuestion:
        """When the AI fails here, the search still works, but finds less."""
        try:
            async with asyncio.timeout(PATIENCE):
                return await with_second_try(
                    lambda: complete_question(self._ai, question, history), after=SECOND_TRY
                )
        except (AiError, TimeoutError) as error:
            reason = error.problem if isinstance(error, AiError) else type(error).__name__
            logger.warning("Search with the plain question, because the AI failed: %s", reason)
            return without_ai(question, history)

    async def find(
        self, question: FullQuestion, device_ids: Collection[str], user_id: UUID | None = None
    ) -> list[Hit]:
        """
        The notes that the AI gets. With a history, one search is only the new question, which
        can mean nothing alone, and the other one has the old question in it.
        """
        _, hits = await self._search.search(
            *question.searches,
            device_ids=device_ids,
            limit=NOTES,
            user_id=user_id,
            combine=take_turns if question.history else combine_by_place,
        )
        return hits

    async def _stream(
        self,
        sources: list[Source],
        pieces: list[FoundPiece],
        full: FullQuestion,
        question: Question,
    ) -> AsyncGenerator[Event]:
        yield {"sources": [source.model_dump() for source in sources]}
        answer = stream_events(
            "ask_notes",
            lambda: stream_answer_from_notes(self._ai, pieces, full.text, full.history),
        )
        text = ""
        async with aclosing(answer):
            async for event in answer:
                text += event.get("delta", "")
                if "done" in event:
                    question.answer = without_nul(text)
                    event = {**event, "id": await self._save(question)}
                yield event

    async def _save(self, question: Question) -> str | None:
        """The answer is already on the screen, so without a database it only can't be rated."""
        try:
            async with asyncio.timeout(PATIENCE), self._db as db:
                return str(await QuestionService(db).save(question))
        except Exception as error:
            logger.error("A question was not saved: %s", type(error).__name__)
            return None


def as_pieces(hits: list[Hit]) -> list[FoundPiece]:
    # A note that was found by words comes whole, and could be very long.
    return [FoundPiece(hit.note.title, hit.text[:MOST_CHARS]) for hit in hits]
