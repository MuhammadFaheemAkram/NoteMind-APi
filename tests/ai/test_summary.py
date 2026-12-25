import logging
from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest

from app.ai.call_log import log_call
from app.ai.client import AiCall, CallEnd
from app.ai.summary import stream_summary


class FakeAi:
    def __init__(self) -> None:
        self.sent: dict[str, str] = {}

    async def stream(self, *, purpose: str, instructions: str, content: str) -> AsyncGenerator[str]:
        self.sent = {"purpose": purpose, "instructions": instructions, "content": content}
        yield "Login will "
        yield "use OTP"


async def test_the_note_is_marked_and_kept_out_of_the_instructions() -> None:
    ai = FakeAi()

    pieces = [piece async for piece in stream_summary(ai, "OTP, not {password}", max_points=2)]

    assert pieces == ["Login will ", "use OTP"]
    assert ai.sent["content"] == "<note>\nOTP, not {password}\n</note>"
    assert "at most 2 short points" in ai.sent["instructions"]
    assert "password" not in ai.sent["instructions"]


@pytest.mark.parametrize(
    ("note", "line"),
    [
        ("Call the bank and ask about my card", "- Write in English."),
        ("Kal bank ko call karna hai", "- Write in Roman Urdu, which is"),
        ("Buy milk", "- Write in the language and script of the note."),
    ],
)
async def test_tells_the_model_which_language_to_use(note: str, line: str) -> None:
    ai = FakeAi()

    [_ async for _ in stream_summary(ai, note)]

    assert line in ai.sent["instructions"]


def test_the_log_line_has_the_numbers(caplog: pytest.LogCaptureFixture) -> None:
    call = AiCall(
        purpose="summary",
        model="m",
        end=CallEnd.DONE,
        input_chars=900,
        output_chars=40,
        input_tokens=200,
        output_tokens=30,
        cost_usd=Decimal("0.000135"),
        first_piece_ms=400,
        duration_ms=900,
    )

    with caplog.at_level(logging.INFO, logger="app.ai.calls"):
        log_call(call)

    assert "summary done: 200 tokens in, 30 out, cost $0.000135" in caplog.text
