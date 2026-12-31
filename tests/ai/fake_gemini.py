"""Google's real SDK, with a pretend server instead of the internet."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable

import httpx2
from google import genai
from google.genai import types

from app.ai.client import AiCall, GeminiClient
from app.ai.gemini_keys import GeminiKeys

MODEL = "gemini-3.5-flash-lite"
PRIVATE = "Private text"
Handler = Callable[[httpx2.Request], httpx2.Response]


def delta(text: str) -> dict:
    return {"event_type": "step.delta", "index": 0, "delta": {"type": "text", "text": text}}


def completed(status: str = "completed") -> dict:
    usage = {"total_input_tokens": 1000, "total_output_tokens": 90, "total_thought_tokens": 10}
    return {
        "event_type": "interaction.completed",
        "interaction": {"id": "1", "status": status, "usage": usage},
    }


ERROR = {"event_type": "error", "error": {"code": "internal", "message": PRIVATE}}


class Events(httpx2.AsyncByteStream):
    """Sends events like Gemini, and remembers how far it got and if we hung up."""

    def __init__(self, *events: dict, hang: bool = False) -> None:
        self.events = events
        self.hang = hang  # go silent after the last event, without ending
        self.sent = 0
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for event in self.events:
            self.sent += 1
            yield f"event: {event['event_type']}\ndata: {json.dumps(event)}\n\n".encode()
        if self.hang:
            await asyncio.Event().wait()

    async def aclose(self) -> None:
        self.closed = True

    def response(self) -> httpx2.Response:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=self)


def connect(
    handler: Handler, record: Callable[[AiCall], None], options: types.HttpOptions | None = None
) -> GeminiClient:
    options = options or types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
    options.httpx_async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    gemini = GeminiKeys([genai.Client(api_key="test-key", http_options=options)])
    return GeminiClient(gemini, model=MODEL, record=record)
