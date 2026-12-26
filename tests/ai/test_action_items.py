from collections.abc import AsyncGenerator

import pytest

from app.ai.action_items import stream_action_items


class FakeAi:
    def __init__(self, *pieces: str) -> None:
        self.pieces = pieces
        self.sent: dict[str, str] = {}
        self.closed = False

    async def stream(self, *, purpose: str, instructions: str, content: str) -> AsyncGenerator[str]:
        self.sent = {"purpose": purpose, "instructions": instructions, "content": content}
        try:
            for piece in self.pieces:
                yield piece
        finally:
            self.closed = True


@pytest.mark.parametrize(
    ("pieces", "expected"),
    [
        (["Call the bank\n", "Buy milk"], ["Call the bank\n", "Buy milk"]),
        (["N", "o sugar: tell Ali"], ["No sugar: tell Ali"]),
        (["NO", "NE", "\n"], []),
        (["NONE."], []),
        (["NONE of the bills are paid: pay them"], ["NONE of the bills are paid: pay them"]),
        (["NO"], ["NO"]),
        ([" "], []),
    ],
)
async def test_nothing_to_do_gives_no_text(pieces: list[str], expected: list[str]) -> None:
    assert [piece async for piece in stream_action_items(FakeAi(*pieces), "note")] == expected


async def test_the_note_is_marked_and_kept_out_of_the_instructions() -> None:
    ai = FakeAi("Bank jana")

    [_ async for _ in stream_action_items(ai, "Kal bank jana hai, {password}")]

    assert ai.sent["purpose"] == "action_items"
    assert ai.sent["content"] == "<note>\nKal bank jana hai, {password}\n</note>"
    assert "password" not in ai.sent["instructions"]
    assert "- Write in Roman Urdu" in ai.sent["instructions"]


async def test_leaving_early_closes_the_call() -> None:
    ai = FakeAi("Call the bank\n", "Buy milk")
    tasks = stream_action_items(ai, "note")

    await anext(tasks)
    await tasks.aclose()

    assert ai.closed
