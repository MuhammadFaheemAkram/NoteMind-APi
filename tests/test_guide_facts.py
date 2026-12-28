"""What the guide says about empty notes and lengths."""

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.schemas.notes import MAX_NOTE_LENGTH
from app.services.daily_budget import DailyBudget

URL = "/api/v1/notes"
TIME = "2027-03-03T10:15:00.123456789+05:00"  # more digits than PostgreSQL keeps


async def save(client: AsyncClient, auth: dict[str, str], **change: object) -> int:
    note = {"title": "", "content": "", "created_at": TIME, "updated_at": TIME, **change}
    return (await client.put(f"{URL}/1", headers=auth, json=note)).status_code


async def test_an_empty_note_is_fine_but_null_is_not(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    assert await save(client, auth) == 204
    assert await save(client, auth, title=None) == 422


async def test_saving_needs_no_ai(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    app.state.budget = DailyBudget(0)

    assert await save(client, auth, content="Bank jana hai") == 204


@pytest.mark.parametrize("letter", ["🎉", "پ"])
async def test_length_counts_unicode_characters(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession, letter: str
) -> None:
    assert await save(client, auth, content=letter * MAX_NOTE_LENGTH) == 204
    assert await save(client, auth, content=letter * (MAX_NOTE_LENGTH + 1)) == 422
