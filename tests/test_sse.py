import asyncio
from collections.abc import AsyncGenerator

import pytest
from starlette.types import Message

from app.core.sse import Event, EventStreamResponse


async def test_closes_the_events_when_cancelled_while_sending() -> None:
    closed = False

    async def events() -> AsyncGenerator[Event]:
        nonlocal closed
        try:
            yield {"delta": "one"}
            yield {"delta": "two"}
        finally:
            closed = True

    async def send(message: Message) -> None:
        if message["type"] == "http.response.body":
            raise asyncio.CancelledError

    # Kept in a variable, so Python can't clean up the events by itself.
    response = EventStreamResponse(events())
    with pytest.raises(asyncio.CancelledError):
        await response.stream_response(send)

    assert closed
