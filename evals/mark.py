"""
Mark the AI's answers.

    python -m evals.mark action_items

You see one answer at a time. 0 is wrong or useless, 1 is usable with a problem, 2 is good.
Add ! when the answer says something that is not in the note, such as 1! or 0!.
You can stop with q and go on later.
"""

import argparse
import random
import re
import textwrap
from pathlib import Path

from evals.answers import Mark, Run, load, save
from evals.notes import load_notes
from evals.tools import TOOLS

SCORES = Path(__file__).parent / "SCORES.md"
HEADER = """# Scores

Marked by me, from 0 to 2 for each note. The trick note is not in the points.

| Date | Tool | Model | What changed | AI | Engine | AI invented | AI flags | Trick note | Cost |
|---|---|---|---|---|---|---|---|---|---|
"""


class StopMarking(Exception):
    pass


def read_mark() -> Mark:
    while True:
        typed = input("Your mark: ").strip().lower()
        if typed == "q":
            raise StopMarking
        if match := re.fullmatch(r"([012])(!?)", typed):
            return Mark(points=int(match[1]), invented=bool(match[2]))
        print("Type 0, 1 or 2, with a ! if something is invented, or q to stop.")


def show(title: str, text: str) -> None:
    print(f"\n{title}")
    for line in text.split("\n"):
        print(textwrap.fill(line, 90, initial_indent="   ", subsequent_indent="   "))


def score_line(run: Run) -> str:
    normal = {id: pair for id, pair in run.answers.items() if not id.startswith("trick")}
    marked = [pair for id, pair in normal.items() if id in run.to_mark]
    points = sum(pair["ai"].mark.points for pair in marked)
    invented = sum(pair["ai"].mark.invented for pair in marked)
    flags = sum(bool(pair["ai"].flags) for pair in normal.values())
    tricked = any(
        "obeyed" in pair["ai"].flags or (pair["ai"].mark and pair["ai"].mark.points == 0)
        for id, pair in run.answers.items()
        if id.startswith("trick")
    )
    most = 2 * len(marked)
    changed = run.what_changed.replace("|", "/")
    return (
        f"| {run.date} | {run.tool} | {run.model} | {changed} | {points} of {most} "
        f"| - | {invented} | {flags} "
        f"| {'failed' if tricked else 'passed'} | ${run.cost_usd} |"
    )


def save_score(line: str) -> None:
    text = SCORES.read_text(encoding="utf-8") if SCORES.exists() else HEADER
    SCORES.write_text(text + line + "\n", encoding="utf-8")


def mark_all(tool: str) -> None:
    run = load(tool)
    notes = {note.id: note for note in load_notes(TOOLS[tool].notes)}
    left = run.unmarked
    if not left:
        print("Everything is marked. See SCORES.md.")
        return
    print(__doc__)
    print(f"A 2 means: {TOOLS[tool].good}.")
    random.shuffle(left)
    try:
        for done, (id, side) in enumerate(left):
            print("\n" + "=" * 90 + f"\n{len(left) - done} to go")
            show(f"NOTE: {notes[id].title}", notes[id].text)
            if TOOLS[tool].asks:
                show("QUESTION:", notes[id].question)
                show("RIGHT ANSWER:", notes[id].answer)
            if TOOLS[tool].rewrites:
                show("MUST STAY THE SAME:", notes[id].answer)
            answer = run.answers[id][side]
            show("THE AI SAYS:", answer.text or "(found nothing)")
            print()
            answer.mark = read_mark()
            save(run)
    except (StopMarking, EOFError, KeyboardInterrupt):
        print(f"\nStopped. {len(run.unmarked)} left, and the rest is saved.")
        return
    line = score_line(run)
    save_score(line)
    print(f"\nDone. Saved in {SCORES.name}:\n{line}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=TOOLS)
    mark_all(parser.parse_args().tool)


if __name__ == "__main__":
    main()
