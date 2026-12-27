"""Reads search_questions.md, and scores a search against it. Plain functions, no AI."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

FILE = Path(__file__).parent / "search_questions.md"
TOP = 5
QUESTION = re.compile(r"(?P<number>\d+)\. (?P<text>.+)")
RIGHT_NOTE = re.compile(r"- (?:note|also): (?P<name>.+ > .+)")


@dataclass(frozen=True)
class SearchQuestion:
    number: int
    text: str
    group: str  # the heading above it
    right: tuple[str, ...]  # "project > heading". Finding one of them is enough


def load_questions(file: Path = FILE) -> list[SearchQuestion]:
    """Every line under a heading has to be readable."""
    questions: list[SearchQuestion] = []
    group = ""
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("## "):
            group = line.removeprefix("## ")
        elif group and line:
            if match := QUESTION.fullmatch(line):
                questions.append(SearchQuestion(int(match["number"]), match["text"], group, ()))
            elif questions and (match := RIGHT_NOTE.fullmatch(line)):
                last = questions[-1]
                right = (*last.right, match["name"])
                questions[-1] = SearchQuestion(last.number, last.text, last.group, right)
            else:
                raise ValueError(f"Can't read this line in {file.name}: {line}")
    without = [question.number for question in questions if not question.right]
    if without:
        raise ValueError(f"No note for question {without}")
    return questions


def place_of(right: Iterable[str], found: list[str]) -> int | None:
    """The place of the first right note, from 1. None when none of them was found."""
    right = set(right)
    return next((place for place, name in enumerate(found, start=1) if name in right), None)


def in_top(places: Iterable[int | None], top: int = TOP) -> int:
    return sum(place is not None and place <= top for place in places)
