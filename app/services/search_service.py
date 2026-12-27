"""Finds the notes for a question: by words, by meaning, and by both together."""

from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.embeddings import Embedder
from app.ai.ranking import combine_by_place
from app.models import Note
from app.repositories.note_repository import NoteRepository

CANDIDATES = 50  # from each search, before they are combined
WORDS_COUNT = 0.5  # next to meaning. Common words such as "tha" find many wrong notes


@dataclass(frozen=True)
class Found:
    """The best note comes first in each list. All three are kept, so they can be compared."""

    words: list[Note]
    meaning: list[Note]
    both: list[Note]


class SearchService:
    def __init__(self, embedder: Embedder, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._embedder = embedder
        self._sessions = sessions

    async def find(self, question: str, *, device_ids: Collection[str]) -> Found:
        # First, so that a slow answer doesn't keep a database connection busy.
        embedding = await self._embedder.embed_question(question)
        async with self._sessions() as db:
            notes = NoteRepository(db)
            words = await notes.find_by_words(question, device_ids=device_ids, limit=CANDIDATES)
            pieces = await notes.find_closest(embedding, device_ids=device_ids, limit=CANDIDATES)

        # A long note has several pieces. Its best one decides the place of the note.
        meaning = list({piece.note.id: piece.note for piece in pieces}.values())
        by_id = {note.id: note for note in [*words, *meaning]}
        order = combine_by_place(
            [note.id for note in meaning],
            [note.id for note in words],
            words_count=WORDS_COUNT,
        )
        return Found(words, meaning, [by_id[id] for id in order])
