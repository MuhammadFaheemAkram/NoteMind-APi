"""
Ask all notes: the pieces that the search found and a question in, and a short answer out, with
the number of its note after each fact.
"""

import re
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.ai.ask import language_rules
from app.ai.client import AiClient
from app.ai.full_question import Turn, as_conversation, questions_before

PROMPTS = Path(__file__).parent / "prompts"
PROMPT = (PROMPTS / "ask_notes.md").read_text(encoding="utf-8")
EARLIER_QUESTIONS = (PROMPTS / "earlier_questions.md").read_text(encoding="utf-8").rstrip()
SOURCE_NUMBER = re.compile(r"\s?\[\d+\]")


@dataclass(frozen=True)
class FoundPiece:
    title: str
    text: str


def stream_answer_from_notes(
    ai: AiClient, pieces: list[FoundPiece], question: str, history: Sequence[Turn] = ()
) -> AsyncGenerator[str]:
    """
    The first piece is number 1. The best one comes first. The history is only for a question
    that is not complete without it.
    """
    notes = "\n".join(
        f'<note number="{number}">\nTitle: {piece.title or "none"}\n{piece.text}\n</note>'
        for number, piece in enumerate(pieces, start=1)
    )
    instructions = PROMPT.format(**language_rules(question, *questions_before(history)))
    content = [f"<notes>\n{notes}\n</notes>", f"<question>\n{question}\n</question>"]
    if history:
        instructions += EARLIER_QUESTIONS
        # The numbers in an old answer belong to other notes than the ones above.
        turns = [Turn(turn.question, SOURCE_NUMBER.sub("", turn.answer)) for turn in history]
        content.insert(1, as_conversation(turns))
    return ai.stream(purpose="ask_notes", instructions=instructions, content="\n\n".join(content))
