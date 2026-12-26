import logging
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx2 import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import SessionLocal
from app.main import app
from app.models import Note

URL = "/api/v1/notes"
MONDAY = "2026-12-21T10:00:00.123456Z"
TUESDAY = "2026-12-22T10:00:00Z"


class Phone:
    """Does what an app does: keeps notes, and syncs in two steps."""

    def __init__(self, client: AsyncClient, auth: dict[str, str]) -> None:
        self.client = client
        self.auth = auth
        self.device_id = str(uuid4())
        self.notes: dict[str, dict[str, str]] = {}

    def write(self, local_id: str, content: str, updated_at: str = MONDAY) -> None:
        self.notes[local_id] = {"title": "", "content": content, "updated_at": updated_at}

    async def compare(self) -> dict[str, object]:
        versions = [
            {"local_id": id, "updated_at": note["updated_at"]} for id, note in self.notes.items()
        ]
        body = {"device_id": self.device_id, "notes": versions}
        response = await self.client.post(f"{URL}/sync", headers=self.auth, json=body)
        assert response.status_code == 200, response.text
        return response.json()

    async def upload(self, *local_ids: str) -> None:
        notes = [{"local_id": id, **self.notes[id]} for id in local_ids]
        body = {"device_id": self.device_id, "notes": notes}
        response = await self.client.put(URL, headers=self.auth, json=body)
        assert response.status_code == 200, response.text
        assert response.json() == {"saved": len(notes)}

    async def sync(self) -> dict[str, object]:
        result = await self.compare()
        if result["needed"]:
            await self.upload(*result["needed"])
        return result


@pytest.fixture
def phone(client: AsyncClient, auth: dict[str, str], db: AsyncSession) -> Phone:
    return Phone(client, auth)


async def read(db: AsyncSession, phone: Phone) -> dict[str, Note]:
    db.expire_all()
    notes = await db.scalars(select(Note).where(Note.device_id == phone.device_id))
    return {note.local_id: note for note in notes}


async def mark_indexed(db: AsyncSession) -> None:
    await db.execute(update(Note).values(indexed_at=datetime.now(UTC)))
    await db.commit()


async def test_the_copy_follows_the_phone(phone: Phone, db: AsyncSession) -> None:
    phone.write("1", "Bank jana hai")
    phone.write("2", "Buy milk")
    assert await phone.sync() == {"needed": ["1", "2"], "deleted": 0}
    assert await phone.sync() == {"needed": [], "deleted": 0}

    phone.write("1", "Bank kal jana hai", TUESDAY)
    del phone.notes["2"]
    phone.write("3", "New")
    assert await phone.sync() == {"needed": ["1", "3"], "deleted": 1}

    copy = await read(db, phone)
    assert {id: note.content for id, note in copy.items()} == {"1": "Bank kal jana hai", "3": "New"}


async def test_only_a_changed_text_is_indexed_again(phone: Phone, db: AsyncSession) -> None:
    for id in ("same", "opened", "edited"):
        phone.write(id, "Bank jana hai")
    await phone.sync()
    await mark_indexed(db)

    phone.write("opened", "Bank jana hai", TUESDAY)  # saved again without a change
    phone.write("edited", "Bank nahi jana", TUESDAY)
    assert (await phone.sync())["needed"] == ["opened", "edited"]

    waiting = [id for id, note in (await read(db, phone)).items() if note.indexed_at is None]
    assert waiting == ["edited"]
    assert (await phone.sync())["needed"] == []


async def test_a_new_title_is_a_change_too(phone: Phone, db: AsyncSession) -> None:
    phone.write("1", "Bank jana hai")
    await phone.sync()
    await mark_indexed(db)

    phone.notes["1"] |= {"title": "Bank", "updated_at": TUESDAY}
    await phone.sync()

    assert (await read(db, phone))["1"].indexed_at is None


async def test_an_upload_that_broke_half_way_is_repaired(phone: Phone, db: AsyncSession) -> None:
    phone.write("1", "One")
    phone.write("2", "Two")
    assert (await phone.compare())["needed"] == ["1", "2"]
    await phone.upload("1")  # and then the connection was gone

    assert await phone.sync() == {"needed": ["2"], "deleted": 0}
    assert len(await read(db, phone)) == 2


