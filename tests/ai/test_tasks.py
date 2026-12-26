import json
from collections.abc import AsyncGenerator
from datetime import date
from typing import Any

import pytest

from app.ai.client import AiError, AiProblem
from app.ai.tasks import FoundTasks, Task, find_tasks, find_words, make_calendar

NOTE = "Friday tak API ready karni hai.\nBilal ko  design bhejna hai, {password}."
WRITTEN_ON = date(2027, 3, 3)


class FakeAi:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.sent: dict[str, Any] = {}

    async def stream(self, **sent: Any) -> AsyncGenerator[str]:  # noqa: ANN401
        self.sent = sent
        yield self.answer[:5]
        yield self.answer[5:]


def suggest(**changes: str | None) -> dict[str, str | None]:
    task = {
        "quote": "Friday tak API ready karni hai",
        "title": "API ready karni hai",
        "due_text": "Friday tak",
        "due_date": "2027-03-05",
    }
    return task | changes


async def find(*suggestions: dict[str, str | None]) -> FoundTasks:
    ai = FakeAi(json.dumps({"tasks": suggestions}))
    return await find_tasks(ai, NOTE, written_on=WRITTEN_ON)


async def test_gives_a_task_with_its_date_and_quote() -> None:
    assert await find(suggest()) == FoundTasks(
        [
            Task(
                title="API ready karni hai",
                quote="Friday tak API ready karni hai",
                due_text="Friday tak",
                due_date=date(2027, 3, 5),
            )
        ],
        dropped=0,
    )


async def test_drops_only_the_task_without_a_real_quote() -> None:
    found = await find(suggest(quote="Friday tak app ready karni hai"), suggest(title="Real"))

    assert [task.title for task in found.tasks] == ["Real"]
    assert found.dropped == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"due_text": None},
        {"due_text": "Monday tak"},
        {"due_date": None},
        {"due_date": "2027-02-30"},
        {"due_date": "Friday"},
    ],
    ids=["no words", "words not in the note", "no date", "impossible date", "not a date"],
)
async def test_a_date_without_proof_is_left_out_but_the_task_stays(
    changes: dict[str, str | None],
) -> None:
    [task] = (await find(suggest(**changes))).tasks

    assert task.due_date is None


async def test_nothing_to_do_is_an_empty_list() -> None:
    assert await find() == FoundTasks([], dropped=0)


async def test_the_wrong_shape_fails_without_the_words_of_the_note() -> None:
    with pytest.raises(AiError) as error:
        await find({"quote": "Friday tak API"})

    assert error.value.problem == AiProblem.BAD_ANSWER
    assert "Friday" not in str(error.value)
    assert error.value.__cause__ is None


async def test_sends_the_day_and_the_shape_and_keeps_the_note_out_of_the_instructions() -> None:
    ai = FakeAi('{"tasks": []}')

    await find_tasks(ai, NOTE, written_on=WRITTEN_ON)

    assert ai.sent["purpose"] == "tasks"
    assert ai.sent["content"] == f"<note>\n{NOTE}\n</note>"
    assert "written on Wednesday 2027-03-03" in ai.sent["instructions"]
    assert "\n2027-03-05: Friday, Jumma or Jummay\n" in ai.sent["instructions"]
    assert "Write in Roman Urdu" in ai.sent["instructions"]
    assert "password" not in ai.sent["instructions"]
    assert "tasks" in ai.sent["json_schema"]["properties"]


@pytest.mark.parametrize(
    ("words", "found"),
    [
        ("Bilal ko design bhejna hai", "Bilal ko  design bhejna hai"),
        ('"friday tak api ready karni hai."', "Friday tak API ready karni hai"),
        ("hai. Bilal ko", "hai.\nBilal ko"),
        ("API ready karna hai", None),
        ("riday tak", None),
        ("Friday tak API ready karni hai aur Bilal", None),
        (" . ", None),
        ("", None),
    ],
)
def test_finds_the_exact_words_in_the_note(words: str, found: str | None) -> None:
    assert find_words(words, NOTE) == found


def test_a_straight_apostrophe_finds_a_curly_one() -> None:
    assert find_words('Don\'t call the "boss" yet', "Don’t call the “boss” yet!") == (
        "Don’t call the “boss” yet"
    )


def test_the_calendar_goes_over_the_end_of_a_year() -> None:
    lines = make_calendar(date(2026, 12, 27)).split("\n")

    assert len(lines) == 14
    assert lines[0] == "2026-12-27: Sunday, Itwar, today, aaj"
    assert lines[1] == "2026-12-28: Monday, Peer, tomorrow, kal"
    assert lines[5] == "2027-01-01: Friday, Jumma or Jummay"
