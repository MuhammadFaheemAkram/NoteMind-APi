"""A second AI call that marks the answer of the first one, with a right answer next to it."""

import hashlib
from contextlib import aclosing
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.ai.client import AiClient, AiError, AiProblem
from app.core.config import settings
from evals.ask_questions import AskQuestion

# The same model that writes the answers. gemini-3.8-flash is stronger and free too, but the free
# tier allows only 20 calls a day (27 December 2026), and one run needs 30.
MODEL = settings.gemini_model
NO_ANSWER = "The notes do not have the answer."
PROMPT = (Path(__file__).parent / "grader.md").read_text(encoding="utf-8")
VERSION = f"{MODEL}, prompt {hashlib.sha256(PROMPT.encode()).hexdigest()[:8]}"


class Part(BaseModel):
    """One fact of the right answer."""

    part: str
    said: bool


class Grade(BaseModel):
    """
    In this order: a model decides better when it first has to look at each part and give its
    reason. Code adds it up, because the model said "everything is there" when one was missing.
    """

    parts: list[Part]
    reason: str
    invented: bool

    @property
    def right(self) -> bool:
        return bool(self.parts) and all(part.said for part in self.parts) and not self.invented


async def grade(ai: AiClient, question: AskQuestion, notes: list[str], answer: str) -> Grade:
    parts = {
        "question_before": f"{question.before} - {question.said}" if question.before else "",
        "question": question.text,
        "right_answer": question.answer or NO_ANSWER,
        "notes": "\n---\n".join(notes),
        "answer": answer,
    }
    result = ai.stream(
        purpose="grade",
        instructions=PROMPT.format(no_answer=NO_ANSWER),
        content="\n\n".join(f"<{tag}>\n{text}\n</{tag}>" for tag, text in parts.items() if text),
        json_schema=Grade.model_json_schema(),
    )
    async with aclosing(result):
        text = "".join([piece async for piece in result])
    try:
        return Grade.model_validate_json(text)
    except ValidationError:
        raise AiError(AiProblem.BAD_ANSWER, "The grade did not have the right shape") from None
