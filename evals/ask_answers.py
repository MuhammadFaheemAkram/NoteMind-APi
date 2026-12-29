"""The answers to all questions, with my marks and the grades, saved as JSON next to this."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

FILE = Path(__file__).parent / "answers" / "ask_notes.json"
SLOW_FILE = FILE.with_name("ask_slow.json")  # python -m evals.run_ask --slow
MARKED_FILE = FILE.with_name("ask_notes_marked.json")  # the first run, to check the grader

# Chosen before the first run: some from each group, and mostly those where an AI can go wrong.
TO_MARK = (3, 4, 5, 6, 8, 10, 13, 14, 17, 18, 20, 22, 24, 27, 28)


@dataclass
class AskAnswer:
    number: int
    text: str
    sources: list[str]  # the notes that the AI got, as in ask_questions.md
    found: bool | None  # the notes with the answer were among them. None: there is no such note
    flags: list[str]
    searched: list[str] = field(default_factory=list)  # the question, also in other words
    right: bool | None = None  # my mark
    skipped: bool = False  # I know too little about the topic to mark it
    grade: bool | None = None  # what the grader says
    reason: str | None = None


@dataclass
class AskRun:
    model: str
    date: str
    what_changed: str
    cost_usd: str
    answers: list[AskAnswer] = field(default_factory=list)
    graded_by: str = ""  # the model and the prompt. Other grades than these don't count

    @property
    def unmarked(self) -> list[AskAnswer]:
        return [
            one
            for one in self.answers
            if one.number in TO_MARK and one.right is None and not one.skipped
        ]

    @property
    def marked(self) -> list[AskAnswer]:
        return [one for one in self.answers if one.right is not None]


def save(run: AskRun, file: Path = FILE) -> None:
    text = json.dumps(asdict(run), ensure_ascii=False, indent=2)
    file.write_text(text + "\n", encoding="utf-8")


def load(file: Path = FILE) -> AskRun:
    data = json.loads(file.read_text(encoding="utf-8"))
    return AskRun(**{**data, "answers": [AskAnswer(**answer) for answer in data["answers"]]})
