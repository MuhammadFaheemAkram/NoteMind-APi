import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.database import SessionLocal
from app.main import app
from app.models import Note
from app.services.library import import_project
from tests.conftest import USER_ID
from tests.test_indexer import FakeEmbedder, make_indexer

PHONE = str(uuid4())


@pytest.fixture(autouse=True)
def embedder() -> Iterator[None]:
    app.state.embedder = FakeEmbedder()
    yield
    app.state.embedder = None


async def write(
    db: AsyncSession, device_id: str, content: str, local_id: str | None = None
) -> None:
    now = datetime(2026, 12, 27, tzinfo=UTC)
    db.add(
        Note(
            user_id=USER_ID,
            device_id=device_id,
            local_id=local_id or f"id-{device_id[:4]}",
            title="Zara",
            content=content,
            content_hash=content[:64],
            updated_at=now,
        )
    )
    await db.commit()


async def ask(client: AsyncClient, auth: dict[str, str], query: str, **more: object) -> Response:
    body = {"device_id": PHONE, "query": query, **more}
    return await client.post("/api/v1/search", headers=auth, json=body)


async def test_finds_notes_of_this_phone_and_the_library(
    client: AsyncClient,
    auth: dict[str, str],
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await write(db, PHONE, "Birthday\n\ncake " + "order " * 60)
    await write(db, str(uuid4()), "cake of somebody else")
    await import_project(db, "devjourney", "## Cars\ngaari", datetime.now(UTC))
    await make_indexer(FakeEmbedder()).index_all()

    with caplog.at_level(logging.DEBUG):
        response = await ask(client, auth, "Private cake?")

    assert response.status_code == 200
    body = response.json()
    assert body["found_by"] == "meaning"
    mine, library = body["results"]
    assert (mine["title"], mine["project"], library["project"]) == ("Zara", None, "devjourney")
    assert mine["snippet"].startswith("Birthday cake order")
    assert mine["snippet"].endswith("order…")
    assert set(library) == {"local_id", "title", "snippet", "project"}
    ours = [record for record in caplog.records if record.name.startswith("app")]
    assert ours and "Private" not in "".join(record.getMessage() for record in ours)


async def test_without_an_ai_it_says_that_it_used_words(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    app.state.embedder = None
    await write(db, PHONE, "Kal cake order karna hai")

    body = (await ask(client, auth, "cake")).json()

    assert body["found_by"] == "words"
    assert [result["snippet"] for result in body["results"]] == ["Kal cake order karna hai"]
    assert (await ask(client, auth, "car")).json() == {"found_by": "words", "results": []}


@pytest.mark.parametrize(
    "wrong",
    [
        {"query": ""},
        {"query": " \x00 "},
        {"query": "x" * 1001},
        {"limit": 0},
        {"device_id": "library"},
    ],
    ids=["empty", "only spaces", "too long", "no results", "not a phone"],
)
async def test_wrong_input(
    client: AsyncClient, auth: dict[str, str], wrong: dict[str, object]
) -> None:
    response = await ask(client, auth, **{"query": "cake", **wrong})

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


async def test_needs_a_token(client: AsyncClient) -> None:
    assert (await ask(client, {}, "cake")).status_code == 401


async def test_no_database(client: AsyncClient, auth: dict[str, str]) -> None:
    before = SessionLocal.kw["bind"]
    SessionLocal.configure(bind=create_async_engine("postgresql+asyncpg://localhost:1/none_test"))
    try:
        response = await ask(client, auth, "cake")
    finally:
        SessionLocal.configure(bind=before)

    assert (response.status_code, response.json()["code"]) == (503, "UNAVAILABLE")
