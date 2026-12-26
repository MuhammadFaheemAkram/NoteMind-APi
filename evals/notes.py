"""Reads the test notes from notes.md."""

import re
from dataclasses import dataclass
from pathlib import Path

NOTES = Path(__file__).parent / "notes.md"
NEW_NOTES = Path(__file__).parent / "new_notes.md"  # to check a prompt that was written for NOTES
MESSY_NOTES = Path(__file__).parent / "messy.md"  # with typos, for improve writing
PATTERN = re.compile(
    r"^## (?P<id>[\w-]+): (?P<title>.+?)\n\n"
    r"(?P<text>.+?)\n\n"
    r"\*\*Question:\*\* (?P<question>.+?)\n"
    r"\*\*Answer:\*\* (?P<answer>.+?)$",
    re.MULTILINE | re.DOTALL,
)


@dataclass(frozen=True)
class EvalNote:
    id: str
    title: str
    text: str
    question: str
    answer: str

    @property
    def group(self) -> str:
        """en, ru, mix or trick."""
        return self.id.split("-")[0]


def load_notes(file: Path = NOTES) -> list[EvalNote]:
    text = file.read_text(encoding="utf-8")
    notes = [EvalNote(**match.groupdict()) for match in PATTERN.finditer(text)]
    if len(notes) != text.count("\n## "):
        raise ValueError(f"Read {len(notes)} notes, but {file.name} has {text.count('\n## ')}")
    return notes
