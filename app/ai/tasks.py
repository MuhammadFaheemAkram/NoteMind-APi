"""Tasks with dates from one note. Every task has to prove itself with a quote."""

import re
from contextlib import aclosing
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.ai.client import AiClient, AiError, AiProblem
from app.ai.language import find_language

PROMPT = (Path(__file__).parent / "prompts" / "tasks.md").read_text(encoding="utf-8")
CALENDAR_DAYS = 14
# As people write them in Roman Urdu. Not "hafta" for Saturday, because it also means week.
URDU_DAYS = ["Peer", "Mangal", "Budh", "Jumerat", "Jumma or Jummay", "Sanichar", "Itwar"]
MAX_OUTPUT_TOKENS = 4000  # a quote for each task makes this longer than the other tools


class SuggestedTask(BaseModel):
    """What the model fills in, in this order: first the proof, then what it makes of it."""

    quote: str
    title: str
    due_text: str | None
    due_date: str | None  # text, so that one impossible date doesn't lose the other tasks


class Suggestions(BaseModel):
    tasks: list[SuggestedTask]


@dataclass(frozen=True)
class Task:
    title: str
    quote: str  # exactly as in the note, so that an app can find it there
    due_text: str | None  # exactly as in the note too
    due_date: date | None


@dataclass(frozen=True)
class FoundTasks:
    tasks: list[Task]
    dropped: int  # suggestions without a real quote


async def find_tasks(ai: AiClient, note: str, *, written_on: date) -> FoundTasks:
    answer = ai.stream(
        purpose="tasks",
        instructions=PROMPT.format(
            language=find_language(note),
            written_on=f"{written_on:%A %Y-%m-%d}",
            calendar=make_calendar(written_on),
        ),
        content=f"<note>\n{note}\n</note>",
        max_output_tokens=MAX_OUTPUT_TOKENS,
        json_schema=Suggestions.model_json_schema(),
    )
    async with aclosing(answer):
        text = "".join([piece async for piece in answer])
    try:
        suggestions = Suggestions.model_validate_json(text).tasks
    except ValidationError:  # its text has the words of the note, so it is not passed on
        raise AiError(AiProblem.BAD_ANSWER, "The tasks did not have the right shape") from None
    tasks = [task for suggestion in suggestions if (task := prove(suggestion, note))]
    return FoundTasks(tasks, dropped=len(suggestions) - len(tasks))


def make_calendar(written_on: date) -> str:
    """The model is bad at counting days and good at looking them up."""
    names = {0: ", today, aaj", 1: ", tomorrow, kal"}
    days = [written_on + timedelta(days=count) for count in range(CALENDAR_DAYS)]
    return "\n".join(
        f"{day.isoformat()}: {day:%A}, {URDU_DAYS[day.weekday()]}{names.get(count, '')}"
        for count, day in enumerate(days)
    )


def prove(suggestion: SuggestedTask, note: str) -> Task | None:
    """None when the quote is not in the note. A date needs its words in the note too."""
    quote = find_words(suggestion.quote, note)
    title = suggestion.title.strip()
    if quote is None or not title:
        return None
    due_text = find_words(suggestion.due_text or "", note)
    due_date = read_date(suggestion.due_date) if due_text else None
    return Task(title=title, quote=quote, due_text=due_text, due_date=due_date)


def find_words(words: str, note: str) -> str | None:
    """
    The same words as they stand in the note, or None. Only capitals, spaces, curly or
    straight quote marks, and the marks around the words may differ.
    """
    parts = words.strip(" \n\t.,;:!?\"'“”‘’").split()
    if not parts:
        return None
    pattern = r"\s+".join(re.escape(part) for part in parts)
    pattern = re.sub("['‘’]", "['‘’]", pattern)  # phones type curly ones, the model straight ones
    pattern = re.sub('["“”]', '["“”]', pattern)
    found = re.search(rf"(?<!\w){pattern}(?!\w)", note, re.IGNORECASE)
    return found.group() if found else None


def read_date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None
