import asyncio
import json
from contextlib import aclosing
from decimal import Decimal

import httpx2
import pytest
from google import genai

from app.ai.client import (
    AiCall,
    AiError,
    AiProblem,
    CallEnd,
    GeminiClient,
    calculate_cost,
    http_options,
)
from app.ai.gemini_keys import GeminiKeys
from tests.ai.fake_gemini import ERROR, MODEL, PRIVATE, Events, completed, connect, delta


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

    await read(connect(handler, calls.append), pieces)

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


async def test_sends_the_shape_only_when_there_is_one() -> None:
    sent: list[dict] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return Events(delta("{}"), completed()).response()

    client = connect(handler, lambda _: None)
    for schema in (None, {"type": "object"}):
        answer = client.stream(purpose="test", instructions="", content="x", json_schema=schema)
        assert [piece async for piece in answer] == ["{}"]

    assert "response_format" not in sent[0]
    assert sent[1]["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": {"type": "object"},
    }


async def test_leaving_early_hangs_up() -> None:
    calls: list[AiCall] = []
    pieces: list[str] = []
    events = Events(delta("one"), delta("two"), delta("three"), completed())

    await read(connect(lambda _: events.response(), calls.append), pieces, stop_after=1)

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
    task = asyncio.create_task(read(connect(lambda _: events.response(), calls.append), pieces))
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
        await read(connect(lambda _: events.response(), calls.append), pieces)

    assert pieces == ["Login will "]
    assert error.value.problem == problem
    assert PRIVATE not in str(error.value)
    [call] = calls
    assert call.end == CallEnd.FAILED
    assert call.input_tokens == tokens


async def test_an_empty_answer_is_a_failure() -> None:
    with pytest.raises(AiError) as error:
        await read(connect(lambda _: Events(completed()).response(), print), [])

    assert error.value.problem == AiProblem.BAD_ANSWER


@pytest.mark.parametrize(
    ("status", "problem"),
    [(429, AiProblem.BUSY), (400, AiProblem.REFUSED), (503, AiProblem.UNAVAILABLE)],
)
async def test_failing_before_the_first_piece(status: int, problem: AiProblem) -> None:
    calls: list[AiCall] = []

    with pytest.raises(AiError) as error:
        await read(
            connect(
                lambda _: httpx2.Response(status, json={"error": {"message": "x"}}), calls.append
            ),
            [],
        )

    assert error.value.problem == problem
    assert [call.end for call in calls] == [CallEnd.FAILED]


async def test_says_how_long_to_wait_when_busy() -> None:
    busy = httpx2.Response(429, headers={"retry-after": "1709"}, json={"error": {}})

    with pytest.raises(AiError, match="try again in 1709 s") as error:
        await read(connect(lambda _: busy, print), [])

    assert error.value.retry_after_seconds == 1709


@pytest.mark.parametrize("failure", [httpx2.ReadTimeout, httpx2.ConnectError])
async def test_no_connection(failure: type[httpx2.TransportError]) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise failure("no luck", request=request)

    with pytest.raises(AiError) as error:
        await read(connect(handler, print), [])

    assert error.value.problem == AiProblem.UNAVAILABLE


@pytest.mark.parametrize(("status", "tries"), [(429, 1), (503, 2)])
async def test_only_a_broken_server_gets_another_try(status: int, tries: int) -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(status, headers={"retry-after-ms": "1"}, json={"error": {}})

    with pytest.raises(AiError):
        await read(connect(handler, print, http_options()), [])

    assert len(sent) == tries


async def test_a_broken_log_does_not_lose_the_answer() -> None:
    def broken(call: AiCall) -> None:
        raise RuntimeError

    client = connect(lambda _: Events(delta("Hi"), completed()).response(), print)
    client._record = broken
    pieces: list[str] = []

    await read(client, pieces)

    assert pieces == ["Hi"]


def test_refuses_a_model_without_a_price() -> None:
    with pytest.raises(ValueError, match="another-model"):
        GeminiClient(
            GeminiKeys([genai.Client(api_key="test-key")]), model="another-model", record=print
        )


def test_cost_is_unknown_without_a_price_or_tokens() -> None:
    assert calculate_cost("another-model", 1, 1) is None
    assert calculate_cost(MODEL, None, None) is None
