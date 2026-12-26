import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import AiCall, AiError, AiProblem, CallEnd
from app.ai.embeddings import DIMENSIONS, MODEL, Embedding, Piece
from app.core.database import SessionLocal
from app.models import Note, NoteChunk
from app.repositories.note_repository import NoteRepository
from app.services import indexer as indexer_module
from app.services.daily_budget import DailyBudget
from app.services.indexer import Indexer
from app.services.note_service import hash_text

TOPICS = ["gaari", "dawai", "cake"]


def place(text: str) -> Embedding:
    """A tiny map: one direction for each topic, and one for everything else."""
    numbers = [float(topic in text.lower()) for topic in TOPICS]
    numbers.append(float(not any(numbers)))
    return numbers + [0.0] * (DIMENSIONS - len(numbers))


class FakeEmbedder:
    def __init__(self, *problems: AiProblem) -> None:
        self.problems = list(problems)
        self.pieces: list[Piece] = []
        self.meanwhile: Callable[[], Awaitable[None]] | None = None

    async def embed_pieces(self, pieces: list[Piece]) -> list[Embedding]:
        if self.problems:
            raise AiError(self.problems.pop(0), "no luck")
        self.pieces += pieces
        if self.meanwhile:
            await self.meanwhile()
        return [place(piece.text) for piece in pieces]

    async def embed_question(self, question: str) -> Embedding:
        return place(question)


def make_indexer(embedder: FakeEmbedder, limit: str = "1") -> Indexer:
    return Indexer(embedder, DailyBudget(Decimal(limit)), SessionLocal)


async def add_note(db: AsyncSession, local_id: str, content: str, title: str = "") -> Note:
    note = Note(
        device_id="phone",
        local_id=local_id,
        title=title,
        content=content,
        content_hash=hash_text(title, content),
        updated_at=datetime(2026, 12, 21, tzinfo=UTC),
    )
    db.add(note)
    await db.commit()
    return note


async def pieces_of(db: AsyncSession, note: Note) -> list[str]:
    chunks = select(NoteChunk).where(NoteChunk.note_id == note.id).order_by(NoteChunk.position)
    return [chunk.text for chunk in await db.scalars(chunks)]


async def test_a_long_note_becomes_pieces_with_the_title(db: AsyncSession) -> None:
    long = await add_note(db, "1", "a" * 1000 + "\n\n" + "b" * 1000, title="Letters")
    embedder = FakeEmbedder()

    await make_indexer(embedder).index_all()

    assert await pieces_of(db, long) == ["a" * 1000, "b" * 1000]
    assert [piece.title for piece in embedder.pieces] == ["Letters", "Letters"]
    models = await db.scalars(select(NoteChunk.embedding_model))
    assert set(models) == {MODEL}


async def test_editing_one_note_indexes_only_that_note(db: AsyncSession) -> None:
    edited = await add_note(db, "1", "Gaari kal deni hai")
    other = await add_note(db, "2", "Dawai lani hai")
    embedder = FakeEmbedder()
    indexer = make_indexer(embedder)
    await indexer.index_all()
    embedder.pieces.clear()

    edited.content, edited.indexed_at = "Gaari parson deni hai", None
    await db.commit()
    await indexer.index_all()

    assert [piece.text for piece in embedder.pieces] == ["Gaari parson deni hai"]
    assert await pieces_of(db, edited) == ["Gaari parson deni hai"]
    assert await pieces_of(db, other) == ["Dawai lani hai"]


async def test_many_notes_and_empty_ones(db: AsyncSession) -> None:
    for number in range(25):  # more than one round
        await add_note(db, str(number), f"Note {number}")
    only_title = await add_note(db, "title", " ", title="Call Ali")
    empty = await add_note(db, "empty", "")

    await make_indexer(FakeEmbedder()).index_all()

    assert await db.scalar(select(Note.id).where(Note.indexed_at.is_(None))) is None
    assert await pieces_of(db, only_title) == ["Call Ali"]
    assert await pieces_of(db, empty) == []


async def test_a_note_that_changes_while_gemini_answers_waits_again(db: AsyncSession) -> None:
    note = await add_note(db, "1", "Old text")
    embedder = FakeEmbedder()

    async def edit() -> None:
        embedder.meanwhile = None
        new = {"content": "New text", "content_hash": hash_text("", "New text")}
        await db.execute(update(Note).values(**new))
        await db.commit()

    embedder.meanwhile = edit
    await make_indexer(embedder).index_all()

    assert await pieces_of(db, note) == ["New text"]


async def test_another_model_means_indexing_again(db: AsyncSession) -> None:
    note = await add_note(db, "1", "Gaari")
    embedder = FakeEmbedder()
    await make_indexer(embedder).index_all()
    await db.execute(update(NoteChunk).values(embedding_model="old-model"))
    await db.commit()

    await make_indexer(embedder).index_all()

    assert len(embedder.pieces) == 2
    models = await db.scalars(select(NoteChunk.embedding_model).where(NoteChunk.note_id == note.id))
    assert list(models) == [MODEL]


async def wait_until_indexed(db: AsyncSession) -> None:
    async with asyncio.timeout(2):
        while await db.scalar(select(Note.id).where(Note.indexed_at.is_(None))):
            await db.rollback()
            await asyncio.sleep(0.01)


@pytest.mark.parametrize("problem", [AiProblem.BUSY, AiProblem.REFUSED])
async def test_it_tries_again_and_wakes_up_for_new_notes(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch, problem: AiProblem
) -> None:
    monkeypatch.setattr(indexer_module, "SOON", 0.01)
    monkeypatch.setattr(indexer_module, "LATER", 0.01)
    await add_note(db, "1", "From the last time")
    embedder = FakeEmbedder(problem)
    indexer = make_indexer(embedder)
    task = asyncio.create_task(indexer.run())
    try:
        await wait_until_indexed(db)
        await add_note(db, "2", "New")
        indexer.wake()
        await wait_until_indexed(db)
    finally:
        task.cancel()

    assert [piece.text for piece in embedder.pieces] == ["From the last time", "New"]


async def test_nothing_is_sent_after_the_daily_limit(db: AsyncSession) -> None:
    await add_note(db, "1", "Gaari")
    embedder = FakeEmbedder()

    pause = await make_indexer(embedder, limit="0")._try_index_all()

    assert pause is not None and pause > 0
    assert embedder.pieces == []


async def test_finds_the_closest_pieces_of_these_phones(db: AsyncSession) -> None:
    for id, text in enumerate(["Dawai lani hai", "Gaari ki service", "Cake lena hai"]):
        await add_note(db, str(id), text)
    await make_indexer(FakeEmbedder()).index_all()
    changed = await add_note(db, "waiting", "Gaari, not indexed yet")
    notes = NoteRepository(db)

    matches = await notes.find_closest(place("gaari"), device_ids=["phone"], limit=2)

    assert matches[0].chunk.text == "Gaari ki service"
    assert matches[0].closeness == pytest.approx(1)
    assert len(matches) == 2
    assert changed.id not in [match.note.id for match in matches]
    assert await notes.find_closest(place("gaari"), device_ids=["other"], limit=2) == []


def call(cost_usd: str | None = "0.10") -> AiCall:
    return AiCall(
        purpose="index",
        model=MODEL,
        end=CallEnd.DONE,
        input_chars=10,
        output_chars=0,
        input_tokens=5,
        output_tokens=0,
        cost_usd=Decimal(cost_usd) if cost_usd else None,
        first_piece_ms=None,
        duration_ms=100,
    )
