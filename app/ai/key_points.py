"""The key points tool: one note in, a few lines of "topic: detail" out."""

from collections.abc import AsyncGenerator
from pathlib import Path

from app.ai.client import AiClient
from app.ai.language import find_language

PROMPT = (Path(__file__).parent / "prompts" / "key_points.md").read_text(encoding="utf-8")


def stream_key_points(ai: AiClient, note: str, *, max_points: int = 5) -> AsyncGenerator[str]:
    return ai.stream(
        purpose="key_points",
        instructions=PROMPT.format(max_points=max_points, language=find_language(note)),
        content=f"<note>\n{note}\n</note>",
    )
