"""The tools for Claude Code, called through a real MCP client in the same process."""

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from sqlalchemy import text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import PROJECT_ROOT, settings
from app.models import User
from app.services.daily_budget import DailyBudget
from mcp_server import server as mcp
from tests.conftest import TEST_DATABASE_URL, USER_ID, add_user
from tests.test_indexer import FakeEmbedder, make_indexer
from tests.test_search_api import write

OTHER = UUID("6e6e6e6e-1111-4222-8333-444444444444")


@pytest.fixture(autouse=True)
def sara_is_the_user(monkeypatch: pytest.MonkeyPatch) -> None:
    @asynccontextmanager
    async def connected_embedder(_: DailyBudget) -> AsyncIterator[FakeEmbedder]:
        yield FakeEmbedder()

    monkeypatch.setattr(settings, "mcp_user_email", "sara@example.com")
    monkeypatch.setattr(mcp, "connected_embedder", connected_embedder)


async def call(
    tool: str, *, start: StdioServerParameters | None = None, **fields: object
) -> tuple[bool, Any]:
    """If it failed, and the answer."""
    async with Client(start or mcp.server) as client:
        result = await client.call_tool(tool, fields)
    if result.is_error:
        return True, result.content[0].text
    return False, result.structured_content


async def test_the_ai_sees_two_tools_that_only_read() -> None:
    async with Client(mcp.server) as client:
        tools = (await client.list_tools()).tools

    assert [tool.name for tool in tools] == ["search_notes", "read_note"]
    assert all(tool.annotations and tool.annotations.read_only_hint for tool in tools)
    assert all(tool.description for tool in tools)


async def test_search_and_then_read(db: AsyncSession) -> None:
    await write(db, "Gaari ki service", local_id="car")
    long = "Cake order karna hai. " * 50
    await write(db, long, local_id="cake")
    await make_indexer(FakeEmbedder()).index_all()

    failed, found = await call("search_notes", question="Which cake?", limit=1)
    [note] = found["notes"]
    assert (failed, note["id"], note["title"]) == (False, "cake", "Zara")
    assert len(note["snippet"]) < 250

    failed, whole = await call("read_note", id=note["id"])
    assert (failed, whole["text"]) == (False, long)


async def test_notes_of_somebody_else_are_never_shown(db: AsyncSession) -> None:
    await add_user(db, OTHER, "ali@example.com")
    await write(db, "Cake", local_id="hers", user_id=OTHER)
    await write(db, "Gaari", local_id="mine")
    await make_indexer(FakeEmbedder()).index_all()

    found = (await call("search_notes", question="cake"))[1]["notes"]
    assert [note["id"] for note in found] == ["mine"]
    failed, message = await call("read_note", id="hers")
    assert failed and "There is no note with this id" in message


async def test_nothing_is_shown_when_the_user_has_switched_it_off(db: AsyncSession) -> None:
    await write(db, "Cake", local_id="cake")
    await db.execute(update(User).where(User.id == USER_ID).values(ask_my_notes=False))
    await db.commit()

    for tool, fields in (("search_notes", {"question": "cake"}), ("read_note", {"id": "cake"})):
        failed, message = await call(tool, **fields)
        assert failed and "switched off" in message


async def test_without_the_user_or_the_database_the_ai_gets_a_reason(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "mcp_user_email", "nobody@example.com")
    failed, message = await call("read_note", id="x")
    assert failed and "MCP_USER_EMAIL" in message

    def no_database() -> None:
        raise OSError("private detail")

    monkeypatch.setattr(mcp, "SessionLocal", no_database)
    failed, message = await call("read_note", id="x")
    assert failed and "can't be reached" in message
    assert "private detail" not in message


async def test_a_wrong_question_never_reaches_the_search(db: AsyncSession) -> None:
    for fields in ({"question": " "}, {"question": "x" * 1_001}, {"question": "x", "limit": 21}):
        assert (await call("search_notes", **fields))[0]


async def test_the_database_refuses_to_write(db: AsyncSession) -> None:
    await db.execute(update(User).where(User.id == USER_ID).values(ask_my_notes=True))
    await db.commit()

    async with mcp.reading() as (reading, _):
        with pytest.raises(DBAPIError, match="read-only"):
            await reading.execute(text("DELETE FROM notes"))


async def test_as_a_program_the_log_does_not_break_the_conversation(db: AsyncSession) -> None:
    """Started like Claude Code does it. Without a key it logs a warning, and must not on stdout."""
    await write(db, "Cake order karna hai", local_id="cake")
    program = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server"],
        cwd=PROJECT_ROOT,
        env={
            **os.environ,
            "DATABASE_URL": TEST_DATABASE_URL,
            "MCP_USER_EMAIL": "sara@example.com",
            "LOG_LEVEL": "DEBUG",
        },
    )

    failed, found = await call("search_notes", start=program, question="Which cake?")

    assert (failed, found["found_by"], found["notes"][0]["id"]) == (False, "words", "cake")
