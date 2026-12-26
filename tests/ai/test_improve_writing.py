from collections.abc import AsyncGenerator

import pytest

from app.ai.improve_writing import stream_improved


class FakeAi:
    def __init__(self) -> None:
        self.instructions = ""

    async def stream(self, *, instructions: str, **_: object) -> AsyncGenerator[str]:
        self.instructions = instructions
        yield "Bank jana hai."


@pytest.mark.parametrize(
    ("note", "example", "other"),
    [("kal bank jna hai", "kar raha", "please"), ("call the bnk", "please", "kar raha")],
)
async def test_the_example_is_in_the_language_of_the_note(
    note: str, example: str, other: str
) -> None:
    ai = FakeAi()

    [_ async for _ in stream_improved(ai, note)]

    assert example in ai.instructions
    assert other not in ai.instructions
