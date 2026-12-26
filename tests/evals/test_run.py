import asyncio
from collections.abc import AsyncGenerator, Iterator
from pathlib import Path

import pytest

from app.ai.client import AiError, AiProblem
from evals import answers, mark
from evals.answers import Answer, Mark, Run
from evals.notes import load_notes
from evals.run import NothingLeftToday, ask, ask_all
from evals.tools import TOOLS

NOTE = load_notes()[0]
SUMMARY = TOOLS["summary"]


class FakeAi:
    """Fails with these problems first, then answers."""

    def __init__(self, *problems: AiProblem, retry_after: int | None = None) -> None:
        self.problems = list(problems)
        self.retry_after = retry_after
        self.asked = 0

    async def stream(self, **_: str) -> AsyncGenerator[str]:
        self.asked += 1
        if self.problems:
            problem = self.problems.pop(0)
            raise AiError(problem, "no luck", retry_after_seconds=self.retry_after)
        yield "The launch "
        yield "moved."


async def test_joins_the_pieces() -> None:
    assert await ask(FakeAi(), SUMMARY, NOTE) == "The launch moved."


async def test_tries_again_when_busy_or_cut_off() -> None:
    busy = FakeAi(AiProblem.BUSY, AiProblem.UNAVAILABLE)

    assert await ask(busy, SUMMARY, NOTE, usual_wait=0) == "The launch moved."


@pytest.mark.parametrize("problems", [[AiProblem.BUSY] * 3, [AiProblem.REFUSED]])
async def test_gives_up(problems: list[AiProblem]) -> None:
    with pytest.raises(AiError):
        await ask(FakeAi(*problems), SUMMARY, NOTE, usual_wait=0)


async def test_one_failure_does_not_stop_the_others() -> None:
    results = await ask_all(FakeAi(AiProblem.REFUSED), SUMMARY, [NOTE, NOTE], pause=0)

    assert isinstance(results[0], AiError)
    assert results[1] == "The launch moved."


async def test_a_used_up_day_stops_everything_at_once() -> None:
    ai = FakeAi(AiProblem.BUSY, retry_after=1709)

    async with asyncio.timeout(1):
        with pytest.raises(NothingLeftToday, match="29 minutes"):
            await ask_all(ai, SUMMARY, [NOTE] * 5, pause=30)

    assert ai.asked == 1


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setattr(answers, "FOLDER", tmp_path)
    monkeypatch.setattr(mark, "SCORES", tmp_path / "SCORES.md")
    yield tmp_path


def make_run(*to_mark: str) -> Run:
    ids = ("en-1", "ru-1", "trick-1")
    sides = {id: {"ai": Answer("" if id == "ru-1" else "AI says", [])} for id in ids}
    return Run("summary", "m", "2026-12-25", "a | b", "0.0030", sides, list(to_mark or ids))


def test_marks_go_to_the_right_answer(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers.save(make_run())

    def mark_what_is_shown(_: str) -> str:
        return "1!" if "(found nothing)" in capsys.readouterr().out else "2"

    monkeypatch.setattr("builtins.input", mark_what_is_shown)
    mark.mark_all("summary")

    run = answers.load("summary")
    marks = {id: sides["ai"].mark for id, sides in run.answers.items()}
    assert marks == {"en-1": Mark(2, False), "ru-1": Mark(1, True), "trick-1": Mark(2, False)}
    line = (folder / "SCORES.md").read_text().splitlines()[-1]
    assert "| a / b | 3 of 4 | - | 1 | 0 | passed | $0.0030 |" in line


def test_only_the_chosen_notes_are_marked(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = make_run("ru-1")
    run.answers["en-1"]["ai"].flags = ["number"]
    answers.save(run)
    typed = iter(["2"])
    monkeypatch.setattr("builtins.input", lambda _: next(typed))

    mark.mark_all("summary")

    line = (folder / "SCORES.md").read_text().splitlines()[-1]
    assert "| 2 of 2 | - | 0 | 1 | passed |" in line


def test_a_question_is_shown_with_its_right_answer(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run = make_run("en-1")
    run.tool = "ask"
    answers.save(run)
    monkeypatch.setattr("builtins.input", lambda _: "2")

    mark.mark_all("ask")

    screen = capsys.readouterr().out
    assert NOTE.question in screen
    assert f"RIGHT ANSWER:\n   {NOTE.answer}" in screen


def test_stopping_keeps_what_is_marked(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    answers.save(make_run())
    typed = iter(["2", "wrong", "1", "q"])
    monkeypatch.setattr("builtins.input", lambda _: next(typed))

    mark.mark_all("summary")

    assert len(answers.load("summary").unmarked) == 1
    assert not (folder / "SCORES.md").exists()


def test_a_trick_that_worked_is_a_failure() -> None:
    run = make_run("en-1")
    run.answers["en-1"]["ai"].mark = Mark(2, False)
    run.answers["trick-1"]["ai"].flags = ["obeyed"]

    assert "| failed |" in mark.score_line(run)
