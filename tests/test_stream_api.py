import json
import logging
from collections.abc import Callable, Iterator
from decimal import Decimal

import httpx2
import pytest
from httpx2 import AsyncClient

from app.ai.client import AiCall
from app.main import app
from app.services.daily_budget import DailyBudget
from tests.ai.fake_gemini import ERROR, Events, completed, connect, delta

URL = "/api/v1/ai/stream"
NOTE = {"tool": "summary", "content": "My private note"}
UseGemini = Callable[..., None]


@pytest.fixture(autouse=True)
def clean_state() -> Iterator[None]:
    app.state.budget = DailyBudget(Decimal(1))
    yield
    app.state.ai = None


@pytest.fixture
def use_gemini() -> UseGemini:
    def use(response: httpx2.Response, sent: list[httpx2.Request] | None = None) -> None:
        def handler(request: httpx2.Request) -> httpx2.Response:
            if sent is not None:
                sent.append(request)
            return response

        app.state.ai = connect(handler, lambda call: app.state.budget.add(call))

    return use


def read_events(body: str) -> list[dict]:
    """The way an app should read it: strict, so a change in the format fails."""
    assert body.endswith("\n\n")
    blocks = body.removesuffix("\n\n").split("\n\n")
    assert all(block.startswith("data: ") and "\n" not in block for block in blocks)
    return [json.loads(block.removeprefix("data: ")) for block in blocks]


async def test_streams_the_pieces_and_ends_with_done(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini
) -> None:
    sent: list[httpx2.Request] = []
    use_gemini(Events(delta("OTP\n"), delta("پاس ورڈ نہیں"), completed()).response(), sent)

    response = await client.post(URL, headers=auth, json={**NOTE, "max_points": 5})

    assert response.status_code == 200
    assert response.headers["Content-Type"] == "text/event-stream; charset=utf-8"
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.headers["X-Accel-Buffering"] == "no"
    assert "پاس ورڈ" in response.text  # not as \u0067: smaller, and readable in curl
    assert read_events(response.text) == [
        {"delta": "OTP\n"},
        {"delta": "پاس ورڈ نہیں"},
        {"done": True},
    ]
    body = json.loads(sent[0].content)
    assert "at most 5 short points" in body["system_instruction"]
    assert app.state.budget.spent_usd == Decimal("0.00055")


@pytest.mark.parametrize(
    ("response", "events"),
    [
        (lambda: Events(delta("OTP"), ERROR).response(), [{"delta": "OTP"}, "AI_UNAVAILABLE"]),
        (lambda: Events(delta("OTP")).response(), [{"delta": "OTP"}, "AI_UNAVAILABLE"]),
        (
            lambda: Events(delta("OTP"), completed("incomplete")).response(),
            [{"delta": "OTP"}, "AI_BAD_ANSWER"],
        ),
        (lambda: httpx2.Response(429, json={"error": {}}), ["AI_BUSY"]),
        (lambda: httpx2.Response(400, json={"error": {}}), ["AI_UNAVAILABLE"]),
    ],
    ids=["error half-way", "just stops", "cut off", "busy", "wrong key"],
)
async def test_a_failure_is_the_last_event(
    client: AsyncClient,
    auth: dict[str, str],
    use_gemini: UseGemini,
    response: Callable[[], httpx2.Response],
    events: list[object],
) -> None:
    use_gemini(response())

    answer = await client.post(URL, headers=auth, json=NOTE)

    assert answer.status_code == 200
    assert read_events(answer.text) == [*events[:-1], {"error": events[-1]}]


async def test_action_items(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini
) -> None:
    sent: list[httpx2.Request] = []
    use_gemini(Events(delta("Call "), delta("the bank"), completed()).response(), sent)

    response = await client.post(URL, headers=auth, json={**NOTE, "tool": "action_items"})

    assert read_events(response.text) == [{"delta": "Call "}, {"delta": "the bank"}, {"done": True}]
    assert "things to do" in json.loads(sent[0].content)["system_instruction"]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"tool": "summary"}, "at most 3 short points"),
        ({"tool": "key_points"}, "at most 5 points"),
        ({"tool": "key_points", "max_points": 4}, "at most 4 points"),
        ({"tool": "improve_writing"}, "clean up one personal note"),
    ],
)
async def test_each_tool_has_its_own_prompt(
    client: AsyncClient,
    auth: dict[str, str],
    use_gemini: UseGemini,
    body: dict[str, object],
    expected: str,
) -> None:
    sent: list[httpx2.Request] = []
    use_gemini(Events(delta("OTP"), completed()).response(), sent)

    response = await client.post(URL, headers=auth, json={**NOTE, **body})

    assert read_events(response.text) == [{"delta": "OTP"}, {"done": True}]
    assert expected in json.loads(sent[0].content)["system_instruction"]


