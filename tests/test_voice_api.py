import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable

import httpx2
import pytest
from httpx2 import AsyncClient, Response

from app.ai.client import AiError, AiProblem
from app.ai.speech import Recording
from app.ai.tidy_note import TidyNote
from app.main import app
from app.schemas.voice import MAX_RECORDING_BYTES
from app.services import voice_service
from app.services.daily_budget import DailyUserLimit
from tests.ai.fake_gemini import ERROR, Events, completed, connect, delta

URL = "/api/v1/voice"
SPOKEN = "عمر نے table order کیا ہے"
NOTE = {"title": "Table order", "text": "Omar ne table order kiya hai."}
ANSWER = {
    "paragraphs": [[{"language": "Roman Urdu", "text": NOTE["text"]}]],
    "title": NOTE["title"],
}


class FakeSpeech:
    model = "fake"

    def __init__(self, answer: str | Exception = SPOKEN) -> None:
        self.answer = answer
        self.heard: list[Recording] = []

    async def transcribe(self, recording: Recording) -> str:
        self.heard.append(recording)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def speech() -> FakeSpeech:
    use_gemini(lambda: Events(delta(json.dumps(ANSWER)), completed()).response())
    app.state.speech = FakeSpeech()
    return app.state.speech


def use_gemini(answer: Callable[[], httpx2.Response]) -> None:
    app.state.ai = connect(lambda _: answer(), lambda call: None)


async def send(
    client: AsyncClient,
    auth: dict[str, str],
    audio: bytes | AsyncIterator[bytes] = b"sound",
    type: str = "audio/mp4",
) -> Response:
    return await client.post(URL, headers={**auth, "Content-Type": type}, content=audio)


async def test_gives_the_tidy_note_and_the_words(
    client: AsyncClient,
    auth: dict[str, str],
    speech: FakeSpeech,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="app"):
        response = await send(client, auth)

    assert response.status_code == 200
    assert response.json() == {
        "title": NOTE["title"],
        "content": NOTE["text"],
        "transcript": SPOKEN,
    }
    assert speech.heard == [Recording(b"sound", "audio/m4a")]  # Google's name for it
    ours = [record.getMessage() for record in caplog.records if record.name.startswith("app")]
    assert not any("Omar" in line or "عمر" in line for line in ours)


async def test_needs_a_login(client: AsyncClient, tables: None, speech: FakeSpeech) -> None:
    response = await send(client, {})
    assert (response.status_code, speech.heard) == (401, [])


@pytest.mark.parametrize("type", ["application/json", "video/mp4", "", "audio/flac"])
async def test_only_recordings(
    client: AsyncClient, auth: dict[str, str], speech: FakeSpeech, type: str
) -> None:
    response = await send(client, auth, type=type)
    assert (response.status_code, response.json()["code"]) == (415, "UNSUPPORTED_RECORDING")


async def test_too_large_is_stopped_early_and_costs_no_answer(
    client: AsyncClient, auth: dict[str, str], speech: FakeSpeech
) -> None:
    app.state.user_limit = DailyUserLimit(1)
    sent = 0

    async def endless() -> AsyncIterator[bytes]:
        nonlocal sent
        for _ in range(100):
            sent += 100_000
            yield b"x" * 100_000

    response = await send(client, auth, endless())
    assert (response.status_code, response.json()["code"]) == (413, "RECORDING_TOO_LARGE")
    assert speech.heard == []

    assert (await send(client, auth, b"x" * MAX_RECORDING_BYTES)).status_code == 200
    assert (await send(client, auth)).json()["code"] == "DAILY_LIMIT_REACHED"


@pytest.mark.parametrize("answer", ["", " ... "])
async def test_silence_makes_no_note(
    client: AsyncClient, auth: dict[str, str], speech: FakeSpeech, answer: str
) -> None:
    speech.answer = answer
    use_gemini(lambda: pytest.fail("The chat model would make something up"))

    response = await send(client, auth)

    assert (response.status_code, response.json()["code"]) == (422, "NO_SPEECH")


@pytest.mark.parametrize(
    ("problem", "code"),
    [
        (AiProblem.BUSY, "AI_BUSY"),
        (AiProblem.REFUSED, "AI_UNAVAILABLE"),
        (AiProblem.BAD_ANSWER, "AI_BAD_ANSWER"),
    ],
)
async def test_a_failure_while_listening(
    client: AsyncClient, auth: dict[str, str], speech: FakeSpeech, problem: AiProblem, code: str
) -> None:
    speech.answer = AiError(problem, "x")
    response = await send(client, auth)
    assert (response.status_code, response.json()["code"]) == (502, code)


async def test_a_failure_while_tidying(
    client: AsyncClient, auth: dict[str, str], speech: FakeSpeech
) -> None:
    use_gemini(lambda: Events(delta('{"paragraphs": '), completed()).response())
    response = await send(client, auth)
    assert (response.status_code, response.json()["code"]) == (502, "AI_BAD_ANSWER")


@pytest.mark.parametrize(("broken", "status"), [(1, 200), (2, 502)])
async def test_a_tidy_step_that_breaks_off_is_asked_once_more(
    client: AsyncClient, auth: dict[str, str], speech: FakeSpeech, broken: int, status: int
) -> None:
    good = Events(delta(json.dumps(ANSWER)), completed())
    waiting = [Events(delta("{"), ERROR)] * broken + [good]
    use_gemini(lambda: waiting.pop(0).response())

    response = await send(client, auth)

    assert (response.status_code, len(speech.heard)) == (status, 1)
    assert len(waiting) == (0 if status == 200 else 1)  # never a third time


async def test_too_slow(
    client: AsyncClient,
    auth: dict[str, str],
    speech: FakeSpeech,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def never(_: Recording) -> str:
        await asyncio.Event().wait()
        return ""

    monkeypatch.setattr(speech, "transcribe", never)
    monkeypatch.setattr(voice_service, "LONGEST_SECONDS", 0.01)

    response = await send(client, auth)

    assert (response.status_code, response.json()["code"]) == (502, "AI_UNAVAILABLE")


async def test_a_tidy_step_that_hangs_gets_a_second_call(
    client: AsyncClient,
    auth: dict[str, str],
    speech: FakeSpeech,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    async def hangs_once(ai: object, spoken: str) -> TidyNote:
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.Event().wait()
        return TidyNote(**NOTE)

    monkeypatch.setattr(voice_service, "tidy_up", hangs_once)
    monkeypatch.setattr(voice_service, "SECOND_TRY", 0.01)

    response = await send(client, auth)

    assert (response.status_code, calls, len(speech.heard)) == (200, 2, 1)


async def test_a_server_without_ai(client: AsyncClient, auth: dict[str, str]) -> None:
    response = await send(client, auth)
    assert (response.status_code, response.json()["code"]) == (503, "AI_UNAVAILABLE")
