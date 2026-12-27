"""
Ask all notes: the pieces that the search found and a question in, and a short answer out, with
the number of its note after each fact.
"""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path

from app.ai.ask import language_rules
from app.ai.client import AiClient

PROMPT = (Path(__file__).parent / "prompts" / "ask_notes.md").read_text(encoding="utf-8")


@dataclass(frozen=True)
class FoundPiece:
    title: str
    text: str


def stream_answer_from_notes(
    ai: AiClient, pieces: list[FoundPiece], question: str
) -> AsyncGenerator[str]:
    """The first piece is number 1. The best one comes first."""
    notes = "\n".join(
        f'<note number="{number}">\nTitle: {piece.title or "none"}\n{piece.text}\n</note>'
        for number, piece in enumerate(pieces, start=1)
    )
    return ai.stream(
        purpose="ask_notes",
        instructions=PROMPT.format(**language_rules(question)),
        content=f"<notes>\n{notes}\n</notes>\n\n<question>\n{question}\n</question>",
    )
