"""Google's real SDK with a pretend server, which answers differently for each key."""

import asyncio
import logging

import httpx2
import pytest
from google import genai
from google.genai import types

from app.ai.client import AiCall, AiError, AiProblem, CallEnd, GeminiClient, connect_to_gemini
from app.ai.embeddings import DIMENSIONS, GeminiEmbedder
from app.ai.gemini_keys import GeminiKeys, split_keys
from app.ai.speech import GOOGLE_SPEECH, GeminiTranscriber, Recording
from tests.ai.fake_gemini import ERROR, MODEL, PRIVATE, Events, completed, delta

WRONG_KEY = {"error": {"code": 400, "message": "API key not valid.", "status": "INVALID_ARGUMENT"}}


class Google:
    """`refused` has the status for each key that doesn't work."""

    def __init__(self, **refused: int | httpx2.Response) -> None:
        self.refused = refused
        self.used: list[str] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        key = request.headers["x-goog-api-key"]
        self.used.append(key)
        refused = self.refused.get(key)
        if isinstance(refused, httpx2.Response):
            return refused
        if refused:
            return httpx2.Response(refused, json={"error": {"code": refused, "message": PRIVATE}})
        if "mbedContent" in str(request.url):
            return httpx2.Response(200, json={"embeddings": [{"values": [0.5] * DIMENSIONS}]})
        if GOOGLE_SPEECH.encode() in request.content:
            text = [{"type": "text", "text": "Salam"}]
            step = {"type": "model_output", "content": text}
            return httpx2.Response(200, json={"id": "1", "status": "completed", "steps": [step]})
        return Events(delta("Hello"), completed()).response()

    def keys(self, *names: str) -> GeminiKeys:
        def client(name: str) -> genai.Client:
            options = types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
                httpx_async_client=httpx2.AsyncClient(transport=httpx2.MockTransport(self)),
            )
            return genai.Client(api_key=name, http_options=options)

        return GeminiKeys([client(name) for name in names])


async def ask(keys: GeminiKeys, calls: list[AiCall] | None = None) -> str:
    record = (calls if calls is not None else []).append
    client = GeminiClient(keys, model=MODEL, record=record)
    answer = client.stream(purpose="test", instructions="", content=PRIVATE)
    return "".join([piece async for piece in answer])


def busy(seconds: int) -> httpx2.Response:
    return httpx2.Response(429, headers={"retry-after": str(seconds)}, json={"error": {}})


@pytest.mark.parametrize("status", [401, 402, 403, 429])
async def test_the_same_question_goes_to_the_next_key(status: int) -> None:
    google = Google(one=status)
    calls: list[AiCall] = []

    assert await ask(google.keys("one", "two"), calls) == "Hello"

    assert google.used == ["one", "two"]
    assert [call.end for call in calls] == [CallEnd.DONE]  # one question is one call in the log


async def test_a_wrong_key_can_also_be_a_400() -> None:
    google = Google(one=httpx2.Response(400, json=WRONG_KEY))
    assert await ask(google.keys("one", "two")) == "Hello"


async def test_stays_on_the_key_that_works() -> None:
    google = Google(one=429)
    keys = google.keys("one", "two", "three")

    await ask(keys)
    await ask(keys)

    assert google.used == ["one", "two", "two"]


async def test_after_the_last_key_the_first_one_gets_a_new_chance() -> None:
    google = Google(one=429)
    keys = google.keys("one", "two")
    await ask(keys)

    google.refused = {"two": 429}  # the next day
    assert await ask(keys) == "Hello"

    assert google.used == ["one", "two", "two", "one"]


async def test_each_key_is_tried_once_when_none_works() -> None:
    google = Google(one=busy(40_000), two=busy(20), three=401)

    with pytest.raises(AiError) as caught:
        await ask(google.keys("one", "two", "three"))

    assert google.used == ["one", "two", "three"]
    assert caught.value.problem is AiProblem.BUSY  # and not "a wrong key"
    assert caught.value.retry_after_seconds == 20  # the soonest


async def test_only_wrong_keys_are_not_busy() -> None:
    with pytest.raises(AiError) as caught:
        await ask(Google(one=401, two=403).keys("one", "two"))
    assert caught.value.problem is AiProblem.REFUSED


@pytest.mark.parametrize("status", [400, 404, 500, 503])
async def test_another_key_does_not_help_against_other_errors(status: int) -> None:
    google = Google(one=status)
    with pytest.raises(AiError):
        await ask(google.keys("one", "two"))
    assert google.used == ["one"]


async def test_never_starts_again_in_the_middle_of_an_answer() -> None:
    google = Google(one=Events(delta("Hel"), ERROR).response())
    with pytest.raises(AiError):
        await ask(google.keys("one", "two"))
    assert google.used == ["one"]


async def test_two_questions_at_the_same_time_skip_no_key() -> None:
    google = Google(one=429)
    keys = google.keys("one", "two", "three")

    assert await asyncio.gather(ask(keys), ask(keys)) == ["Hello", "Hello"]

    assert sorted(google.used) == ["one", "one", "two", "two"]


async def test_search_and_voice_switch_too() -> None:
    google = Google(one=429)
    embedder = GeminiEmbedder(google.keys("one", "two"), record=lambda _: None)
    assert len(await embedder.embed_question("Kya?")) == DIMENSIONS

    speech = GeminiTranscriber(
        google.keys("one", "two"), model=GOOGLE_SPEECH, record=lambda _: None
    )
    await speech.transcribe(Recording(b"sound", "audio/m4a"))

    assert google.used == ["one", "two"] * 2


async def test_the_log_has_the_position_and_never_the_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="app"):
        await ask(Google(**{"secret-one": 429}).keys("secret-one", "secret-two"))
    assert "Gemini key 1 of 2 answered 429, next is key 2" in caplog.text
    assert "secret" not in caplog.text
    assert PRIVATE not in caplog.text


def test_splits_at_the_comma() -> None:
    assert split_keys("one") == ["one"]
    assert split_keys(" one, two,,three ,one,") == ["one", "two", "three"]


def test_only_commas_are_no_key() -> None:
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        connect_to_gemini(" , ")
