"""
Writes a question in both languages of the notes, for the search. An English note about a launch
was at place 6 for "Launch late kyun hua?", because notes in Roman Urdu came first.
"""

from contextlib import aclosing
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.ai.client import AiClient, AiError, AiProblem
from app.ai.language import Language, find_language

PROMPT = (Path(__file__).parent / "prompts" / "both_languages.md").read_text(encoding="utf-8")


class BothLanguages(BaseModel):
    english: str
    roman_urdu: str


async def ask_in_both_languages(ai: AiClient, question: str) -> list[str]:
    """The question itself, and then what is missing: English, Roman Urdu or both."""
    answer = ai.stream(
        purpose="both_languages",
        instructions=PROMPT,
        content=f"<question>\n{question}\n</question>",
        json_schema=BothLanguages.model_json_schema(),
    )
    async with aclosing(answer):
        text = "".join([piece async for piece in answer])
    try:
        both = BothLanguages.model_validate_json(text)
    except ValidationError:
        raise AiError(AiProblem.BAD_ANSWER, "The question did not have the right shape") from None

    language = find_language(question)
    others = [
        text.strip()
        for text, its_language in (
            (both.english, Language.ENGLISH),
            (both.roman_urdu, Language.ROMAN_URDU),
        )
        if its_language is not language
    ]
    return list(dict.fromkeys([question, *filter(None, others)]))
