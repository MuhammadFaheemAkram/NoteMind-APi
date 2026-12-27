"""What the guide says about sync, uploads and lengths."""

from uuid import uuid4

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.schemas.notes import MAX_NOTE_LENGTH
from app.services.daily_budget import DailyBudget

URL = "/api/v1/notes"
TIME = "2027-03-03T10:15:00.123456789+05:00"


async def upload(client: AsyncClient, auth: dict[str, str], **note: object) -> tuple[int, list]:
    """The status, and what a sync with the same time still needs."""
    device_id = str(uuid4())
    note = {"local_id": "1", "updated_at": TIME, "title": "", "content": "", **note}
    done = await client.put(URL, headers=auth, json={"device_id": device_id, "notes": [note]})
    known = {"device_id": device_id, "notes": [{"local_id": "1", "updated_at": TIME}]}
    return done.status_code, (await client.post(f"{URL}/sync", headers=auth, json=known)).json()[
        "needed"
    ]


async def test_an_empty_note_is_fine_but_null_is_not(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    assert await upload(client, auth) == (200, [])
    assert await upload(client, auth, title=None) == (422, ["1"])


async def test_an_upload_needs_no_ai(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    app.state.budget = DailyBudget(0)

    assert await upload(client, auth, content="Bank jana hai") == (200, [])


@pytest.mark.parametrize("letter", ["🎉", "پ"])
async def test_length_counts_unicode_characters(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession, letter: str
) -> None:
    assert (await upload(client, auth, content=letter * MAX_NOTE_LENGTH))[0] == 200
    assert (await upload(client, auth, content=letter * (MAX_NOTE_LENGTH + 1)))[0] == 422
