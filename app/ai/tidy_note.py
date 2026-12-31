"""
Spoken words in, a tidy note with a title out.

The model only sees the words from speech.py and never hears the recording, so it can't hear a
name wrong. But it can still change one, so the user sees both before anything is saved.
"""

import unicodedata
from contextlib import aclosing
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.ai.client import MAX_OUTPUT_TOKENS, AiClient, AiError, AiProblem
from app.ai.language import Language, find_language

PROMPT = (Path(__file__).parent / "prompts" / "tidy_note.md").read_text(encoding="utf-8")
# Not Language.ROMAN_URDU: that turned the English sentences of a mixed recording into Urdu.
MIXED = (
    "the languages of the person, mixed the way they mixed them: what they said in English stays "
    "in English, and what they said in Urdu is written in Roman Urdu, which is Urdu in Latin "
    "letters"
)


class TidyNote(BaseModel):
    title: str
    text: str


class Sentence(BaseModel):
    """
    The app never sees the language. It is here because the model writes it first, so it has to
    choose again for each sentence. Without it, a note often stayed in the language of its start.
    """

    language: Literal["English", "Roman Urdu", "both"]
    text: str


class TidyAnswer(BaseModel):
    """The title comes last, so that it can't choose the language of the note."""

    paragraphs: list[list[Sentence]]
    title: str

    def as_note(self) -> TidyNote:
        paragraphs = [
            " ".join(s.text.strip() for s in one if s.text.strip()) for one in self.paragraphs
        ]
        return TidyNote(
            title=" ".join(self.title.split()), text="\n\n".join(filter(None, paragraphs))
        )


async def tidy_up(ai: AiClient, spoken: str) -> TidyNote:
    answer = ai.stream(
        purpose="tidy_note",
        instructions=PROMPT.format(language=find_spoken_language(spoken)),
        content=f"<spoken>\n{spoken}\n</spoken>",
        # The note is about as long as the words, and a token is hardly ever less than one letter.
        max_output_tokens=max(MAX_OUTPUT_TOKENS, len(spoken)),
        json_schema=TidyAnswer.model_json_schema(),
    )
    async with aclosing(answer):
        text = "".join([piece async for piece in answer])
    try:
        note = TidyAnswer.model_validate_json(text).as_note()
    except ValidationError:  # its text has the words of the user, so it is not passed on
        raise AiError(AiProblem.BAD_ANSWER, "The note did not have the right shape") from None
    if not note.text:
        raise AiError(AiProblem.BAD_ANSWER, "The note was empty")
    return note


def find_spoken_language(spoken: str) -> str:
    """Goes into the prompt after "Write in". Other than Latin letters always mean Urdu here."""
    if any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in spoken):
        return MIXED
    return MIXED if find_language(spoken) is Language.ROMAN_URDU else find_language(spoken)
