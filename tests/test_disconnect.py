"""Over a real connection, because the test client can't hang up half-way."""

import asyncio
import socket
from collections.abc import AsyncIterator
from decimal import Decimal

import httpx2
import pytest
import uvicorn

from app.ai.client import AiCall, CallEnd
from app.main import app
from app.services.daily_budget import DailyBudget
from tests.ai.fake_gemini import Events, connect, delta

NOTE = {"tool": "summary", "content": "My note"}


@pytest.fixture
async def server_url() -> AsyncIterator[str]:
    app.state.budget = DailyBudget(Decimal(1))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        # The time limit is for when this breaks: then the test fails instead of hanging.
        config = uvicorn.Config(app, lifespan="off", log_config=None, timeout_graceful_shutdown=1)
        server = uvicorn.Server(config)
        running = asyncio.create_task(server.serve(sockets=[sock]))
        yield f"http://127.0.0.1:{sock.getsockname()[1]}/api/v1/ai/stream"
        server.should_exit = True
        await running
    app.state.ai = None


@pytest.mark.parametrize("pieces", [0, 1, 500], ids=["thinking", "half-way", "sending a lot"])
async def test_hanging_up_stops_the_model(
    server_url: str, auth: dict[str, str], pieces: int
) -> None:
    calls: list[AiCall] = []
    asked = asyncio.Event()
    # 500 pieces of 10,000 letters don't fit in the connection, so the server waits to send.
    text = "x" * (10_000 if pieces > 1 else 5)
    events = Events(*[delta(text)] * pieces, hang=True)

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked.set()
        return events.response()

    app.state.ai = connect(handler, calls.append)

    async with asyncio.timeout(5):
        async with httpx2.AsyncClient() as phone:
            async with phone.stream("POST", server_url, headers=auth, json=NOTE) as response:
                assert response.status_code == 200
                await asked.wait()
                if pieces:
                    await anext(response.aiter_raw())
        while not calls:  # the phone has gone. Nothing else tells the server to stop
            await asyncio.sleep(0.01)

    assert events.closed
    assert [call.end for call in calls] == [CallEnd.STOPPED]
