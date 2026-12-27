from collections.abc import AsyncGenerator

import pytest

from app.ai.ask import stream_answer

NOTE = "Kal bank jana hai, {password}"


class FakeAi:
    def __init__(self, answer: str = "Tomorrow.") -> None:
        self.answer = answer
        self.sent: dict[str, str] = {}

    async def stream(
        self, *, purpose: str, instructions: str, content: str, json_schema: dict | None = None
    ) -> AsyncGenerator[str]:
        self.sent = {"purpose": purpose, "instructions": instructions, "content": content}
        yield self.answer


async def test_sends_the_note_and_the_question_apart_from_the_instructions() -> None:
    ai = FakeAi()

    assert [piece async for piece in stream_answer(ai, NOTE, "When is the bank?")] == ["Tomorrow."]

    assert ai.sent["purpose"] == "ask"
    assert ai.sent["content"] == (
        f"<note>\n{NOTE}\n</note>\n\n<question>\nWhen is the bank?\n</question>"
    )
    assert "password" not in ai.sent["instructions"]


@pytest.mark.parametrize(
    ("question", "line"),
    [
        ("When is the bank?", "- Write in English."),
        ("Bank kab jana hai?", "- Write in Roman Urdu"),
        ("Bank?", "- Write in the language and script of the question."),
    ],
)
async def test_the_question_decides_the_language(question: str, line: str) -> None:
    ai = FakeAi()

    [_ async for _ in stream_answer(ai, NOTE, question)]

    assert line in ai.sent["instructions"]
    assert ('as "aap"' in ai.sent["instructions"]) == ("Roman Urdu" in line)