async def test_an_older_note_from_a_backup_wins_too(phone: Phone, db: AsyncSession) -> None:
    phone.write("1", "New text", TUESDAY)
    await phone.sync()

    phone.write("1", "Old text", MONDAY)
    await phone.sync()

    assert (await read(db, phone))["1"].content == "Old text"


async def test_phones_never_touch_each_other(phone: Phone, db: AsyncSession) -> None:
    other = Phone(phone.client, phone.auth)
    for each in (phone, other):
        each.write("1", f"From {each.device_id}")
        await each.sync()

    phone.notes.clear()
    assert await phone.sync() == {"needed": [], "deleted": 1}
    assert len(await read(db, other)) == 1

    gone = await phone.client.delete(
        URL, headers=phone.auth, params={"device_id": other.device_id.upper()}
    )
    assert (gone.status_code, gone.content) == (204, b"")
    assert await db.scalar(select(func.count()).select_from(Note)) == 0


async def test_text_that_postgres_does_not_like(phone: Phone, db: AsyncSession) -> None:
    phone.write("1", "Zero \x00 and پاس ورڈ 🎉")
    await phone.sync()

    assert (await read(db, phone))["1"].content == "Zero  and پاس ورڈ 🎉"


NOTE = {"local_id": "1", "title": "", "content": "My private note", "updated_at": MONDAY}


@pytest.mark.parametrize(
    ("change", "notes"),
    [
        ({"device_id": "library"}, [NOTE]),
        ({}, []),
        ({}, [NOTE, NOTE]),
        ({}, [{**NOTE, "local_id": f"{number}"} for number in range(51)]),
        ({}, [{**NOTE, "updated_at": "2026-12-21T10:00:00"}]),
        ({}, [{**NOTE, "local_id": "a b"}]),
        ({}, [{**NOTE, "content": "x" * 100_001}]),
    ],
    ids=["our library", "nothing", "twice", "too many", "no time zone", "strange id", "too long"],
)
async def test_bad_uploads(
    phone: Phone, db: AsyncSession, change: dict[str, str], notes: list[dict[str, str]]
) -> None:
    body = {"device_id": phone.device_id, "notes": notes, **change}

    response = await phone.client.put(URL, headers=phone.auth, json=body)

    assert response.status_code == 422
    assert "private" not in response.text
    assert await db.scalar(select(func.count()).select_from(Note)) == 0


async def test_needs_a_token(client: AsyncClient) -> None:
    for call in (client.put(URL), client.post(f"{URL}/sync"), client.delete(URL)):
        assert (await call).status_code == 401


async def test_the_text_is_never_logged(phone: Phone, caplog: pytest.LogCaptureFixture) -> None:
    phone.write("1", "My private note")

    with caplog.at_level(logging.DEBUG):
        await phone.sync()

    assert any("Sync: 1 notes" in record.getMessage() for record in caplog.records)
    assert "private note" not in caplog.text


async def test_no_database_is_a_clear_error(client: AsyncClient, auth: dict[str, str]) -> None:
    normal = SessionLocal.kw["bind"]
    nobody = "postgresql+asyncpg://localhost:1/nothing"
    SessionLocal.configure(bind=create_async_engine(nobody, poolclass=NullPool))
    try:
        response = await client.delete(URL, headers=auth, params={"device_id": str(uuid4())})
    finally:
        SessionLocal.configure(bind=normal)

    assert response.status_code == 503
    assert response.json()["code"] == "UNAVAILABLE"


async def test_an_upload_wakes_the_indexer(phone: Phone, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeIndexer:
        woken = 0

        def wake(self) -> None:
            self.woken += 1

    indexer = FakeIndexer()
    monkeypatch.setattr(app.state, "indexer", indexer)
    phone.write("1", "Bank jana hai")

    await phone.sync()
    await phone.sync()  # nothing new

    assert indexer.woken == 1
