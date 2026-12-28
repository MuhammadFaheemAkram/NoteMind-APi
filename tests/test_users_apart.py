"""One user never reaches anything of another, also with the same note id."""

from collections.abc import Iterator
from uuid import UUID

import pytest
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models import Note, Question
from tests.ai.fake_gemini import completed, delta
from tests.conftest import USER_ID, add_user, bearer
from tests.test_ask_api import use_gemini
from tests.test_indexer import FakeEmbedder, make_indexer
from tests.test_stream_api import read_events

BILAL = UUID("b1b1b1b1-1111-4222-8333-444444444444")
NOTES = "/api/v1/notes"


@pytest.fixture(autouse=True)
def with_embedder() -> Iterator[None]:
    app.state.embedder = FakeEmbedder()
    yield
    app.state.ai = app.state.embedder = None


async def save(client: AsyncClient, user: UUID, content: str) -> None:
    time = "2027-01-01T00:00:00Z"
    note = {"title": "", "content": content, "created_at": time, "updated_at": time}
    saved = await client.put(f"{NOTES}/1", headers=bearer(user), json=note)
    assert saved.status_code == 204


@pytest.fixture
async def two(client: AsyncClient, db: AsyncSession) -> None:
    await add_user(db, BILAL, "bilal@example.com")
    for user in (USER_ID, BILAL):
        url = "/api/v1/me/ask-my-notes"
        assert (await client.put(url, headers=bearer(user), json={"on": True})).status_code == 200
    await save(client, USER_ID, "cake of Sara")
    await save(client, BILAL, "cake of Bilal")
    await make_indexer(FakeEmbedder()).index_all()


async def contents(db: AsyncSession) -> dict[UUID | None, str]:
    db.expire_all()
    return {note.user_id: note.content for note in await db.scalars(select(Note))}


@pytest.mark.usefixtures("two")
async def test_the_same_note_id_is_two_notes(client: AsyncClient, db: AsyncSession) -> None:
    await save(client, BILAL, "new cake of Bilal")

    assert await contents(db) == {USER_ID: "cake of Sara", BILAL: "new cake of Bilal"}


@pytest.mark.usefixtures("two")
@pytest.mark.parametrize("by_words", [False, True])
async def test_search_finds_only_my_notes(client: AsyncClient, by_words: bool) -> None:
    if by_words:
        app.state.embedder = None
    body = {"query": "cake"}

    found = (await client.post("/api/v1/search", headers=bearer(BILAL), json=body)).json()

    assert found["found_by"] == ("words" if by_words else "meaning")
    assert [result["snippet"] for result in found["results"]] == ["cake of Bilal"]


@pytest.mark.usefixtures("two")
async def test_the_ai_gets_only_my_notes(client: AsyncClient, db: AsyncSession) -> None:
    sent = use_gemini(delta("Kal [1]."), completed())

    answer = await client.post("/api/v1/ask", headers=bearer(BILAL), json={"question": "Cake?"})

    events = read_events(answer.text)
    assert [source["snippet"] for source in events[0]["sources"]] == ["cake of Bilal"]
    assert not any(b"Sara" in request.content for request in sent)

    # And nobody else can rate it.
    url = f"/api/v1/ask/{events[-1]['id']}/rating"
    assert (
        await client.post(url, headers=bearer(USER_ID), json={"rating": "up"})
    ).status_code == 404
    assert (await client.post(url, headers=bearer(BILAL), json={"rating": "up"})).status_code == 204
    [question] = await db.scalars(select(Question))
    assert (question.user_id, question.rating) == (BILAL, "up")


@pytest.mark.usefixtures("two")
async def test_nobody_deletes_my_notes(client: AsyncClient, db: AsyncSession) -> None:
    await client.delete(f"{NOTES}/1", headers=bearer(BILAL))
    await client.delete(NOTES, headers=bearer(BILAL))

    assert await contents(db) == {USER_ID: "cake of Sara"}
