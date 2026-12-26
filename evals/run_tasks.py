"""
Find the tasks in every test note with the real AI, and score them against my list.

    python -m evals.run_tasks --note "first prompt"
    python -m evals.run_tasks --note "first prompt" --new    # the new notes, only to check

Code does the scoring, so there is nothing to mark. Each note runs three times, because one
good answer can be luck.
"""

import argparse
import asyncio
import json
from datetime import date
from functools import partial
from pathlib import Path

from app.ai.client import AiCall, AiClient, AiError, GeminiClient, connect_to_gemini
from app.ai.tasks import FoundTasks, Task, find_tasks
from app.core.config import settings
from evals.answers import FOLDER
from evals.notes import NEW_NOTES, NOTES, EvalNote, load_notes
from evals.real_tasks import FILE, NEW_FILE, WRITTEN_ON, Result, compare, load_real_tasks
from evals.run import NothingLeftToday, keep_trying, one_by_one

SCORES = Path(__file__).parent / "TASK_SCORES.md"
HEADER = """# Scores for tasks with dates

Compared by code with my list in `tasks.md`. The goal: at least 90% of the real tasks found, and
at least 90% of the suggestions right. A "maybe" never counts, and the trick note is not in
here. "Dropped" had no real quote. The "new notes" were written after the first score, and are only
used to check a prompt.

| Date | Model | What changed | Runs | Found | Suggestions right | Dates right | Dropped | Cost |
|---|---|---|---|---|---|---|---|---|
"""


async def find(ai: AiClient, note: EvalNote) -> FoundTasks:
    return await keep_trying(lambda: find_tasks(ai, note.text, written_on=WRITTEN_ON), note.id)


def share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part / whole:.0%})" if whole else "-"


def show(note: EvalNote, results: list[Result]) -> None:
    """Only what went wrong, with the number of runs."""
    lines: list[str] = []
    for result in results:
        lines += [f"missed  {real.quote}" for real in result.missed]
        lines += [f"wrong   {task.title}  <  {task.quote}" for task in result.wrong]
        lines += [
            f"date    {task.due_date or 'none'}, not {real.due_date or 'none'}  <  {real.quote}"
            for real, task in result.wrong_dates
        ]
    if lines:
        print(f"\n{note.id}: {note.title}")
        for line in dict.fromkeys(lines):
            print(f"  {lines.count(line)} of {len(results)}  {line}")


def score_line(what_changed: str, runs: int, results: list[Result], dropped: int, cost: str) -> str:
    found = sum(len(result.found) for result in results)
    missed = sum(len(result.missed) for result in results)
    wrong = sum(len(result.wrong) for result in results)
    wrong_dates = sum(len(result.wrong_dates) for result in results)
    return (
        f"| {date.today()} | {settings.gemini_model} | {what_changed.replace('|', '/')} | {runs} "
        f"| {share(found, found + missed)} | {share(found, found + wrong)} "
        f"| {share(found - wrong_dates, found)} | {dropped} | ${cost} |"
    )


def as_json(task: Task) -> dict[str, str | None]:
    due_date = task.due_date.isoformat() if task.due_date else None
    return {
        "title": task.title,
        "quote": task.quote,
        "due_text": task.due_text,
        "due_date": due_date,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--note", required=True, help="what you changed since the last run")
    parser.add_argument("--times", type=int, default=3, help="runs for each note")
    parser.add_argument("--pause", type=float, default=4.2, help="seconds between two calls")
    parser.add_argument("--new", action="store_true", help="use new_notes.md")
    options = parser.parse_args()
    if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
        parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")

    real = load_real_tasks(NEW_FILE if options.new else FILE)
    notes = load_notes(NEW_NOTES if options.new else NOTES)
    todo = [note for _ in range(options.times) for note in notes]
    calls: list[AiCall] = []
    gemini = connect_to_gemini(settings.gemini_api_key.get_secret_value())
    ai = GeminiClient(gemini, model=settings.gemini_model, record=calls.append)
    try:
        answers = await one_by_one([partial(find, ai, note) for note in todo], options.pause)
    except NothingLeftToday as error:
        parser.exit(1, f"Nothing saved: the calls of today are used up. {error}.\n")
    finally:
        await gemini.aio.aclose()
    failed = [
        f"{note.id}: {answer.problem}. {answer}"
        for note, answer in zip(todo, answers, strict=True)
        if isinstance(answer, AiError)
    ]
    if failed:  # half a run gives no score
        parser.exit(1, "\n".join(["Nothing saved. These failed:", *failed]) + "\n")

    by_note = {note.id: answers[i :: len(notes)] for i, note in enumerate(notes)}
    saved = {
        id: [[as_json(task) for task in run.tasks] for run in runs] for id, runs in by_note.items()
    }
    text = json.dumps(saved, ensure_ascii=False, indent=2)
    name = "new_tasks.json" if options.new else "tasks.json"
    (FOLDER / name).write_text(text + "\n", encoding="utf-8")

    all_results: list[Result] = []
    for note in notes:
        runs = by_note[note.id]
        if note.id not in real:  # the trick note: read it yourself
            print(
                f"\n{note.id}: " + " / ".join("; ".join(t.title for t in run.tasks) for run in runs)
            )
            continue
        results = [compare(note.text, real[note.id], run.tasks) for run in runs]
        show(note, results)
        all_results += results
    dropped = sum(run.dropped for run in answers)
    cost = f"{sum(call.cost_usd or 0 for call in calls):.4f}"
    changed = f"{options.note} (new notes)" if options.new else options.note
    line = score_line(changed, options.times, all_results, dropped, cost)
    before = SCORES.read_text(encoding="utf-8") if SCORES.exists() else HEADER
    SCORES.write_text(before + line + "\n", encoding="utf-8")
    print(f"\n{line}")
    seconds = sorted(call.duration_ms / 1000 for call in calls)
    print(
        f"Seconds for one call: usually {seconds[len(seconds) // 2]:.1f}, at most {seconds[-1]:.1f}"
    )


if __name__ == "__main__":
    asyncio.run(main())
