"""Saving the answers of /ask, and the thumbs up and down."""

from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.full_question import Turn
from app.core.database import SessionLocal
from app.main import app
from app.models import Note, Question
from app.services.ask_service import AskService
from app.services.daily_budget import DailyBudget
from app.services.question_service import QuestionService
from app.services.search_service import SearchService
from tests.ai.test_ask import FakeAi
from tests.test_indexer import FakeEmbedder, make_indexer
from tests.test_search_api import PHONE, write

NOTES = "/api/v1/notes"


@pytest.fixture(autouse=True)
def no_indexer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app.state, "indexer", None, raising=False)


async def ask(question: str = "Cake kab?", history: tuple[Turn, ...] = ()) -> dict:
    """The last event."""
    async with SessionLocal() as session:
        search = SearchService(session, FakeEmbedder(), DailyBudget(Decimal(1)))
        events = await AskService(session, search, FakeAi()).ask(question, PHONE, history)
        return [event async for event in events][-1]


async def saved(db: AsyncSession) -> list[Question]:
    db.expire_all()
    return list(await db.scalars(select(Question)))


def rating_url(id: object) -> str:
    return f"/api/v1/ask/{id}/rating"


async def test_an_answer_is_saved_with_its_notes(db: AsyncSession) -> None:
    await write(db, PHONE, "Kal cake order karna hai")
    await make_indexer(FakeEmbedder()).index_all()

    done = await ask("Aur kab?", (Turn("Cake?", "Haan."),))

    [question] = await saved(db)
    assert done == {"done": True, "id": str(question.id)}
    assert (question.device_id, question.question) == (PHONE, "Aur kab?")
    assert question.full_question == "Cake? Haan. Aur kab?"
    assert question.answer == "Tomorrow."
    assert question.source_note_ids == [await db.scalar(select(Note.id))]
    assert question.rating is None


async def test_the_answer_also_comes_when_it_is_not_saved(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(QuestionService, "save", AsyncMock(side_effect=OSError))

    assert await ask() == {"done": True, "id": None}


async def test_the_last_thumb_counts(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    id = (await ask())["id"]

    for rating in ("up", "down", None):
        response = await client.post(rating_url(id), headers=auth, json={"rating": rating})

        assert (response.status_code, response.content) == (204, b"")
        assert [question.rating for question in await saved(db)] == [rating]


async def test_wrong_ratings(client: AsyncClient, auth: dict[str, str], db: AsyncSession) -> None:
    unknown = await client.post(rating_url(uuid4()), headers=auth, json={"rating": "up"})
    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")

    for id, body in (("7", {"rating": "up"}), (uuid4(), {"rating": "ok"}), (uuid4(), {})):
        response = await client.post(rating_url(id), headers=auth, json=body)
        assert response.status_code == 422
    assert (await client.post(rating_url(uuid4()), json={"rating": "up"})).status_code == 401


async def test_a_deleted_note_takes_its_answers_along(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    await ask()  # before there is a note
    await write(db, PHONE, "Kal cake order karna hai")
    await make_indexer(FakeEmbedder()).index_all()
    await ask()
    assert len(await saved(db)) == 2

    empty = {"device_id": PHONE, "notes": []}
    assert (await client.post(f"{NOTES}/sync", headers=auth, json=empty)).json()["deleted"] == 1

    assert [question.source_note_ids for question in await saved(db)] == [[]]


async def test_forgetting_a_phone_forgets_its_questions(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    await ask()

    await client.delete(NOTES, headers=auth, params={"device_id": str(uuid4())})
    assert len(await saved(db)) == 1
    await client.delete(NOTES, headers=auth, params={"device_id": PHONE})
    assert await saved(db) == []
