"""The demo user of scripts/seed_demo_user.py."""

from uuid import UUID

from httpx2 import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Note, User
from scripts.seed_demo_user import EMAIL, seed

PASSWORD = "only-for-this-test"


async def login(client: AsyncClient, password: str = PASSWORD) -> tuple[int, dict]:
    body = {"email": EMAIL, "password": password}
    response = await client.post("/api/v1/auth/login", json=body)
    return response.status_code, response.json()


async def test_the_demo_user_can_log_in_and_has_all_notes(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, changed = await seed(db, PASSWORD)

    status, session = await login(client)
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    notes = (await client.get("/api/v1/notes", headers=headers)).json()["notes"]
    assert (status, session["user"]["ask_my_notes"]) == (200, True)
    assert changed == len(notes) == 16 + 158
    assert all(UUID(note["local_id"]) and note["created_at"] for note in notes)
    assert notes[0]["title"] == "Harbour Foods call"  # the made-up notes are the newest


async def test_running_it_again_only_puts_back_what_is_missing(
    client: AsyncClient, db: AsyncSession
) -> None:
    user_id, _ = await seed(db, PASSWORD)
    assert (await seed(db, PASSWORD))[1] == 0

    first = (await db.scalars(select(Note).order_by(Note.updated_at.desc()))).first()
    assert first is not None
    session = (await login(client))[1]
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    own = {
        "title": "Mine",
        "content": "x",
        "created_at": "2027-01-01T00:00:00Z",
        "updated_at": "2027-01-01T00:00:00Z",
    }
    await client.delete(f"/api/v1/notes/{first.local_id}", headers=headers)
    await client.put("/api/v1/notes/own", headers=headers, json=own)

    assert await seed(db, PASSWORD) == (user_id, 1)
    count = select(func.count()).select_from(Note)
    assert await db.scalar(count) == 175
    assert await seed(db, PASSWORD, reset=True) == (user_id, 174)
    assert await db.scalar(count) == 174


async def test_a_new_password_in_the_settings_is_the_new_password(
    client: AsyncClient, db: AsyncSession
) -> None:
    await seed(db, PASSWORD)
    await seed(db, "another-one-for-this-test")

    assert (await login(client))[0] == 401
    assert (await login(client, "another-one-for-this-test"))[0] == 200
    assert await db.scalar(select(func.count()).select_from(User).where(User.email == EMAIL)) == 1