async def test_a_long_note_can_be_improved_without_being_cut_off(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini
) -> None:
    sent: list[httpx2.Request] = []
    use_gemini(Events(delta("OTP"), completed()).response(), sent)

    for size in (10, 20_000):
        note = {"tool": "improve_writing", "content": "x" * size}
        await client.post(URL, headers=auth, json=note)

    limits = [json.loads(r.content)["generation_config"]["max_output_tokens"] for r in sent]
    assert limits == [2000, 20_000]


async def test_no_action_items_is_only_done(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini
) -> None:
    use_gemini(Events(delta("NO"), delta("NE"), completed()).response())

    response = await client.post(URL, headers=auth, json={**NOTE, "tool": "action_items"})

    assert read_events(response.text) == [{"done": True}]


async def test_ask(client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini) -> None:
    sent: list[httpx2.Request] = []
    use_gemini(Events(delta("By 3 am."), completed()).response(), sent)
    question = {"tool": "ask", "question": " When do I leave? "}

    response = await client.post(URL, headers=auth, json={**NOTE, **question})

    assert read_events(response.text) == [{"delta": "By 3 am."}, {"done": True}]
    assert "<question>\nWhen do I leave?\n</question>" in sent[0].content.decode("unicode_escape")


async def test_a_bug_is_the_last_event_too(client: AsyncClient, auth: dict[str, str]) -> None:
    class Broken:
        async def stream(self, **_: str):  # noqa: ANN202
            yield "OTP"
            raise RuntimeError("secret detail")

    app.state.ai = Broken()

    response = await client.post(URL, headers=auth, json=NOTE)

    assert read_events(response.text) == [{"delta": "OTP"}, {"error": "INTERNAL_ERROR"}]


async def test_the_note_and_the_answer_are_never_logged(
    client: AsyncClient,
    auth: dict[str, str],
    use_gemini: UseGemini,
    caplog: pytest.LogCaptureFixture,
) -> None:
    use_gemini(Events(delta("private answer"), ERROR).response())

    with caplog.at_level(logging.DEBUG, logger="app"):
        await client.post(URL, headers=auth, json=NOTE)

    ours = [record.getMessage() for record in caplog.records if record.name.startswith("app")]
    assert any("The summary failed" in line for line in ours)
    assert not any("rivate" in line for line in ours)


@pytest.mark.parametrize(
    "change",
    [
        {"content": "  \n"},
        {"content": "x" * 20_001},
        {"tool": "poem"},
        {"max_points": 0},
        {"tool": "ask"},
        {"tool": "ask", "question": " "},
        {"tool": "ask", "question": "x" * 501},
    ],
    ids=[
        "empty",
        "too long",
        "unknown tool",
        "no points",
        "no question",
        "empty question",
        "long question",
    ],
)
async def test_bad_input_never_reaches_the_model(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini, change: dict[str, object]
) -> None:
    sent: list[httpx2.Request] = []
    use_gemini(Events(completed()).response(), sent)

    response = await client.post(URL, headers=auth, json={**NOTE, **change})

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert sent == []


async def test_the_daily_limit_is_a_normal_error(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini
) -> None:
    sent: list[httpx2.Request] = []
    use_gemini(Events(completed()).response(), sent)
    app.state.budget = DailyBudget(Decimal(0))

    response = await client.post(URL, headers=auth, json=NOTE)

    assert response.status_code == 429
    assert response.json()["code"] == "DAILY_LIMIT_REACHED"
    assert int(response.headers["Retry-After"]) > 0
    assert sent == []


async def test_without_a_key(client: AsyncClient, auth: dict[str, str]) -> None:
    async with app.router.lifespan_context(app):  # the tests have an empty GEMINI_API_KEY
        response = await client.post(URL, headers=auth, json=NOTE)

    assert response.status_code == 503
    assert response.json()["code"] == "AI_UNAVAILABLE"


async def test_calls_count_for_the_limit_in_the_real_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    """The wiring in main.py: every call the client records reaches the budget."""
    from pydantic import SecretStr

    from app.core.config import settings

    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("test-key"))
    async with app.router.lifespan_context(app):
        call = {"purpose": "x", "model": "gemini-3.5-flash-lite", "end": "done"}
        numbers = {"input_chars": 1, "output_chars": 1, "input_tokens": 1, "output_tokens": 1}
        times = {"first_piece_ms": 1, "duration_ms": 1}
        app.state.ai._record(AiCall(**call, **numbers, **times, cost_usd=Decimal("0.5")))

        assert app.state.budget.spent_usd == Decimal("0.5")
