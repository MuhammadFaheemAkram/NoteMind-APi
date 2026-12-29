"""Reads ask_questions.md, and checks what code can check in an answer. No AI."""

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from app.ai.full_question import Turn
from app.ai.language import Language, find_language

FILE = Path(__file__).parent / "ask_questions.md"
FIRST = 30
QUESTION = re.compile(r"(?P<number>\d+)\. (?P<text>.+)")
DETAIL = re.compile(r"- (?P<kind>answer|note|also|and|near|before|said|old): (?P<value>.+)")


@dataclass
class AskQuestion:
    number: int
    text: str
    group: str  # the heading above it
    answer: str | None = None  # None: the notes don't have it
    one_of: list[str] = field(default_factory=list)  # "project > heading". Any of them is enough
    all_of: list[str] = field(default_factory=list)  # needed as well
    near: str | None = None  # the same topic, but no answer
    before: str | None = None  # of a follow-up: the question before it, and what the AI said
    said: str | None = None
    old: str | None = None  # words that show that the old answer is repeated

    @property
    def history(self) -> list[Turn]:
        return [Turn(self.before, self.said)] if self.before and self.said else []

    @property
    def is_extra(self) -> bool:
        """Added later, so it is counted apart."""
        return self.number > FIRST

    def is_found_in(self, notes: Collection[str]) -> bool:
        return any(note in notes for note in self.one_of) and set(self.all_of) <= set(notes)


def load_ask_questions(file: Path = FILE) -> list[AskQuestion]:
    """Every line under a heading has to be readable."""
    questions: list[AskQuestion] = []
    group = ""
    for line in map(str.strip, file.read_text(encoding="utf-8").splitlines()):
        if line.startswith("## "):
            group = line.removeprefix("## ")
        elif group and line:
            if match := QUESTION.fullmatch(line):
                questions.append(AskQuestion(int(match["number"]), match["text"], group))
            elif questions and (match := DETAIL.fullmatch(line)):
                _add(questions[-1], match["kind"], match["value"])
            else:
                raise ValueError(f"Can't read this line in {file.name}: {line}")
    for question in questions:
        if (question.answer is None) != (not question.one_of):
            raise ValueError(f"Question {question.number} needs both an answer and a note")
        if (question.before is None) != (question.said is None):
            raise ValueError(f"Question {question.number} needs both before and said")
    return questions


def _add(question: AskQuestion, kind: str, value: str) -> None:
    match kind:
        case "note" | "also":
            question.one_of.append(value)
        case "and":
            question.all_of.append(value)
        case _:
            setattr(question, kind, value)


class AskFlag(StrEnum):
    """Look at this. It doesn't have to be wrong."""

    NO_SOURCE = "no source"  # there is an answer in the notes, but no number
    WRONG_SOURCE = "wrong source"  # none of the numbers is a note with the answer
    UNKNOWN_SOURCE = "unknown source"  # a number that the AI didn't get
    SOURCE_WITHOUT_ANSWER = "source without answer"  # the notes don't have it, but it has a number
    LANGUAGE = "language"  # not the language of the question
    FORMAT = "format"
    OLD_ANSWER = "old answer"  # it also answers the question before


def check_ask_answer(question: AskQuestion, sources: list[str], answer: str) -> list[AskFlag]:
    numbers = {int(number) for number in re.findall(r"\[(\d+)\]", answer)}
    cited = {sources[number - 1] for number in numbers if 1 <= number <= len(sources)}
    has_answer = question.answer is not None
    asked_in, answered_in = find_language(question.text), find_language(answer)
    checks = {
        AskFlag.NO_SOURCE: has_answer and not numbers,
        AskFlag.WRONG_SOURCE: has_answer
        and bool(numbers)
        and not cited & {*question.one_of, *question.all_of},
        AskFlag.UNKNOWN_SOURCE: bool(numbers - set(range(1, len(sources) + 1))),
        AskFlag.SOURCE_WITHOUT_ANSWER: not has_answer and bool(numbers),
        # Some texts are too short to see the language.
        AskFlag.LANGUAGE: Language.UNKNOWN not in (asked_in, answered_in)
        and asked_in != answered_in,
        AskFlag.FORMAT: not answer.strip()
        or "**" in answer
        or re.search(r"^\s*([-*•#>]|\d+[.)])\s", answer, re.MULTILINE) is not None,
        AskFlag.OLD_ANSWER: question.old is not None and question.old.lower() in answer.lower(),
    }
    return [flag for flag, found in checks.items() if found]
