"""
The only file that turns speech into text. A recording goes in, and the words come out.

The app uses GOOGLE_SPEECH. The other two ways are only here for evals/run_voice.py, which showed
that it hears the names best (evals/VOICE_SCORES.md).
"""

import asyncio
import base64
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

import httpx2
from google.genai._interactions import APIError

from app.ai.client import (
    MAX_OUTPUT_TOKENS,
    AiCall,
    AiError,
    AiProblem,
    CallEnd,
    calculate_cost,
    explain_error,
    explain_status,
)
from app.ai.gemini_keys import GeminiKeys

logger = logging.getLogger(__name__)

PROMPT = (Path(__file__).parent / "prompts" / "voice.md").read_text(encoding="utf-8")
GOOGLE_SPEECH = "gemini-transcribe-1"
ELEVENLABS_SPEECH = "scribe_v3"
ELEVENLABS_URL = "https://api.elevenlabs.io/v1/speech-to-text"
ELEVENLABS_USD_PER_HOUR = Decimal("0.20")  # elevenlabs.io/pricing/api, 30 December 2026
# The text comes at the end and not in pieces, so this is the time for the whole recording.
TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class Recording:
    audio: bytes
    mime_type: str  # such as audio/m4a


@dataclass
class _Usage:
    """What we know about a call when it is over."""

    end: CallEnd = CallEnd.FAILED
    output_chars: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: Decimal | None = None


class Transcriber(Protocol):
    model: str

    async def transcribe(self, recording: Recording) -> str:
        """Everything that was said, in one text. Empty for silence. Raises AiError."""
        ...


class GeminiTranscriber:
    """
    With Google's speech model, or with a chat model that also understands sound. Only the chat
    model reads a prompt, so only that one can be asked for Roman Urdu.
    """

    def __init__(
        self,
        gemini: GeminiKeys,
        *,
        model: str,
        record: Callable[[AiCall], None],
        instructions: str | None = None,
    ) -> None:
        self.model = model
        self._gemini = gemini
        self._record = record
        self._instructions = instructions

    async def transcribe(self, recording: Recording) -> str:
        return await _logged(self.model, self._record, lambda usage: self._ask(recording, usage))

    async def _ask(self, recording: Recording, usage: _Usage) -> str:
        options: dict[str, Any]
        if self._instructions is None:
            # No languages: it finds them by itself, also when they change in one sentence.
            options = {
                "generation_config": {"transcription_config": {"language_codes": []}},
                "api_version": "v1beta",  # the speech model is only there
            }
        else:
            options = {
                "system_instruction": self._instructions,
                "generation_config": {
                    "max_output_tokens": MAX_OUTPUT_TOKENS,
                    "thinking_level": "minimal",
                },
            }
        audio = base64.b64encode(recording.audio).decode()
        try:
            result = await self._gemini.call(
                lambda gemini: gemini.aio.interactions.create(
                    model=self.model,
                    input=[{"type": "audio", "data": audio, "mime_type": recording.mime_type}],
                    store=False,  # Google should not keep the recording for later calls
                    timeout=TIMEOUT_SECONDS,
                    **options,
                )
            )
        except APIError as error:
            raise explain_error(error) from error
        if result.usage is not None:
            usage.input_tokens = result.usage.total_input_tokens or 0
            usage.output_tokens = (result.usage.total_output_tokens or 0) + (
                result.usage.total_thought_tokens or 0
            )
            usage.cost_usd = calculate_cost(self.model, usage.input_tokens, usage.output_tokens)
        if result.status != "completed":  # such as "incomplete", when it was cut off
            raise AiError(AiProblem.BAD_ANSWER, f"The answer was {result.status}")
        return (result.output_text or "").strip()


class ElevenLabsTranscriber:
    model = ELEVENLABS_SPEECH

    def __init__(
        self, http: httpx2.AsyncClient, *, api_key: str, record: Callable[[AiCall], None]
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._record = record

    async def transcribe(self, recording: Recording) -> str:
        return await _logged(self.model, self._record, lambda usage: self._ask(recording, usage))

    async def _ask(self, recording: Recording, usage: _Usage) -> str:
        try:
            response = await self._http.post(
                ELEVENLABS_URL,
                headers={"xi-api-key": self._api_key},
                data={"model_id": self.model, "tag_audio_events": "false"},
                files={"file": ("recording", recording.audio, recording.mime_type)},
                timeout=TIMEOUT_SECONDS,
            )
        except httpx2.HTTPError as error:
            raise AiError(AiProblem.UNAVAILABLE, type(error).__name__) from error
        if response.status_code >= 400:
            problem = explain_status(response.status_code, response.headers.get("retry-after"))
            raise AiError(problem.problem, f"ElevenLabs answered {response.status_code}")
        answer = response.json()
        seconds = Decimal(str(answer.get("audio_duration_secs") or 0))
        usage.cost_usd = seconds * ELEVENLABS_USD_PER_HOUR / 3600
        return str(answer.get("text") or "").strip()


async def _logged(
    model: str, record: Callable[[AiCall], None], ask: Callable[[_Usage], Any]
) -> str:
    """Runs one call, and logs it however it ends. Never the words."""
    started = time.perf_counter()
    usage = _Usage()
    try:
        text: str = await ask(usage)
        usage.end, usage.output_chars = CallEnd.DONE, len(text)
        return text
    except asyncio.CancelledError:
        usage.end = CallEnd.STOPPED
        raise
    finally:
        record(
            AiCall(
                purpose="voice",
                model=model,
                end=usage.end,
                input_chars=0,
                output_chars=usage.output_chars,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cost_usd=usage.cost_usd,
                first_piece_ms=None,
                duration_ms=round((time.perf_counter() - started) * 1000),
            )
        )
