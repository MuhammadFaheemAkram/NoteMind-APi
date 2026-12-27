"""The notes that are saved in an account: the app fetches them all, and changes one at a time."""

from uuid import UUID

import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models import Note, NoteChunk, Question
from app.schemas import notes as schemas
from app.services import note_service
from tests.ai.fake_gemini import completed, delta
from tests.conftest import USER_ID, add_user, bearer
from tests.test_ask_api import use_gemini
from tests.test_indexer import FakeEmbedder, make_indexer
from tests.test_search_api import PHONE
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

    async def save(self, id: str, content: str = "cake", updated_at: str = MONDAY) -> Response:
        note = {
            "title": "Zara",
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


async def test_a_phone_with_its_own_copy_is_something_else(sara: Account) -> None:
    note = {"local_id": "9", "title": "", "content": "", "updated_at": MONDAY}
    copy = {"device_id": PHONE, "notes": [note]}
    await sara.client.put(NOTES, headers=sara.auth, json=copy)
    await sara.save("1")

    empty = {"device_id": PHONE, "notes": []}
    await sara.client.post(f"{NOTES}/sync", headers=sara.auth, json=empty)
    await sara.client.delete(NOTES, headers=sara.auth, params={"device_id": PHONE})

    assert (await sara.contents()).keys() == {"1"}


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
    assert (await sara.save("1", "a\x00b")).status_code == 204
    assert await sara.contents() == {"1": "ab"}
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
