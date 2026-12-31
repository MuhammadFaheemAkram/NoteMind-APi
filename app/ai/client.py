"""The only file that talks to the chat model. To change provider, change this file."""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol

from google import genai
from google.genai import interactions, types

# The SDK has no public name for its errors yet. The version is fixed in requirements.txt, and
# tests/ai/test_client.py fails if an update moves them.
from google.genai._interactions import APIError

from app.ai.gemini_keys import GeminiKeys, split_keys

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 20  # the longest silence we accept, not the length of the whole answer
TRIES = 2  # only for starting. Once a piece has arrived, we never start again
# Not 429, too many requests: the SDK would wait up to a minute while the user looks at a
# loading screen. "Busy, try again" right away is better.
RETRY_STATUS_CODES = [408, 500, 502, 503, 504]
MAX_OUTPUT_TOKENS = 2000  # stops an answer that never ends, for all tools with a short answer

# USD for one million tokens: input, output. On the free tier nothing is charged, and this is
# what the call would cost. From ai.google.dev/gemini-api/docs/pricing, 25 December 2026.
PRICES = {
    "gemini-3.5-flash-lite": (Decimal("0.30"), Decimal("2.50")),
    "gemini-3.1-flash-lite": (Decimal("0.25"), Decimal("1.50")),
    "gemini-transcribe-1": (Decimal("1.25"), Decimal("7.50")),  # see speech.py
    "gemini-embedding-2": (Decimal("0.20"), Decimal("0")),  # see embeddings.py
    "gemini-embedding-001": (Decimal("0.15"), Decimal("0")),  # only for evals/compare_models.py
}


class AiProblem(StrEnum):
    BUSY = "busy"  # too many calls, or the free calls of today are used up
    UNAVAILABLE = "unavailable"  # no connection, too slow, or it stopped half-way
    REFUSED = "refused"  # the provider doesn't accept the call: a wrong key, model or request
    BAD_ANSWER = "bad_answer"  # cut off, blocked or empty


class AiError(Exception):
    """An AI call failed. The text is safe to log: it never has the words of a note."""

    def __init__(
        self, problem: AiProblem, detail: str, *, retry_after_seconds: int | None = None
    ) -> None:
        super().__init__(detail)
        self.problem = problem
        self.retry_after_seconds = retry_after_seconds  # only for BUSY, when Gemini tells us


class CallEnd(StrEnum):
    DONE = "done"
    STOPPED = "stopped"  # the caller left before the end. Not a failure
    FAILED = "failed"


@dataclass(frozen=True, kw_only=True)
class AiCall:
    """What we log about every call, however it ended. Never what was said."""

    purpose: str
    model: str
    end: CallEnd
    input_chars: int  # with output_chars, all we know about the size of a stopped call
    output_chars: int
    input_tokens: int | None  # Gemini counts at the very end, so None when we didn't get there
    output_tokens: int | None
    cost_usd: Decimal | None  # None without tokens, or for a model that is not in PRICES
    first_piece_ms: int | None  # what the user feels as "waiting"
    duration_ms: int


class AiClient(Protocol):
    def stream(
        self,
        *,
        purpose: str,
        instructions: str,
        content: str,
        max_output_tokens: int = MAX_OUTPUT_TOKENS,
        json_schema: dict[str, Any] | None = None,
    ) -> AsyncGenerator[str]:
        """
        Give the answer piece by piece, or raise AiError, also half-way.

        Use it inside `async with aclosing(...)`. Leaving a plain `async for` early does not
        close the generator at once, so the model would keep writing.

        With a json_schema, all pieces together are JSON of that shape. Only the shape is sure,
        not that the values are true.
        """
        ...


def http_options() -> types.HttpOptions:
    return types.HttpOptions(
        timeout=TIMEOUT_SECONDS * 1000,
        retry_options=types.HttpRetryOptions(attempts=TRIES, http_status_codes=RETRY_STATUS_CODES),
    )


def connect_to_gemini(api_keys: str) -> GeminiKeys:
    """`api_keys` is GEMINI_API_KEY: one key, or more with commas between them."""
    return GeminiKeys(
        [genai.Client(api_key=key, http_options=http_options()) for key in split_keys(api_keys)]
    )


