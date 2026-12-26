import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import SecretStr
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models import LlmCall
from app.services.call_log import CallLog
from app.services.daily_budget import DailyBudget
from tests.test_indexer import call


async def test_calls_are_saved_and_counted_for_today(db: AsyncSession) -> None:
    calls = CallLog(SessionLocal)
    writer = asyncio.create_task(calls.run())
    calls.add(call(), Decimal("0.10"))
    calls.add(call(None), Decimal("0.02"))
    calls.add(call(), Decimal("5"))
    await calls.finish()
    writer.cancel()
    yesterday = datetime.now(UTC) - timedelta(days=1)
    await db.execute(update(LlmCall).where(LlmCall.cost_usd == 5).values(created_at=yesterday))
    await db.commit()

    assert await calls.spent_today() == Decimal("0.12")
    first = await db.scalar(select(LlmCall).order_by(LlmCall.id))
    assert (first.purpose, first.ended, first.input_tokens) == ("index", "done", 5)


async def test_without_a_database_the_answer_still_works(
    caplog: pytest.LogCaptureFixture,
) -> None:
    nobody = create_async_engine("postgresql+asyncpg://localhost:1/nothing")
    calls = CallLog(async_sessionmaker(nobody))
    writer = asyncio.create_task(calls.run())

    calls.add(call(), Decimal("0.10"))
    with caplog.at_level(logging.ERROR):
        await calls.finish()
    writer.cancel()

    assert "not saved" in caplog.text


async def test_a_restart_goes_on_with_the_daily_limit(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wiring in main.py: a call reaches the budget, the database, and the next start."""
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("test-key"))
    try:
        for expected in ("0.10", "0.20"):
            app.state.budget = DailyBudget(Decimal(1))  # as after a restart
            async with app.router.lifespan_context(app):
                assert app.state.indexer is not None
                app.state.ai._record(call())
                assert app.state.budget.spent_usd == Decimal(expected)
    finally:
        app.state.budget = DailyBudget(Decimal(1))

    assert app.state.ai is None and app.state.indexer is None
    assert len(list(await db.scalars(select(LlmCall)))) == 2
