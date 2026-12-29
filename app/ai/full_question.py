"""
Prepares a question before the search. It makes a follow-up such as "Aur online?" complete, and
writes the question in both languages of the notes: an English note about a launch was at place 6
for "Launch late kyun hua?", because notes in Roman Urdu came first.
"""

from collections.abc import Sequence
from contextlib import aclosing
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.ai.client import AiClient, AiError, AiProblem
from app.ai.language import Language, find_first_language, find_language

PROMPTS = Path(__file__).parent / "prompts"
PROMPT = (PROMPTS / "full_question.md").read_text(encoding="utf-8").strip()
FOLLOW_UP = (PROMPTS / "follow_up.md").read_text(encoding="utf-8").rstrip()


@dataclass(frozen=True)
class Turn:
    """A question before this one, and what the AI said."""

    question: str
    answer: str


@dataclass(frozen=True)
class FullQuestion:
    text: str  # for the AI that writes the answer
    searches: list[str]  # the same question in other words
    history: Sequence[Turn] = ()  # only when the text still needs it


class BothLanguages(BaseModel):
    english: str
    roman_urdu: str


async def complete_question(
    ai: AiClient, question: str, history: Sequence[Turn] = ()
) -> FullQuestion:
    content = f"<question>\n{question}\n</question>"
    if history:
        content = f"{as_conversation(history)}\n\n{content}"
    answer = ai.stream(
        purpose="full_question",
        instructions=PROMPT + FOLLOW_UP if history else PROMPT,
        content=content,
        json_schema=BothLanguages.model_json_schema(),
    )
    async with aclosing(answer):
        text = "".join([piece async for piece in answer])
    try:
        both = BothLanguages.model_validate_json(text)
    except ValidationError:
        raise AiError(AiProblem.BAD_ANSWER, "The question did not have the right shape") from None
    english, roman_urdu = both.english.strip(), both.roman_urdu.strip()
    if not english or not roman_urdu:
        raise AiError(AiProblem.BAD_ANSWER, "The question is empty in one language")

    if history:  # my own words are not complete, so they would only find wrong notes
        language = find_first_language(question, *questions_before(history))
        text = roman_urdu if language is Language.ROMAN_URDU else english
        return FullQuestion(text, list(dict.fromkeys([english, roman_urdu])))
    match find_language(question):
        case Language.ENGLISH:
            others = [roman_urdu]
        case Language.ROMAN_URDU:
            others = [english]
        case _:
            others = [english, roman_urdu]
    return FullQuestion(question, list(dict.fromkeys([question, *others])))


def without_ai(question: str, history: Sequence[Turn] = ()) -> FullQuestion:
    """
    Not as good. The question stays alone, and the conversation goes along next to it: with both
    in one text, the AI answered the old question again. Only the search gets them together too,
    because the words of the last question lead to its notes.
    """
    if not history:
        return FullQuestion(question, [question])
    together = f"{history[-1].question} {history[-1].answer} {question}"
    return FullQuestion(question, [question, together], history)


def as_conversation(history: Sequence[Turn]) -> str:
    turns = "\n".join(f"Question: {turn.question}\nAnswer: {turn.answer}" for turn in history)
    return f"<conversation>\n{turns}\n</conversation>"


def questions_before(history: Sequence[Turn]) -> list[str]:
    """The last one first."""
    return [turn.question for turn in reversed(history)]
