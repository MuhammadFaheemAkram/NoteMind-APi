import base64
import json
from collections.abc import Callable
from decimal import Decimal

import httpx2
import pytest
from google import genai
from google.genai import types

from app.ai.client import AiCall, AiError, AiProblem, CallEnd
from app.ai.gemini_keys import GeminiKeys
from app.ai.speech import (
    GOOGLE_SPEECH,
    ElevenLabsTranscriber,
    GeminiTranscriber,
    Recording,
)

RECORDING = Recording(b"sound", "audio/m4a")
WORDS = "Bilal ko 45,000 dena hai"
Handler = Callable[[httpx2.Request], httpx2.Response]


def google(
    handler: Handler, calls: list[AiCall], instructions: str | None = None
) -> GeminiTranscriber:
    options = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
    options.httpx_async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    gemini = GeminiKeys([genai.Client(api_key="test-key", http_options=options)])
    model = "gemini-3.5-flash-lite" if instructions else GOOGLE_SPEECH
    return GeminiTranscriber(gemini, model=model, record=calls.append, instructions=instructions)


def elevenlabs(handler: Handler, calls: list[AiCall]) -> ElevenLabsTranscriber:
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return ElevenLabsTranscriber(http, api_key="test-key", record=calls.append)


def google_answer(text: str = WORDS, status: str = "completed") -> dict:
    return {
        "id": "1",
        "status": status,
        "steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}],
        "usage": {"total_input_tokens": 1000, "total_output_tokens": 100},
    }


async def test_google_gets_the_sound_and_keeps_nothing() -> None:
    calls: list[AiCall] = []
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(200, json=google_answer())

    assert await google(handler, calls).transcribe(RECORDING) == WORDS
    assert await google(handler, calls, "Write it down.").transcribe(RECORDING) == WORDS

    speech, chat = (json.loads(request.content) for request in sent)
    sound = base64.b64encode(b"sound").decode()
    assert speech["input"][0]["content"] == [
        {"type": "audio", "data": sound, "mime_type": "audio/m4a"}
    ]
    assert speech["store"] is chat["store"] is False
    assert "/v1beta/" in str(sent[0].url)
    assert "system_instruction" not in speech
    assert chat["system_instruction"] == "Write it down."
    assert "transcription_config" not in chat["generation_config"]
    assert [(call.purpose, call.end, call.output_chars) for call in calls] == [
        ("voice", CallEnd.DONE, len(WORDS))
    ] * 2
    assert calls[0].cost_usd == Decimal("0.002")


async def test_elevenlabs_gets_the_file_and_counts_the_seconds() -> None:
    calls: list[AiCall] = []
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(200, json={"text": f" {WORDS} ", "audio_duration_secs": 36.0})

    assert await elevenlabs(handler, calls).transcribe(RECORDING) == WORDS

    [request] = sent
    assert request.headers["xi-api-key"] == "test-key"
    assert b"scribe_v3" in request.content and b"sound" in request.content
    assert calls[0].cost_usd == Decimal("0.002")


@pytest.mark.parametrize("service", [google, elevenlabs])
@pytest.mark.parametrize(
    ("status", "problem"),
    [(401, AiProblem.REFUSED), (429, AiProblem.BUSY), (503, AiProblem.UNAVAILABLE)],
)
async def test_failures_are_explained_and_logged(
    service: Callable[[Handler, list[AiCall]], GeminiTranscriber | ElevenLabsTranscriber],
    status: int,
    problem: AiProblem,
) -> None:
    calls: list[AiCall] = []
    error = {"error": {"code": "x", "message": "private"}}

    with pytest.raises(AiError) as caught:
        await service(lambda _: httpx2.Response(status, json=error), calls).transcribe(RECORDING)

    assert caught.value.problem == problem
    assert "private" not in str(caught.value)
    assert [call.end for call in calls] == [CallEnd.FAILED]


async def test_no_connection() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("private")

    for service in (google, elevenlabs):
        with pytest.raises(AiError) as caught:
            await service(handler, []).transcribe(RECORDING)
        assert caught.value.problem == AiProblem.UNAVAILABLE


async def test_silence_is_empty_and_half_an_answer_is_an_error() -> None:
    silent = [
        google(lambda _: httpx2.Response(200, json=google_answer("")), []),
        elevenlabs(lambda _: httpx2.Response(200, json={"text": ""}), []),
    ]
    assert [await service.transcribe(RECORDING) for service in silent] == ["", ""]

    cut_off = google(lambda _: httpx2.Response(200, json=google_answer(WORDS, "incomplete")), [])
    with pytest.raises(AiError) as caught:
        await cut_off.transcribe(RECORDING)
    assert caught.value.problem == AiProblem.BAD_ANSWER
