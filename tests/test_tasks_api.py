import json
import logging
from collections.abc import Callable, Iterator
from decimal import Decimal

import httpx2
import pytest
from httpx2 import AsyncClient

from app.main import app
from app.services.daily_budget import DailyBudget
from tests.ai.fake_gemini import ERROR, Events, completed, connect, delta

URL = "/api/v1/ai/tasks"
NOTE = {"content": "Friday tak API ready karni hai", "written_on": "2027-03-03"}
REAL = {
    "quote": "Friday tak API ready karni hai",
    "title": "API ready karni hai",
    "due_text": "Friday tak",
    "due_date": "2027-03-05",
}
UseGemini = Callable[[httpx2.Response], list[httpx2.Request]]


@pytest.fixture(autouse=True)
def clean_state() -> Iterator[None]:
    app.state.budget = DailyBudget(Decimal(1))
    yield
    app.state.ai = None


@pytest.fixture
def use_gemini() -> UseGemini:
    def use(response: httpx2.Response) -> list[httpx2.Request]:
        sent: list[httpx2.Request] = []

        def handler(request: httpx2.Request) -> httpx2.Response:
            sent.append(request)
            return response

        app.state.ai = connect(handler, lambda call: app.state.budget.add(call))
        return sent

    return use


def answer(*tasks: dict) -> httpx2.Response:
    return Events(delta(json.dumps({"tasks": tasks})), completed()).response()


async def test_gives_tasks_and_drops_one_without_a_real_quote(
    client: AsyncClient,
    auth: dict[str, str],
    use_gemini: UseGemini,
    caplog: pytest.LogCaptureFixture,
) -> None:
    sent = use_gemini(answer(REAL, {**REAL, "quote": "Invented words"}))

    with caplog.at_level(logging.DEBUG, logger="app"):
        response = await client.post(URL, headers=auth, json=NOTE)

    assert response.status_code == 200
    assert response.json() == {"tasks": [REAL]}
    assert "Wednesday 2027-03-03" in json.loads(sent[0].content)["system_instruction"]
    assert app.state.budget.spent_usd > 0
    ours = [record.getMessage() for record in caplog.records if record.name.startswith("app")]
    assert any("Dropped 1" in line for line in ours)
    assert not any("Invented" in line or "API ready" in line for line in ours)


async def test_nothing_to_do(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini
) -> None:
    use_gemini(answer())

    response = await client.post(URL, headers=auth, json=NOTE)

    assert (response.status_code, response.json()) == (200, {"tasks": []})


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (lambda: httpx2.Response(429, json={"error": {}}), "AI_BUSY"),
        (lambda: httpx2.Response(400, json={"error": {}}), "AI_UNAVAILABLE"),
        (lambda: Events(delta('{"tasks": ['), ERROR).response(), "AI_UNAVAILABLE"),
        (lambda: Events(delta('{"tasks": ['), completed()).response(), "AI_BAD_ANSWER"),
    ],
    ids=["busy", "wrong key", "error half-way", "not the right shape"],
)
async def test_a_failure_is_a_normal_error(
    client: AsyncClient,
    auth: dict[str, str],
    use_gemini: UseGemini,
    response: Callable[[], httpx2.Response],
    code: str,
) -> None:
    use_gemini(response())

    result = await client.post(URL, headers=auth, json=NOTE)

    assert result.status_code == 502
    assert result.json()["code"] == code
    assert result.json()["requestId"]


@pytest.mark.parametrize(
    "change",
    [{"content": " "}, {"content": "x" * 20_001}, {"written_on": "kal"}, {"written_on": None}],
)
async def test_bad_input_never_reaches_the_model(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini, change: dict[str, object]
) -> None:
    sent = use_gemini(answer())

    response = await client.post(URL, headers=auth, json={**NOTE, **change})

    assert response.status_code == 422
    assert sent == []


async def test_needs_a_token(client: AsyncClient, use_gemini: UseGemini) -> None:
    sent = use_gemini(answer())

    assert (await client.post(URL, json=NOTE)).status_code == 401
    assert sent == []


async def test_the_daily_limit(
    client: AsyncClient, auth: dict[str, str], use_gemini: UseGemini
) -> None:
    sent = use_gemini(answer())
    app.state.budget = DailyBudget(Decimal(0))

    response = await client.post(URL, headers=auth, json=NOTE)

    assert (response.status_code, response.json()["code"]) == (429, "DAILY_LIMIT_REACHED")
    assert sent == []
