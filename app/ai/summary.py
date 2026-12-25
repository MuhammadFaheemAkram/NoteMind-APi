"""The summary tool: one note in, a few plain lines out."""

from collections.abc import AsyncGenerator
from pathlib import Path

from app.ai.client import AiClient
from app.ai.language import find_language

PROMPT = (Path(__file__).parent / "prompts" / "summary.md").read_text(encoding="utf-8")


def stream_summary(ai: AiClient, note: str, *, max_points: int = 3) -> AsyncGenerator[str]:
    return ai.stream(
        purpose="summary",
        instructions=PROMPT.format(max_points=max_points, language=find_language(note)),
        content=f"<note>\n{note}\n</note>",
    )
