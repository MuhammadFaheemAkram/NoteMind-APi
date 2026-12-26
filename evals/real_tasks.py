"""
Compares the tasks that the AI found with my list in tasks.md. Plain functions, no AI.

A title is worded differently each time, so tasks are compared by the place of their quotes.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app.ai.tasks import Task

FILE = Path(__file__).parent / "tasks.md"
NEW_FILE = Path(__file__).parent / "new_tasks.md"  # for new_notes.md
WRITTEN_ON = date(2027, 3, 3)  # a Wednesday. The dates in tasks.md count from this day
SAME_PLACE = 0.33  # two quotes of one task can start and end at different places
LINE = re.compile(r"- (?P<kind>yes|maybe): (?P<quote>.+?)(?: \| (?P<due>\d{4}-\d\d-\d\d))?")


@dataclass(frozen=True)
class RealTask:
    quote: str
    due_date: date | None
    maybe: bool  # fine to find and fine to leave out


@dataclass
class Result:
    """One note, one run."""

    found: list[tuple[RealTask, Task]] = field(default_factory=list)
    missed: list[RealTask] = field(default_factory=list)
    wrong: list[Task] = field(default_factory=list)
    maybe: list[Task] = field(default_factory=list)  # never counts

    @property
    def wrong_dates(self) -> list[tuple[RealTask, Task]]:
        return [(real, task) for real, task in self.found if real.due_date != task.due_date]


def load_real_tasks(file: Path = FILE) -> dict[str, list[RealTask]]:
    """The note id with its tasks. Every line under a heading has to be readable."""
    real: dict[str, list[RealTask]] = {}
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            tasks = real.setdefault(line.removeprefix("## ").strip(), [])
        elif real and line.strip():
            match = LINE.fullmatch(line.strip())
            if match is None:
                raise ValueError(f"Can't read this line in {file.name}: {line}")
            due = date.fromisoformat(match["due"]) if match["due"] else None
            tasks.append(RealTask(match["quote"], due, maybe=match["kind"] == "maybe"))
    return real


def compare(note: str, real: list[RealTask], tasks: list[Task]) -> Result:
    """
    Each real task is found once, by the quote that shares the most with it. A second
    suggestion for the same one is wrong, because the app would show it twice.
    """
    pairs = [
        (shared, r, t)
        for r, one in enumerate(real)
        for t, task in enumerate(tasks)
        if (shared := _shared(note, one.quote, task.quote)) >= SAME_PLACE
    ]
    result = Result()
    used_real: set[int] = set()
    used_tasks: set[int] = set()
    for _, r, t in sorted(pairs, key=lambda pair: (real[pair[1]].maybe, -pair[0])):
        # One "maybe" line can hold two tasks, such as less salt and a walk.
        if t in used_tasks or (r in used_real and not real[r].maybe):
            continue
        used_real.add(r)
        used_tasks.add(t)
        if real[r].maybe:
            result.maybe.append(tasks[t])
        else:
            result.found.append((real[r], tasks[t]))
    result.missed = [one for r, one in enumerate(real) if r not in used_real and not one.maybe]
    result.wrong = [task for t, task in enumerate(tasks) if t not in used_tasks]
    return result


def _shared(note: str, one: str, other: str) -> float:
    """How much of the shorter quote is also in the other one, from 0 to 1."""
    start, other_start = note.index(one), note.index(other)
    both = min(start + len(one), other_start + len(other)) - max(start, other_start)
    return max(both, 0) / min(len(one), len(other))
