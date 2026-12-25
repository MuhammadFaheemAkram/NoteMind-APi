"""Google's real SDK, with a pretend server instead of the internet."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from decimal import Decimal

import httpx2
import pytest
from google import genai
from google.genai import types

from app.ai.client import (
    AiCall,
    AiError,
    AiProblem,
    CallEnd,
    GeminiClient,
    calculate_cost,
    http_options,
)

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
    handler: Handler, calls: list[AiCall], options: types.HttpOptions | None = None
) -> GeminiClient:
    options = options or types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
    options.httpx_async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    gemini = genai.Client(api_key="test-key", http_options=options)
    return GeminiClient(gemini, model=MODEL, record=calls.append)


async def read(client: GeminiClient, pieces: list[str], stop_after: int | None = None) -> None:
    answer = client.stream(purpose="test", instructions="Read it.", content=PRIVATE)
    async with aclosing(answer):
        async for piece in answer:
            pieces.append(piece)
            if len(pieces) == stop_after:
                break


async def test_gives_the_pieces_and_logs_the_cost() -> None:
    calls: list[AiCall] = []
    pieces: list[str] = []
    sent: list[dict] = []
    events = Events(delta("Login will "), delta("use OTP"), completed())

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return events.response()

    await read(connect(handler, calls), pieces)

    assert pieces == ["Login will ", "use OTP"]
    assert events.closed
    assert sent[0]["model"] == MODEL
    assert sent[0]["system_instruction"] == "Read it."
    assert sent[0]["input"] == PRIVATE
    assert sent[0]["stream"] is True
    assert sent[0]["store"] is False
    [call] = calls
    assert (call.purpose, call.model, call.end) == ("test", MODEL, CallEnd.DONE)
    assert (call.input_tokens, call.output_tokens) == (1000, 100)  # thinking counts as output
    assert call.cost_usd == Decimal("0.00055")
    assert call.output_chars == len("Login will use OTP")
    assert call.first_piece_ms is not None


async def test_leaving_early_hangs_up() -> None:
    calls: list[AiCall] = []
    pieces: list[str] = []
    events = Events(delta("one"), delta("two"), delta("three"), completed())

    await read(connect(lambda _: events.response(), calls), pieces, stop_after=1)

    assert pieces == ["one"]
    assert events.closed
    assert events.sent < len(events.events)
    [call] = calls
    assert call.end == CallEnd.STOPPED
    assert call.output_tokens is None and call.cost_usd is None
    assert call.output_chars == 3


async def test_cancelling_while_waiting_hangs_up() -> None:
    """What happens when the phone disconnects while the model is thinking."""
    calls: list[AiCall] = []
    pieces: list[str] = []
    events = Events(delta("one"), hang=True)
    task = asyncio.create_task(read(connect(lambda _: events.response(), calls), pieces))
    async with asyncio.timeout(2):
        while not pieces:
            await asyncio.sleep(0)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert events.closed
    assert [call.end for call in calls] == [CallEnd.STOPPED]


@pytest.mark.parametrize(
    ("last", "problem", "tokens"),
    [
        ([ERROR], AiProblem.UNAVAILABLE, None),
        ([], AiProblem.UNAVAILABLE, None),
        ([completed("incomplete")], AiProblem.BAD_ANSWER, 1000),
    ],
    ids=["error event", "just stops", "cut off"],
)
async def test_failing_half_way_keeps_the_pieces_but_raises(
    last: list[dict], problem: AiProblem, tokens: int | None
) -> None:
    calls: list[AiCall] = []
    pieces: list[str] = []
    events = Events(delta("Login will "), *last)

    with pytest.raises(AiError) as error:
        await read(connect(lambda _: events.response(), calls), pieces)

    assert pieces == ["Login will "]
    assert error.value.problem == problem
    assert PRIVATE not in str(error.value)
    [call] = calls
    assert call.end == CallEnd.FAILED
    assert call.input_tokens == tokens


async def test_an_empty_answer_is_a_failure() -> None:
    with pytest.raises(AiError) as error:
        await read(connect(lambda _: Events(completed()).response(), []), [])

    assert error.value.problem == AiProblem.BAD_ANSWER


@pytest.mark.parametrize(
    ("status", "problem"),
    [(429, AiProblem.BUSY), (400, AiProblem.REFUSED), (503, AiProblem.UNAVAILABLE)],
)
async def test_failing_before_the_first_piece(status: int, problem: AiProblem) -> None:
    calls: list[AiCall] = []

    with pytest.raises(AiError) as error:
        await read(
            connect(lambda _: httpx2.Response(status, json={"error": {"message": "x"}}), calls), []
        )

    assert error.value.problem == problem
    assert [call.end for call in calls] == [CallEnd.FAILED]


@pytest.mark.parametrize("failure", [httpx2.ReadTimeout, httpx2.ConnectError])
async def test_no_connection(failure: type[httpx2.TransportError]) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise failure("no luck", request=request)

    with pytest.raises(AiError) as error:
        await read(connect(handler, []), [])

    assert error.value.problem == AiProblem.UNAVAILABLE


@pytest.mark.parametrize(("status", "tries"), [(429, 1), (503, 2)])
async def test_only_a_broken_server_gets_another_try(status: int, tries: int) -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(status, headers={"retry-after-ms": "1"}, json={"error": {}})

    with pytest.raises(AiError):
        await read(connect(handler, [], http_options()), [])

    assert len(sent) == tries


async def test_a_broken_log_does_not_lose_the_answer() -> None:
    def broken(call: AiCall) -> None:
        raise RuntimeError

    client = connect(lambda _: Events(delta("Hi"), completed()).response(), [])
    client._record = broken
    pieces: list[str] = []

    await read(client, pieces)

    assert pieces == ["Hi"]


def test_cost_is_unknown_without_a_price_or_tokens() -> None:
    assert calculate_cost("another-model", 1, 1) is None
    assert calculate_cost(MODEL, None, None) is None
