"""The action items tool: one note in, one task on each line out."""

from collections.abc import AsyncGenerator
from contextlib import aclosing
from pathlib import Path

from app.ai.client import AiClient
from app.ai.language import find_language

PROMPT = (Path(__file__).parent / "prompts" / "action_items.md").read_text(encoding="utf-8")
NOTHING = "NONE"  # what the prompt asks for when there is nothing to do


async def stream_action_items(ai: AiClient, note: str) -> AsyncGenerator[str]:
    """
    Gives no text at all when there is nothing to do, so that each app shows its own words.
    The start is held back only while it could still become NONE.
    """
    answer = ai.stream(
        purpose="action_items",
        instructions=PROMPT.format(language=find_language(note)),
        content=f"<note>\n{note}\n</note>",
    )
    start = ""
    started = False
    async with aclosing(answer):
        async for piece in answer:
            if started:
                yield piece
                continue
            start += piece
            if not NOTHING.startswith(start.strip(" .\n")):
                started = True
                yield start
    if not started and start.strip(" .\n") not in ("", NOTHING):
        yield start
