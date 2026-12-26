"""The ask tool: one note and a question in, a short answer from that note out."""

from collections.abc import AsyncGenerator
from pathlib import Path

from app.ai.client import AiClient
from app.ai.language import Language, find_language

PROMPT = (Path(__file__).parent / "prompts" / "ask.md").read_text(encoding="utf-8")


def stream_answer(ai: AiClient, note: str, question: str) -> AsyncGenerator[str]:
    """The answer is in the language of the question, also when the note has another one."""
    language = find_language(question)
    # Only the word for this language: with both in the prompt, English answers became mixed.
    you = "aap" if language is Language.ROMAN_URDU else "you"
    if language is Language.UNKNOWN:
        language = "the language and script of the question"
    return ai.stream(
        purpose="ask",
        instructions=PROMPT.format(language=language, you=you),
        content=f"<note>\n{note}\n</note>\n\n<question>\n{question}\n</question>",
    )