class GeminiClient:
    def __init__(self, gemini: GeminiKeys, *, model: str, record: Callable[[AiCall], None]) -> None:
        if model not in PRICES:  # without a price, the daily limit would not work
            raise ValueError(f"Add the price of {model} to PRICES first")
        self._gemini = gemini
        self._model = model
        self._record = record

    async def stream(
        self,
        *,
        purpose: str,
        instructions: str,
        content: str,
        max_output_tokens: int = MAX_OUTPUT_TOKENS,
        json_schema: dict[str, Any] | None = None,
    ) -> AsyncGenerator[str]:
        started = time.perf_counter()
        first_piece_ms: int | None = None
        input_chars = len(instructions) + len(content)
        output_chars = 0
        usage: interactions.Usage | None = None
        end = CallEnd.FAILED
        try:
            events = await self._start(instructions, content, max_output_tokens, json_schema)
            async with events:  # leaving this block closes the connection to Gemini
                async for event in events:
                    match event:
                        case interactions.StepDelta(delta=interactions.TextDelta(text=text)):
                            if first_piece_ms is None:
                                first_piece_ms = _ms_since(started)
                            output_chars += len(text)
                            yield text
                        case interactions.InteractionCompletedEvent(interaction=result):
                            usage = result.usage
                            _check_finished(result.status, output_chars)
                            end = CallEnd.DONE
                        case interactions.ErrorEvent():
                            raise AiError(AiProblem.UNAVAILABLE, "Gemini sent an error half-way")
            if end is not CallEnd.DONE:
                raise AiError(AiProblem.UNAVAILABLE, "The stream ended without a last event")
        except APIError as error:
            raise explain_error(error) from error
        except (GeneratorExit, asyncio.CancelledError):  # the two ways a caller can leave
            if end is not CallEnd.DONE:
                end = CallEnd.STOPPED
            raise
        finally:  # runs in every case, so every call is logged
            self._log(
                purpose=purpose,
                end=end,
                input_chars=input_chars,
                output_chars=output_chars,
                usage=usage,
                first_piece_ms=first_piece_ms,
                duration_ms=_ms_since(started),
            )

    async def _start(
        self,
        instructions: str,
        content: str,
        max_output_tokens: int,
        json_schema: dict[str, Any] | None,
    ) -> interactions.AsyncStream[interactions.InteractionSSEEvent]:
        shape = {}
        if json_schema is not None:
            shape["response_format"] = {
                "type": "text",
                "mime_type": "application/json",
                "schema": json_schema,
            }
        return await self._gemini.call(
            lambda gemini: gemini.aio.interactions.create(
                model=self._model,
                system_instruction=instructions,
                input=content,
                generation_config={
                    "max_output_tokens": max_output_tokens,
                    "thinking_level": "minimal",  # thinking first would delay the first piece
                },
                store=False,  # Google should not keep the note for later calls
                stream=True,
                **shape,
            )
        )

    def _log(
        self,
        *,
        purpose: str,
        end: CallEnd,
        input_chars: int,
        output_chars: int,
        usage: interactions.Usage | None,
        first_piece_ms: int | None,
        duration_ms: int,
    ) -> None:
        input_tokens = output_tokens = None
        if usage is not None:
            input_tokens = usage.total_input_tokens or 0
            # Thinking is billed as output.
            output_tokens = (usage.total_output_tokens or 0) + (usage.total_thought_tokens or 0)
        call = AiCall(
            purpose=purpose,
            model=self._model,
            end=end,
            input_chars=input_chars,
            output_chars=output_chars,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=calculate_cost(self._model, input_tokens, output_tokens),
            first_piece_ms=first_piece_ms,
            duration_ms=duration_ms,
        )
        try:
            self._record(call)
        except Exception:  # a log that can't be saved must not cost the user the answer
            logger.exception("An AI call was not logged")


def calculate_cost(
    model: str, input_tokens: int | None, output_tokens: int | None
) -> Decimal | None:
    if input_tokens is None or output_tokens is None or model not in PRICES:
        return None
    input_price, output_price = PRICES[model]
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000


def _ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _check_finished(status: str, output_chars: int) -> None:
    if status != "completed":  # such as "incomplete", when it was cut off
        raise AiError(AiProblem.BAD_ANSWER, f"The answer was {status}")
    if output_chars == 0:
        raise AiError(AiProblem.BAD_ANSWER, "The answer was empty")


def explain_error(error: APIError) -> AiError:
    status = error.status_code
    if status is not None and status < 400:
        return AiError(AiProblem.BAD_ANSWER, "Gemini's reply could not be read")
    if status is None:
        return AiError(AiProblem.UNAVAILABLE, type(error).__name__)
    response = getattr(error, "response", None)
    return explain_status(status, response.headers.get("retry-after") if response else None)


def explain_status(status: int, retry_after: str | None) -> AiError:
    """For a status of 400 or more. `retry_after` is short for the limit per minute, long for the
    limit per day."""
    if status == 429:
        seconds = int(retry_after) if retry_after and retry_after.isdigit() else None
        detail = (
            f"Gemini answered 429, try again in {seconds} s" if seconds else "Gemini answered 429"
        )
        return AiError(AiProblem.BUSY, detail, retry_after_seconds=seconds)
    if status < 500 and status != 408:
        return AiError(AiProblem.REFUSED, f"Gemini answered {status}")
    return AiError(AiProblem.UNAVAILABLE, f"Gemini answered {status}")
