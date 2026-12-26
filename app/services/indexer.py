"""
Turns waiting notes into searchable pieces, in the background. Which notes are waiting is in the
database (`indexed_at` is empty), so nothing is forgotten when the server or Gemini stops.
"""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.client import AiError, AiProblem
from app.ai.embeddings import MODEL, Embedder, Piece
from app.ai.splitting import split_note
from app.core.database import NO_DATABASE
from app.core.exceptions import DailyLimitError
from app.models import Note
from app.repositories.note_repository import NoteRepository
from app.services.daily_budget import DailyBudget

logger = logging.getLogger(__name__)

NOTES_AT_ONCE = 20
SOON = 60  # seconds. Gemini is busy, or something is down
LATER = 600  # something is wrong that won't be over in a minute, such as a wrong key


class Indexer:
    def __init__(
        self,
        embedder: Embedder,
        budget: DailyBudget,
        sessions: async_sessionmaker[AsyncSession],
    ) -> None:
        self._embedder = embedder
        self._budget = budget
        self._sessions = sessions
        self._new_notes = asyncio.Event()

    def wake(self) -> None:
        """There are new notes. Returns at once, so an upload doesn't wait for Gemini."""
        self._new_notes.set()

    async def run(self) -> None:
        """Until it is cancelled. Starts with what was left the last time."""
        while True:
            self._new_notes.clear()  # first, so notes that come in while we work are not missed
            pause = await self._try_index_all()
            if pause is None:
                await self._new_notes.wait()
            else:
                await asyncio.sleep(pause)

    async def _try_index_all(self) -> int | None:
        """How many seconds to wait before trying again, or None when everything is done."""
        try:
            await self.index_all()
            return None
        except DailyLimitError as error:
            logger.warning("Indexing stops for today: the daily limit is reached")
            return error.retry_after_seconds
        except AiError as error:
            logger.warning("Indexing failed: %s. %s", error.problem, error)
            passes_soon = error.problem in (AiProblem.BUSY, AiProblem.UNAVAILABLE)
            return error.retry_after_seconds or (SOON if passes_soon else LATER)
        except NO_DATABASE as error:
            logger.error("Indexing failed, no database: %s", type(error).__name__)
            return SOON
        except Exception:
            logger.exception("Indexing crashed")
            return LATER

    async def index_all(self) -> None:
        async with self._sessions() as db:
            outdated = await NoteRepository(db).forget_other_models(MODEL)
            await db.commit()
        if outdated:
            logger.info("%d notes were indexed with another model", outdated)
        while await self._index_some():
            pass

    async def _index_some(self) -> bool:
        """False when no note was waiting."""
        async with self._sessions() as db:
            notes = await NoteRepository(db).get_waiting(NOTES_AT_ONCE)
        if not notes:
            return False

        self._budget.check()
        texts = [_pieces_of(note) for note in notes]
        # No session is open here: a slow answer must not keep a connection busy.
        embeddings = iter(
            await self._embedder.embed_pieces(
                [
                    Piece(note.title, text)
                    for note, parts in zip(notes, texts, strict=True)
                    for text in parts
                ]
            )
        )
        for note, parts in zip(notes, texts, strict=True):
            chunks = [(text, next(embeddings)) for text in parts]
            async with self._sessions() as db:
                await NoteRepository(db).save_chunks(note, chunks, MODEL)
                await db.commit()  # one note at a time, so an upload never waits for long
        logger.info("Indexed %d notes in %d pieces", len(notes), sum(map(len, texts)))
        return True


def _pieces_of(note: Note) -> list[str]:
    """A note with only a title can be found too."""
    return split_note(note.content) or ([note.title] if note.title.strip() else [])
