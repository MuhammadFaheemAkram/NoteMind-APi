"""The tools that can be scored, and what is different for each of them."""

from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from pathlib import Path

from app.ai.action_items import stream_action_items
from app.ai.ask import stream_answer
from app.ai.client import AiClient
from app.ai.improve_writing import stream_improved
from app.ai.key_points import stream_key_points
from app.ai.summary import stream_summary
from evals.notes import MESSY_NOTES, NOTES, EvalNote

MAX_POINTS = 3
MAX_KEY_POINTS = 5


@dataclass(frozen=True)
class EvalTool:
    name: str  # the same as in the API
    start: Callable[[AiClient, EvalNote], AsyncGenerator[str]]
    good: str  # what a 2 means
    max_lines: int | None = None
    to_mark: tuple[str, ...] = ()  # note ids, chosen before the first run. Empty means all.
    asks: bool = False  # uses the question of the note, and has a right answer
    rewrites: bool = False  # gives back the whole note
    notes: Path = NOTES


TOOLS = {
    tool.name: tool
    for tool in (
        EvalTool(
            name="summary",
            start=lambda ai, note: stream_summary(ai, note.text, max_points=MAX_POINTS),
            good="you would be happy to see this summary in the app",
            max_lines=MAX_POINTS,
        ),
        EvalTool(
            name="action_items",
            start=lambda ai, note: stream_action_items(ai, note.text),
            good="all of your own tasks are there, and nothing else",
            # Each has a "don't", a task for somebody else, or many tasks.
            to_mark=("en-1", "en-3", "ru-2", "ru-5", "mix-3"),
        ),
        EvalTool(
            name="ask",
            start=lambda ai, note: stream_answer(ai, note.text, note.question),
            good="it says the same as the right answer, and nothing that is not in the note",
            max_lines=2,
            # Three have no clear answer in the note. That is where an AI starts to guess.
            to_mark=("en-5", "ru-4", "ru-5", "mix-2", "mix-4"),
            asks=True,
        ),
        EvalTool(
            name="improve_writing",
            start=lambda ai, note: stream_improved(ai, note.text),
            good="the mistakes are gone, everything is still there, and it still sounds like you",
            to_mark=("en-1", "en-2", "ru-1", "ru-2", "mix-1"),
            rewrites=True,
            notes=MESSY_NOTES,
        ),
        EvalTool(
            name="key_points",
            start=lambda ai, note: stream_key_points(ai, note.text, max_points=MAX_KEY_POINTS),
            good="the most useful details are there, and each has a clear topic",
            max_lines=MAX_KEY_POINTS,
            # Many details, a date nobody is sure of, or something that is not known yet.
            to_mark=("en-2", "ru-3", "ru-5", "mix-4", "mix-5"),
        ),
    )
}
