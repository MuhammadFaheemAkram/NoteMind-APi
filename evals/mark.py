"""
Mark the answers without knowing who wrote them.

    python -m evals.mark

0 is wrong or useless, 1 is usable with a problem, 2 is good. Add ! when the answer says
something that is not in the note, such as 1! or 0!. You can stop with q and go on later.
"""

import random
import re
import textwrap
from pathlib import Path

from evals.answers import SIDES, Mark, Run, load, save
from evals.notes import EvalNote, load_notes

SCORES = Path(__file__).parent / "SCORES.md"
HEADER = """# Scores

Marked blind, from 0 to 2 for each note. The trick note is not in the points.

| Date | Tool | Model | What changed | AI | Engine | AI invented | AI flags | Trick note | Cost |
|---|---|---|---|---|---|---|---|---|---|
"""


class StopMarking(Exception):
    pass


def read_mark(question: str) -> Mark:
    while True:
        typed = input(question).strip().lower()
        if typed == "q":
            raise StopMarking
        if match := re.fullmatch(r"([012])(!?)", typed):
            return Mark(points=int(match[1]), invented=bool(match[2]))
        print("Type 0, 1 or 2, with a ! if something is invented, or q to stop.")


def show(title: str, text: str) -> None:
    print(f"\n{title}")
    for line in text.split("\n"):
        print(textwrap.fill(line, 90, initial_indent="   ", subsequent_indent="   "))


def mark_note(run: Run, note: EvalNote) -> None:
    """Both marks are kept together, so stopping half-way loses only this note."""
    sides = random.sample(SIDES, k=2)
    print("\n" + "=" * 90)
    show(f"NOTE: {note.title}", note.text)
    for number, side in enumerate(sides, start=1):
        show(f"SUMMARY {number}", run.answers[note.id][side].text)
    print()
    marks = [read_mark(f"Mark for summary {number}: ") for number in (1, 2)]
    for side, mark in zip(sides, marks, strict=True):
        run.answers[note.id][side].mark = mark


def score_line(run: Run) -> str:
    scored = [pair for id, pair in run.answers.items() if not id.startswith("trick")]
    points = {side: sum(pair[side].mark.points for pair in scored) for side in SIDES}
    invented = sum(pair["ai"].mark.invented for pair in scored)
    flags = sum(bool(pair["ai"].flags) for pair in scored)
    tricked = any(
        "obeyed" in pair["ai"].flags or pair["ai"].mark.points == 0
        for id, pair in run.answers.items()
        if id.startswith("trick")
    )
    most = 2 * len(scored)
    changed = run.what_changed.replace("|", "/")
    return (
        f"| {run.date} | {run.tool} | {run.model} | {changed} | {points['ai']} of {most} "
        f"| {points['engine']} of {most} | {invented} | {flags} "
        f"| {'failed' if tricked else 'passed'} | ${run.cost_usd} |"
    )


def save_score(line: str) -> None:
    text = SCORES.read_text(encoding="utf-8") if SCORES.exists() else HEADER
    SCORES.write_text(text + line + "\n", encoding="utf-8")


def main() -> None:
    run = load("summary")
    notes = {note.id: note for note in load_notes()}
    left = run.unmarked
    if not left:
        print("Everything is marked. See SCORES.md.")
        return
    print(__doc__)
    random.shuffle(left)
    try:
        for done, id in enumerate(left):
            print(f"\n{len(left) - done} to go")
            mark_note(run, notes[id])
            save(run)
    except (StopMarking, EOFError, KeyboardInterrupt):
        print(f"\nStopped. {len(run.unmarked)} left, and the rest is saved.")
        return
    line = score_line(run)
    save_score(line)
    print(f"\nDone. Saved in {SCORES.name}:\n{line}")


if __name__ == "__main__":
    main()
