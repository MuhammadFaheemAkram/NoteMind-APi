"""
Answers a question from all notes: make it complete, search with it in both languages, and give
the AI what was found.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.ask_notes import FoundPiece, stream_answer_from_notes
from app.ai.client import AiClient, AiError
from app.ai.full_question import FullQuestion, Turn, complete_question, without_ai
from app.ai.splitting import MOST_CHARS
from app.core.sse import Event
from app.schemas.search import Source
from app.services.ai_service import stream_events
from app.services.library import LIBRARY
from app.services.search_service import Hit, SearchService

logger = logging.getLogger(__name__)

PATIENCE = 5  # seconds, for making the question complete
NOTES = 5  # the search was scored on the first five


class AskService:
    def __init__(self, db: AsyncSession, search: SearchService, ai: AiClient) -> None:
        self._db = db
        self._search = search
        self._ai = ai

    async def ask(
        self, question: str, device_id: str, history: Sequence[Turn] = ()
    ) -> AsyncGenerator[Event]:
        """The search is done when this returns, so without a database there is a real 503."""
        full = await self.complete(question, history)
        hits = await self.find(full, device_id)
        await self._db.close()  # the answer takes seconds, and doesn't need the connection
        sources = [Source.numbered(number, hit) for number, hit in enumerate(hits, start=1)]
        return self._stream(sources, as_pieces(hits), full.text)

    async def complete(self, question: str, history: Sequence[Turn] = ()) -> FullQuestion:
        """When the AI fails here, the search still works, but finds less."""
        try:
            async with asyncio.timeout(PATIENCE):
                return await complete_question(self._ai, question, history)
        except (AiError, TimeoutError) as error:
            reason = error.problem if isinstance(error, AiError) else type(error).__name__
            logger.warning("Search with the plain question, because the AI failed: %s", reason)
            return without_ai(question, history)

    async def find(self, question: FullQuestion, device_id: str) -> list[Hit]:
        """The notes that the AI gets."""
        _, hits = await self._search.search(
            *question.searches, device_ids=[device_id, LIBRARY], limit=NOTES
        )
        return hits

    async def _stream(
        self, sources: list[Source], pieces: list[FoundPiece], question: str
    ) -> AsyncGenerator[Event]:
        yield {"sources": [source.model_dump() for source in sources]}
        answer = stream_events(
            "ask_notes", lambda: stream_answer_from_notes(self._ai, pieces, question)
        )
        async with aclosing(answer):
            async for event in answer:
                yield event


def as_pieces(hits: list[Hit]) -> list[FoundPiece]:
    # A note that was found by words comes whole, and could be very long.
    return [FoundPiece(hit.note.title, hit.text[:MOST_CHARS]) for hit in hits]
