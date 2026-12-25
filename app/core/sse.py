"""Sends events as they come: one `data:` line of JSON and an empty line for each."""

import json
from collections.abc import AsyncGenerator, AsyncIterator, Mapping
from contextlib import aclosing

from fastapi.responses import StreamingResponse
from starlette.types import Send

Event = Mapping[str, object]


async def _encode(events: AsyncIterator[Event]) -> AsyncIterator[str]:
    async for event in events:
        # JSON writes a line break as \n, so one event always stays on one line.
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


class EventStreamResponse(StreamingResponse):
    """
    When the caller disconnects, Starlette cancels this response. `aclosing` then makes sure
    the events are closed right away, also when we were busy sending and not waiting for one.
    """

    media_type = "text/event-stream"

    def __init__(self, events: AsyncGenerator[Event]) -> None:
        self._events = events
        # Nginx would otherwise collect the pieces and send them all at once.
        super().__init__(_encode(events), headers={"X-Accel-Buffering": "no"})

    async def stream_response(self, send: Send) -> None:
        async with aclosing(self._events):
            await super().stream_response(send)
