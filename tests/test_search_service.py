import asyncio
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import AiProblem
from app.ai.embeddings import Embedder, Embedding
from app.repositories.note_repository import NoteRepository
from app.services import search_service
from app.services.daily_budget import DailyBudget
from app.services.search_service import FoundBy, SearchService
from tests.test_indexer import FakeEmbedder, add_note, make_indexer


async def by_words(db: AsyncSession, question: str, device: str = "phone") -> list[str]:
    notes = await NoteRepository(db).find_by_words(question, device_ids=[device], limit=10)
    return [note.local_id for note in notes]


async def test_a_word_in_the_title_counts_more(db: AsyncSession) -> None:
    await add_note(db, "text", "We talked about deadlocks today", title="Meeting")
    await add_note(db, "title", "Two transactions wait", title="Deadlocks")
    await add_note(db, "other", "Eggs and milk", title="Shopping")

    assert await by_words(db, "What is a deadlock?") == ["title", "text"]


async def test_more_words_put_a_note_higher(db: AsyncSession) -> None:
    await add_note(db, "one", "The red car")
    await add_note(db, "two", "The red house in Berlin")

    assert await by_words(db, "red house Berlin") == ["two", "one"]


async def test_words_around_a_slash_are_found_alone(db: AsyncSession) -> None:
    await add_note(db, "1", "Python has async/await")

    assert await by_words(db, "What does await do?") == ["1"]


@pytest.mark.parametrize("question", ["", "?!", "what is the", "' OR 1=1 --", "a & | ! <-> :*"])
async def test_strange_questions_find_nothing(db: AsyncSession, question: str) -> None:
    await add_note(db, "1", "Kal cake order karna hai")

    assert await by_words(db, question) == []


async def test_notes_of_another_phone_are_never_found(db: AsyncSession) -> None:
    await add_note(db, "1", "Kal cake order karna hai")

    assert await by_words(db, "cake", device="someone else") == []


async def search(
    db: AsyncSession, question: str, embedder: Embedder | None, budget: str = "1", limit: int = 5
) -> tuple[FoundBy, list[tuple[str, str]]]:
    service = SearchService(db, embedder, DailyBudget(Decimal(budget)))
    found_by, hits = await service.search(question, device_ids=["phone"], limit=limit)
    return found_by, [(hit.note.local_id, hit.text) for hit in hits]


async def test_a_long_note_comes_once_with_its_best_piece(db: AsyncSession) -> None:
    milk, cake = "milk " * 250, "cake " * 250
    await add_note(db, "long", f"{milk}\n\n{cake}")
    await add_note(db, "car", "Gaari ki service")
    await make_indexer(FakeEmbedder()).index_all()

    found_by, hits = await search(db, "cake", FakeEmbedder())

    assert found_by == FoundBy.MEANING
    assert [id for id, _ in hits] == ["long", "car"]
    assert hits[0][1] == cake.strip()
    assert len((await search(db, "cake", FakeEmbedder(), limit=1))[1]) == 1


class BrokenEmbedder(FakeEmbedder):
    async def embed_question(self, question: str) -> Embedding:
        await self.embed_pieces([])  # raises the next problem
        raise AssertionError("not reached")


class SlowEmbedder(FakeEmbedder):
    async def embed_question(self, question: str) -> Embedding:
        await asyncio.sleep(60)
        raise AssertionError("not reached")


@pytest.mark.parametrize(
    ("embedder", "budget"),
    [
        (None, "1"),
        (FakeEmbedder(), "0"),
        (BrokenEmbedder(AiProblem.BUSY), "1"),
        (BrokenEmbedder(AiProblem.REFUSED), "1"),
        (SlowEmbedder(), "1"),
    ],
    ids=["no key", "nothing left today", "busy", "wrong key", "slow"],
)
async def test_without_the_ai_it_searches_by_words(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch, embedder: Embedder | None, budget: str
) -> None:
    monkeypatch.setattr(search_service, "PATIENCE", 0.01)
    await add_note(db, "1", "Kal cake order karna hai")

    found = await search(db, "Which cake?", embedder, budget)

    assert found == (FoundBy.WORDS, [("1", "Kal cake order karna hai")])


async def test_two_questions_find_the_notes_of_both(db: AsyncSession) -> None:
    await add_note(db, "milk", "Doodh")
    await add_note(db, "car", "Gaari")
    await add_note(db, "cake", "Cake")
    await make_indexer(FakeEmbedder()).index_all()
    service = SearchService(db, FakeEmbedder(), DailyBudget(Decimal(1)))

    _, hits = await service.search("gaari", "cake", device_ids=["phone"], limit=2)

    assert {hit.note.local_id for hit in hits} == {"car", "cake"}
