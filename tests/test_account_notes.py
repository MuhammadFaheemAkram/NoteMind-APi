"""The notes that are saved in an account: the app fetches them all, and changes one at a time."""

import logging
from unittest.mock import Mock
from uuid import UUID

import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.database import SessionLocal
from app.main import app
from app.models import Note, NoteChunk, Question
from app.schemas import notes as schemas
from app.services import note_service
from tests.ai.fake_gemini import completed, delta
from tests.conftest import USER_ID, add_user, bearer
from tests.test_ask_api import use_gemini
from tests.test_indexer import FakeEmbedder, make_indexer
from tests.test_stream_api import read_events

NOTES = "/api/v1/notes"
SWITCH = "/api/v1/me/ask-my-notes"
BILAL = UUID("b1b1b1b1-1111-4222-8333-444444444444")
MONDAY = "2026-12-21T10:00:00.123000Z"
TUESDAY = "2026-12-22T10:00:00Z"


class Account:
    def __init__(self, client: AsyncClient, user_id: UUID = USER_ID) -> None:
        self.client = client
        self.auth = bearer(user_id)

    async def save(
        self, id: str, content: str = "cake", updated_at: str = MONDAY, title: str = "Zara"
    ) -> Response:
        note = {
            "title": title,
            "content": content,
            "created_at": MONDAY,
            "updated_at": updated_at,
        }
        return await self.client.put(f"{NOTES}/{id}", headers=self.auth, json=note)

    async def delete(self, path: str = "") -> int:
        return (await self.client.delete(f"{NOTES}{path}", headers=self.auth)).status_code

    async def fetch(self) -> list[dict]:
        response = await self.client.get(NOTES, headers=self.auth)
        assert response.status_code == 200, response.text
        return response.json()["notes"]

    async def contents(self) -> dict[str, str]:
        return {note["local_id"]: note["content"] for note in await self.fetch()}

    async def switch(self, on: bool) -> dict:
        response = await self.client.put(SWITCH, headers=self.auth, json={"on": on})
        assert response.status_code == 200, response.text
        return response.json()

    async def search(self) -> list[str]:
        body = {"query": "cake"}
        found = await self.client.post("/api/v1/search", headers=self.auth, json=body)
        return [result["local_id"] for result in found.json()["results"]]


@pytest.fixture
def sara(client: AsyncClient, db: AsyncSession) -> Account:
    app.state.embedder = FakeEmbedder()
    return Account(client)


async def count(db: AsyncSession, table: type) -> int:
    return await db.scalar(select(func.count()).select_from(table)) or 0


async def index() -> list[str]:
    """What Gemini got."""
    embedder = FakeEmbedder()
    await make_indexer(embedder).index_all()
    return [piece.text for piece in embedder.pieces]


async def test_a_new_phone_gets_everything_back(sara: Account) -> None:
    assert await sara.fetch() == []
    assert (await sara.save("1")).status_code == 204
    await sara.save("2", "gaari", TUESDAY)

    newest, oldest = await sara.fetch()

    assert newest["local_id"] == "2"
    assert oldest == {
        "local_id": "1",
        "title": "Zara",
        "content": "cake",
        "transcript": None,
        "created_at": MONDAY,
        "updated_at": MONDAY,
    }


async def test_the_last_one_wins_and_twice_is_once(sara: Account) -> None:
    await sara.save("1")
    await sara.save("1", "new cake", TUESDAY)
    await sara.save("1", "new cake", TUESDAY)

    assert await sara.contents() == {"1": "new cake"}


async def test_deleting_one_and_then_all(sara: Account, db: AsyncSession) -> None:
    for id in ("1", "2", "3"):
        await sara.save(id)

    assert await sara.delete("/1") == 204
    assert await sara.delete("/1") == 204  # the answer to the first try got lost
    assert (await sara.contents()).keys() == {"2", "3"}
    assert await sara.delete() == 204
    assert await count(db, Note) == 0


async def test_users_never_reach_each_other(sara: Account, db: AsyncSession) -> None:
    await add_user(db, BILAL, "bilal@example.com")
    bilal = Account(sara.client, BILAL)
    await sara.save("1", "cake of Sara")
    await bilal.save("1", "cake of Bilal")

    assert await bilal.contents() == {"1": "cake of Bilal"}
    await bilal.delete("/1")
    await bilal.save("2")
    await bilal.delete()

    assert await sara.contents() == {"1": "cake of Sara"}
    assert await bilal.contents() == {}


async def test_an_app_from_before_the_accounts_deletes_nothing(
    sara: Account, db: AsyncSession
) -> None:
    """It wants to delete only its own copy. The endpoints for that copy are gone."""
    await sara.save("1")
    old = {"device_id": "11111111-2222-4333-8444-555555555555"}

    forgotten = await sara.client.delete(NOTES, headers=sara.auth, params=old)
    synced = await sara.client.post(f"{NOTES}/sync", headers=sara.auth, json=old | {"notes": []})
    uploaded = await sara.client.put(NOTES, headers=sara.auth, json=old | {"notes": []})

    assert [forgotten.status_code, synced.status_code, uploaded.status_code] == [422, 405, 405]
    assert (await sara.contents()).keys() == {"1"}


async def test_only_a_changed_text_is_indexed_again(sara: Account) -> None:
    await sara.switch(True)
    await sara.save("1")
    assert await index() == ["cake"]

    await sara.save("1", updated_at=TUESDAY)  # saved again without a change
    assert await index() == []
    await sara.save("1", "new cake", TUESDAY)
    assert await index() == ["new cake"]
    await sara.save("1", "new cake", TUESDAY, title="Party")  # the title is indexed too
    assert await index() == ["new cake"]


