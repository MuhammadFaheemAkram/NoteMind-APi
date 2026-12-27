import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.models import Note
from app.repositories.note_repository import NoteRepository
from app.services.search_service import SearchService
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


async def search(question: str) -> dict[str, list[str]]:
    found = await SearchService(FakeEmbedder(), SessionLocal).find(question, device_ids=["phone"])

    def ids(notes: list[Note]) -> list[str]:
        return [note.local_id for note in notes]

    return {"words": ids(found.words), "meaning": ids(found.meaning), "both": ids(found.both)}


async def test_both_searches_are_combined(db: AsyncSession) -> None:
    await add_note(db, "words", "Zara ka birthday")
    await add_note(db, "meaning", "cake " * 5 + "\n\n" + "cake")
    await add_note(db, "both", "Zara ka cake")
    await make_indexer(FakeEmbedder()).index_all()

    found = await search("Zara cake")

    assert found["both"][0] == "both"
    assert sorted(found["both"]) == ["both", "meaning", "words"]


async def test_a_long_note_comes_only_once(db: AsyncSession) -> None:
    await add_note(db, "long", "cake " * 250 + "\n\n" + "cake " * 250)
    await make_indexer(FakeEmbedder()).index_all()

    assert await search("cake") == {"words": ["long"], "meaning": ["long"], "both": ["long"]}


async def test_a_new_note_is_found_by_words_before_it_is_indexed(db: AsyncSession) -> None:
    await add_note(db, "new", "Kal cake order karna hai")

    assert await search("cake") == {"words": ["new"], "meaning": [], "both": ["new"]}
