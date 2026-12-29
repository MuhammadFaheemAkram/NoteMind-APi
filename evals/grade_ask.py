"""
Let the grader mark the answers of the last run, and save the score.

    python -m evals.grade_ask
    python -m evals.grade_ask --slow     # the run with --slow
    python -m evals.grade_ask --check    # does it still agree with my own marks?

Every grade is saved at once, so when something fails, run it again and it goes on.

Use --check after every change of grader.md. It marks the first run again, where I marked 13.
"""

import argparse
import asyncio
from collections import Counter
from functools import partial
from pathlib import Path

from sqlalchemy import select

from app.ai.client import AiError
from app.core.database import SessionLocal
from app.main import app, lifespan
from app.models import Note
from app.services.library import LIBRARY
from evals.ask_answers import FILE, MARKED_FILE, SLOW_FILE, AskAnswer, AskRun, load, save
from evals.ask_questions import FIRST, AskFlag, AskQuestion, load_ask_questions
from evals.grader import VERSION, grade
from evals.run import NothingLeftToday, keep_trying, one_by_one
from evals.run_search import MINE, name_of

MOST_CHARS = 3_000  # of one note
SCORES = Path(__file__).parent / "ASK_SCORES.md"
HEADER = """# Scores for Ask my notes

30 questions from `ask_questions.md`, marked by a second AI call (`grader.md`). The goal: 26 of 30
right, and at least 7 of the 8 that the notes can't answer. A wrong answer is the fault of the
search when the needed notes were not among the five, and otherwise of the writing. The four harder
follow-ups are not in the 30. Since 30 December they are seven, three of them about a new topic.

| Date | Model | What changed | Right | Not in the notes | Search failed | Writing failed | Harder follow-ups | Cost |
|---|---|---|---|---|---|---|---|---|
"""  # noqa: E501
SLOW_SCORES = SCORES.with_name("ASK_SLOW_SCORES.md")
SLOW_HEADER = """# Scores for follow-ups when the first call is too slow

The first call makes a follow-up complete. After 5 seconds the server goes on without it, and this
is how good the answers are then. The follow-ups of `ask_questions.md`, three times each. The
number behind a wrong question says how often it was wrong. An answer can be right and still repeat
the old one first: the grader doesn't mind that, so code counts it for the 9 questions with `old`.

| Date | Model | What changed | Right | Repeats the old answer | Search failed | Writing failed | Cost |
|---|---|---|---|---|---|---|---|
"""  # noqa: E501


async def read_notes() -> dict[str, str]:
    async with SessionLocal() as db:
        notes = await db.scalars(select(Note).where(Note.device_id.in_([LIBRARY, MINE])))
        return {name_of(note): f"{note.title}\n{note.content[:MOST_CHARS]}" for note in notes}


def score_line(run: AskRun) -> str:
    wrong = [one for one in run.answers if not one.grade]
    first = [one for one in run.answers if one.number <= FIRST]
    extra = [one for one in run.answers if one.number > FIRST]
    no_answer = [one for one in run.answers if one.found is None]
    search = [str(one.number) for one in wrong if one.found is False]
    writing = [str(one.number) for one in wrong if one.found is not False]
    return (
        f"| {run.date} | {run.model} | {run.what_changed.replace('|', '/')} "
        f"| {sum(bool(one.grade) for one in first)} of {len(first)} "
        f"| {sum(bool(one.grade) for one in no_answer)} of {len(no_answer)} "
        f"| {', '.join(search) or '-'} | {', '.join(writing) or '-'} "
        f"| {f'{sum(bool(one.grade) for one in extra)} of {len(extra)}' if extra else '-'} "
        f"| ${run.cost_usd} |"
    )


def slow_score_line(run: AskRun) -> str:
    def count(answers: list[AskAnswer]) -> str:
        times = Counter(one.number for one in answers)
        return ", ".join(f"{number} ({n}x)" for number, n in sorted(times.items())) or "-"

    wrong = [one for one in run.answers if not one.grade]
    old = sum(AskFlag.OLD_ANSWER in one.flags for one in run.answers)
    return (
        f"| {run.date} | {run.model} | {run.what_changed.replace('|', '/')} "
        f"| {len(run.answers) - len(wrong)} of {len(run.answers)} | {old} "
        f"| {count([one for one in wrong if one.found is False])} "
        f"| {count([one for one in wrong if one.found is not False])} | ${run.cost_usd} |"
    )


def show_wrong(questions: dict[int, AskQuestion], answers: list[AskAnswer]) -> None:
    for one in answers:
        if not one.grade:
            print(f"\n{one.number}. {questions[one.number].text}")
            print(f"   The AI: {one.text}\n   Wrong:  {one.reason}")


def show_agreement(questions: dict[int, AskQuestion], marked: list[AskAnswer]) -> None:
    different = [one for one in marked if one.grade != one.right]
    print(f"\nThe grader agrees with my marks on {len(marked) - len(different)} of {len(marked)}.")
    for one in different:
        print(f"\n{one.number}. {questions[one.number].text}\n   The AI: {one.text}")
        print(f"   I said {'right' if one.right else 'wrong'}. The grader: {one.reason}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="only compare with my own marks")
    parser.add_argument("--slow", action="store_true", help="grade the run with --slow")
    parser.add_argument("--pause", type=float, default=4.2, help="seconds between two calls")
    options = parser.parse_args()
    file = MARKED_FILE if options.check else SLOW_FILE if options.slow else FILE
    run = load(file)
    if run.graded_by != VERSION:
        run.graded_by = VERSION
        for one in run.answers:
            one.grade = one.reason = None
    needed = run.marked if options.check else run.answers
    todo = [one for one in needed if one.grade is None]
    questions = {question.number: question for question in load_ask_questions()}

    async with lifespan(app):
        if app.state.ai is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        texts = await read_notes()

        async def grade_one(one: AskAnswer) -> None:
            notes = [texts[name] for name in one.sources]
            call = partial(grade, app.state.ai, questions[one.number], notes, one.text)
            result = await keep_trying(call, f"question {one.number}")
            one.grade, one.reason = result.right, result.reason
            save(run, file)

        try:
            results = await one_by_one([partial(grade_one, one) for one in todo], options.pause)
        except NothingLeftToday as error:
            left = sum(one.grade is None for one in todo)
            parser.exit(1, f"The calls of today are used up, {left} are left. {error}.\n")
    failed = [str(result) for result in results if isinstance(result, AiError)]
    if failed:
        parser.exit(1, "\n".join(["Run it again. These failed:", *failed]) + "\n")

    if run.marked:
        show_agreement(questions, run.marked)
    if options.check:
        return
    show_wrong(questions, run.answers)
    line = slow_score_line(run) if options.slow else score_line(run)
    if not todo:
        print(f"\nNothing new to grade. The score was:\n{line}")
        return
    scores, header = (SLOW_SCORES, SLOW_HEADER) if options.slow else (SCORES, HEADER)
    before = scores.read_text(encoding="utf-8") if scores.exists() else header
    scores.write_text(f"{before}{line}\n", encoding="utf-8")
    print(f"\n{line}")


if __name__ == "__main__":
    asyncio.run(main())
