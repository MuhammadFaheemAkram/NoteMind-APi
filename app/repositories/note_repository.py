import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, and_, case, delete, func, literal_column, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Note, NoteChunk, User
from app.models.note import ACCOUNT

# Word endings and stop words are English. Roman Urdu words are only compared as they are.
LANGUAGE = literal_column("'english'::regconfig")
TITLE, TEXT = literal_column("'A'"), literal_column("'C'")  # A counts five times as much as C


@dataclass(frozen=True)
class Match:
    note: Note
    chunk: NoteChunk
    closeness: float  # 1 is the same direction. Only good for the order, see try_embeddings.py


def _of(user_id: UUID | None, device_id: str) -> ColumnElement[bool]:
    # `is_not_distinct_from`, because the notes of the evals have no user, and NULL = NULL is
    # not true.
    return and_(Note.user_id.is_not_distinct_from(user_id), Note.device_id == device_id)


def _for_the_ai() -> ColumnElement[bool]:
    """The notes of an account are only for the AI when its user has switched that on."""
    return or_(
        Note.device_id != ACCOUNT, Note.user_id.in_(select(User.id).where(User.ask_my_notes))
    )


def _readable(user_id: UUID | None, device_ids: Collection[str]) -> ColumnElement[bool]:
    """Only the notes of this user. Without a user, only the notes of the evals."""
    return and_(
        Note.device_id.in_(device_ids), Note.user_id.is_not_distinct_from(user_id), _for_the_ai()
    )


class NoteRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_versions(self, user_id: UUID | None, device_id: str) -> dict[str, datetime]:
        """The local id of every note, with the time of its last change."""
        rows = await self._db.execute(
            select(Note.local_id, Note.updated_at).where(_of(user_id, device_id))
        )
        return {local_id: updated_at for local_id, updated_at in rows}

    async def get_all(self, user_id: UUID) -> list[Note]:
        """Every note in the account, the newest first."""
        mine = select(Note).where(_of(user_id, ACCOUNT))
        return list(await self._db.scalars(mine.order_by(Note.updated_at.desc(), Note.id)))

    async def get_readable(self, user_id: UUID, local_id: str) -> Note | None:
        """One note of the account, when its user lets an AI read the notes."""
        return await self._db.scalar(
            select(Note).where(_readable(user_id, [ACCOUNT]), Note.local_id == local_id)
        )

    async def count_others(self, user_id: UUID, local_id: str) -> int:
        """How many notes the account has, without this one."""
        others = select(func.count()).where(_of(user_id, ACCOUNT), Note.local_id != local_id)
        return await self._db.scalar(others) or 0

    async def save(self, notes: list[dict[str, object]]) -> None:
        """
        Add or replace. When only the time has changed, `indexed_at` stays, so the note is not
        indexed again for nothing. Without a `transcript`, the old one stays too.
        """
        new = insert(Note).values(notes)
        transcript = {"transcript": new.excluded.transcript} if "transcript" in notes[0] else {}
        same_text = Note.content_hash == new.excluded.content_hash
        await self._db.execute(
            new.on_conflict_do_update(
                index_elements=[Note.user_id, Note.device_id, Note.local_id],
                set_={
                    "title": new.excluded.title,
                    "content": new.excluded.content,
                    "content_hash": new.excluded.content_hash,
                    "created_at": new.excluded.created_at,
                    "updated_at": new.excluded.updated_at,
                    "indexed_at": case((same_text, Note.indexed_at), else_=None),
                    **transcript,
                },
            )
        )

    async def delete(
        self, user_id: UUID | None, device_id: str, local_ids: Collection[str]
    ) -> list[int]:
        """Our own ids of the deleted notes."""
        gone = delete(Note).where(_of(user_id, device_id), Note.local_id.in_(local_ids))
        return list(await self._db.scalars(gone.returning(Note.id)))

    async def delete_all(self, user_id: UUID, device_id: str) -> None:
        await self._db.execute(delete(Note).where(_of(user_id, device_id)))

    async def get_waiting(self, limit: int) -> list[Note]:
        """In a random order, so that one note that always fails can't block the others."""
        waiting = select(Note).where(Note.indexed_at.is_(None), _for_the_ai())
        return list(await self._db.scalars(waiting.order_by(func.random()).limit(limit)))

    async def count_waiting(self, user_id: UUID | None, device_id: str) -> int:
        waiting = select(func.count()).where(_of(user_id, device_id), Note.indexed_at.is_(None))
        return await self._db.scalar(waiting) or 0

    async def save_chunks(
        self, note: Note, chunks: list[tuple[str, list[float]]], embedding_model: str
    ) -> None:
        """Replace the pieces. Does nothing when the note was changed or deleted meanwhile."""
        same_text = (Note.id == note.id, Note.content_hash == note.content_hash)
        if await self._db.scalar(select(Note.id).where(*same_text).with_for_update()) is None:
            return
        # Only now, with the note locked: the user may have switched it off while Gemini worked.
        if await self._db.scalar(select(Note.id).where(Note.id == note.id, _for_the_ai())) is None:
            return
        await self._db.execute(delete(NoteChunk).where(NoteChunk.note_id == note.id))
        self._db.add_all(
            NoteChunk(
                note_id=note.id,
                position=position,
                text=text,
                embedding=embedding,
                embedding_model=embedding_model,
            )
            for position, (text, embedding) in enumerate(chunks)
        )
        await self._db.flush()
        await self._db.execute(update(Note).where(Note.id == note.id).values(indexed_at=func.now()))

    async def forget_index(self, user_id: UUID) -> None:
        """The notes stay, and only the pieces for the search go."""
        mine = _of(user_id, ACCOUNT)
        # First the notes: this waits for the indexer, when it is just saving pieces.
        await self._db.execute(update(Note).where(mine).values(indexed_at=None))
        await self._db.execute(
            delete(NoteChunk).where(NoteChunk.note_id.in_(select(Note.id).where(mine)))
        )

    async def forget_other_models(self, embedding_model: str) -> int:
        """Let notes wait again when their pieces come from a model that we don't use now."""
        others = select(NoteChunk.note_id).where(NoteChunk.embedding_model != embedding_model)
        result = await self._db.execute(
            update(Note)
            .where(Note.id.in_(others), Note.indexed_at.is_not(None))
            .values(indexed_at=None)
        )
        return result.rowcount

    async def find_closest(
        self,
        embedding: list[float],
        *,
        device_ids: Collection[str],
        limit: int,
        user_id: UUID | None = None,
    ) -> list[Match]:
        """Waiting notes are left out: their pieces still have the old text."""
        distance = NoteChunk.embedding.cosine_distance(embedding)
        rows = await self._db.execute(
            select(Note, NoteChunk, (1 - distance).label("closeness"))
            .join(NoteChunk, NoteChunk.note_id == Note.id)
            .where(_readable(user_id, device_ids), Note.indexed_at.is_not(None))
            .order_by(distance, Note.id)  # the same question, the same order
            .limit(limit)
        )
        return [Match(note, chunk, closeness) for note, chunk, closeness in rows]

    async def find_by_words(
        self,
        question: str,
        *,
        device_ids: Collection[str],
        limit: int,
        user_id: UUID | None = None,
    ) -> list[Note]:
        """
        Notes with at least one word of the question. More of them, and words in the title, put
        a note higher. Waiting notes are in here too, because this reads the note itself.
        """
        words = _weighted(Note.title, TITLE).op("||")(_weighted(Note.content, TEXT))
        query = func.websearch_to_tsquery(LANGUAGE, _any_word(question))
        return list(
            await self._db.scalars(
                select(Note)
                .where(_readable(user_id, device_ids), words.op("@@")(query))
                .order_by(func.ts_rank(words, query).desc(), Note.id)
                .limit(limit)
            )
        )


def _any_word(question: str) -> str:
    """
    "When is BRIN better?" -> "When or is or BRIN or better", for websearch_to_tsquery. A note
    rarely has every word of a question. PostgreSQL drops the stop words itself.
    """
    words = re.findall(r"[^\W_]+", question)
    return " or ".join(word for word in words if word.lower() != "or")


def _weighted(text: ColumnElement[str], weight: ColumnElement[str]) -> ColumnElement[str]:
    # PostgreSQL reads "async/await" as one file path, so "async" alone would not find it.
    return func.setweight(func.to_tsvector(LANGUAGE, func.translate(text, "/", " ")), weight)
