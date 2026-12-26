"""Saves every AI call in the database, without letting an answer wait for it."""

import asyncio
import logging
from datetime import UTC, datetime, time
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.client import AiCall
from app.models import LlmCall

logger = logging.getLogger(__name__)

LAST_CHANCE_SECONDS = 5


class CallLog:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions
        self._waiting: asyncio.Queue[LlmCall] = asyncio.Queue()

    def add(self, call: AiCall, cost_usd: Decimal) -> None:
        self._waiting.put_nowait(
            LlmCall(
                created_at=datetime.now(UTC),
                purpose=call.purpose,
                model=call.model,
                ended=call.end,
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                cost_usd=cost_usd,
                duration_ms=call.duration_ms,
            )
        )

    async def run(self) -> None:
        """Until it is cancelled. A call that can't be saved is lost, and only logged."""
        while True:
            call = await self._waiting.get()
            try:
                async with self._sessions() as db:
                    db.add(call)
                    await db.commit()
            except Exception as error:
                logger.error("An AI call was not saved: %s", type(error).__name__)
            finally:
                self._waiting.task_done()

    async def finish(self) -> None:
        """Before the server stops: save what is left, but don't wait for ever."""
        try:
            async with asyncio.timeout(LAST_CHANCE_SECONDS):
                await self._waiting.join()
        except TimeoutError:
            logger.error("%d AI calls were not saved", self._waiting.qsize())

    async def spent_today(self) -> Decimal:
        midnight = datetime.combine(datetime.now(UTC).date(), time.min, tzinfo=UTC)
        async with self._sessions() as db:
            spent = await db.scalar(
                select(func.sum(LlmCall.cost_usd)).where(LlmCall.created_at >= midnight)
            )
        return spent or Decimal(0)
