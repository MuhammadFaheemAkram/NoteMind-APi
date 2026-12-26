"""The improve writing tool: one note in, the same note without mistakes out."""

from collections.abc import AsyncGenerator
from pathlib import Path

from app.ai.client import MAX_OUTPUT_TOKENS, AiClient
from app.ai.language import Language, find_language

PROMPT = (Path(__file__).parent / "prompts" / "improve_writing.md").read_text(encoding="utf-8")

ENGLISH_EXAMPLE = '"pls" becomes "please", and "she go" becomes "she goes"'
ROMAN_URDU_EXAMPLE = '"kr rha" becomes "kar raha", and "thk" becomes "theek"'


def stream_improved(ai: AiClient, note: str) -> AsyncGenerator[str]:
    language = find_language(note)
    example = ROMAN_URDU_EXAMPLE if language is Language.ROMAN_URDU else ENGLISH_EXAMPLE
    return ai.stream(
        purpose="improve_writing",
        instructions=PROMPT.format(language=language, example=example),
        content=f"<note>\n{note}\n</note>",
        # The answer is as long as the note, and a token is hardly ever less than one letter.
        max_output_tokens=max(MAX_OUTPUT_TOKENS, len(note)),
    )