async def test_a_new_note_wakes_the_indexer(sara: Account) -> None:
    app.state.indexer = Mock()

    await sara.save("1")

    app.state.indexer.wake.assert_called_once()


async def test_the_text_is_never_logged(sara: Account, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        await sara.save("1", "My private note")
        await sara.save("1", "My private note " * schemas.MAX_NOTE_LENGTH)

    assert caplog.records and "private note" not in caplog.text


async def test_no_database_is_a_clear_error(client: AsyncClient) -> None:
    normal = SessionLocal.kw["bind"]
    SessionLocal.configure(bind=create_async_engine("postgresql+asyncpg://localhost:1/none_test"))
    try:
        response = await client.get(NOTES, headers=bearer(USER_ID))
    finally:
        SessionLocal.configure(bind=normal)

    assert (response.status_code, response.json()["code"]) == (503, "UNAVAILABLE")


async def test_a_full_account(sara: Account, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(note_service, "MAX_NOTES_IN_ACCOUNT", 2)
    await sara.save("1")
    await sara.save("2")

    full = await sara.save("3")

    assert (full.status_code, full.json()["code"]) == (409, "TOO_MANY_NOTES")
    assert (await sara.save("2", "changed")).status_code == 204
    assert await sara.contents() == {"1": "cake", "2": "changed"}


async def test_bad_notes_and_no_login(sara: Account) -> None:
    assert (await sara.save("not good")).status_code == 422
    assert (await sara.save("1", "a" * (schemas.MAX_NOTE_LENGTH + 1))).status_code == 422
    assert (await sara.save("1", updated_at="2026-12-21T10:00:00")).status_code == 422
    assert (await sara.save("1", "a\x00b پاس 🎉")).status_code == 204
    assert await sara.contents() == {"1": "ab پاس 🎉"}
    for method, path in (("GET", ""), ("PUT", "/1"), ("DELETE", "/1"), ("DELETE", "")):
        assert (await sara.client.request(method, NOTES + path)).status_code == 401
    assert (await sara.client.put(SWITCH, json={"on": True})).status_code == 401


async def test_gemini_gets_nothing_until_it_is_switched_on(sara: Account) -> None:
    await sara.save("1")
    assert await index() == []

    assert (await sara.switch(True))["ask_my_notes"] is True

    assert await index() == ["cake"]
    assert await sara.search() == ["1"]
    await sara.save("2", "new cake")
    assert await index() == ["new cake"]


@pytest.mark.parametrize("by_words", [False, True])
async def test_without_the_switch_no_note_goes_along_with_a_question(
    sara: Account, by_words: bool
) -> None:
    if by_words:
        app.state.embedder = None
    await sara.save("1", "secret cake")
    sent = use_gemini(delta("Nahi."), completed())

    answer = await sara.client.post("/api/v1/ask", headers=sara.auth, json={"question": "Cake?"})

    assert read_events(answer.text)[0] == {"sources": []}
    assert sent and not any(b"secret" in request.content for request in sent)


async def test_switching_it_off_forgets_everything_but_the_notes(
    sara: Account, db: AsyncSession
) -> None:
    await sara.switch(True)
    await sara.save("1")
    await index()
    use_gemini(delta("Kal [1]."), completed())
    await sara.client.post("/api/v1/ask", headers=sara.auth, json={"question": "Cake?"})
    assert (await count(db, NoteChunk), await count(db, Question)) == (1, 1)

    assert (await sara.switch(False))["ask_my_notes"] is False

    assert (await count(db, NoteChunk), await count(db, Question)) == (0, 0)
    assert await sara.contents() == {"1": "cake"}
    assert await index() == []
    assert await sara.search() == []


async def test_switched_off_while_gemini_works(sara: Account, db: AsyncSession) -> None:
    await sara.switch(True)
    await sara.save("1")
    embedder = FakeEmbedder()

    async def off() -> None:
        await sara.switch(False)

    embedder.meanwhile = off
    await make_indexer(embedder).index_all()

    assert await count(db, NoteChunk) == 0


async def test_a_deleted_note_takes_its_answers_along(sara: Account, db: AsyncSession) -> None:
    await sara.switch(True)
    await sara.save("1")
    await index()
    use_gemini(delta("Kal [1]."), completed())
    await sara.client.post("/api/v1/ask", headers=sara.auth, json={"question": "Cake?"})
    assert await count(db, Question) == 1

    await sara.delete("/1")

    assert await count(db, Question) == 0


async def test_the_spoken_words_stay_until_they_are_deleted(
    sara: Account, client: AsyncClient
) -> None:
    async def save(**change: str | None) -> str | None:
        note = {"title": "Zara", "content": "cake", "created_at": MONDAY, "updated_at": MONDAY}
        body = note | change
        response = await client.put(f"{NOTES}/voice", headers=sara.auth, json=body)
        assert response.status_code == 204
        return (await sara.fetch())[0]["transcript"]

    assert await save(transcript="زارا کا کیک") == "زارا کا کیک"
    # An app from before phase 12 leaves the field out when it saves an edit.
    assert await save(content="big cake") == "زارا کا کیک"
    assert await save(transcript=None) is None


async def test_the_spoken_words_are_not_searched(sara: Account, client: AsyncClient) -> None:
    app.state.embedder = None  # by words
    await sara.switch(True)
    note = {"title": "Zara", "content": "Bank", "created_at": MONDAY, "updated_at": MONDAY}
    body = {**note, "transcript": "cake"}
    await client.put(f"{NOTES}/voice", headers=sara.auth, json=body)

    assert await sara.search() == []
