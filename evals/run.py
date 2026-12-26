"""
Run one tool on every test note with the real AI.

    python -m evals.run action_items --note "first prompt"

It shows only totals, so that you mark with fresh eyes. Then: python -m evals.mark action_items
"""

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from contextlib import aclosing
from datetime import date
from functools import partial

from app.ai.client import AiCall, AiClient, AiError, AiProblem, GeminiClient, connect_to_gemini
from app.core.config import settings
from evals.answers import Answer, Run, load, path_of, save
from evals.checks import check_answer
from evals.notes import EvalNote, load_notes
from evals.tools import TOOLS, EvalTool

TRIES = 3
LONGEST_WAIT_SECONDS = 90  # a longer one means that the calls of today are used up


class NothingLeftToday(Exception):
    pass


async def keep_trying[T](call: Callable[[], Awaitable[T]], name: str, usual_wait: int = 60) -> T:
    """Tries again when Gemini is busy or stops, but doesn't wait for tomorrow."""
    for attempt in range(1, TRIES + 1):
        try:
            return await call()
        except AiError as error:
            if error.problem not in (AiProblem.BUSY, AiProblem.UNAVAILABLE):
                raise
            # Only a limit needs a long wait. A lost connection is back soon, or not at all.
            wait = usual_wait if error.problem == AiProblem.BUSY else min(usual_wait, 5)
            seconds = error.retry_after_seconds or wait
            if seconds > LONGEST_WAIT_SECONDS:
                raise NothingLeftToday(f"Try again in {seconds // 60 + 1} minutes") from error
            if attempt == TRIES:
                raise
            print(f"{name}: {error.problem}, trying again in {seconds} s")
            await asyncio.sleep(seconds)
    raise AssertionError("not reached")


async def one_by_one[T](calls: list[Callable[[], Awaitable[T]]], pause: float) -> list[T | AiError]:
    """Starts one call every few seconds. NothingLeftToday stops all of them at once."""

    async def later(position: int, call: Callable[[], Awaitable[T]]) -> T | AiError:
        await asyncio.sleep(position * pause)
        try:
            return await call()
        except AiError as error:
            return error

    return await asyncio.gather(*(later(i, call) for i, call in enumerate(calls)))


async def ask(ai: AiClient, tool: EvalTool, note: EvalNote, *, usual_wait: int = 60) -> str:
    """The whole answer."""

    async def read() -> str:
        async with aclosing(tool.start(ai, note)) as pieces:
            return "".join([piece async for piece in pieces])

    return await keep_trying(read, note.id, usual_wait)


async def ask_all(
    ai: AiClient, tool: EvalTool, notes: list[EvalNote], pause: float
) -> list[str | AiError]:
    return await one_by_one([partial(ask, ai, tool, note) for note in notes], pause)


def build_answer(tool: EvalTool, note: EvalNote, text: str) -> Answer:
    return Answer(text.strip(), [*check_answer(note, text, tool)])


def show_totals(run: Run) -> None:
    flags = [flag for sides in run.answers.values() for flag in sides["ai"].flags]
    counts = ", ".join(f"{flag} {flags.count(flag)}" for flag in dict.fromkeys(flags))
    clean = sum(not sides["ai"].flags for sides in run.answers.values())
    print(f"{clean} of {len(run.answers)} without a flag. {counts}")
    print(f"Cost: ${run.cost_usd}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=TOOLS)
    parser.add_argument("--note", required=True, help="what you changed since the last run")
    # The free tier has a limit per minute, and one per day that is shared with my other projects.
    parser.add_argument("--pause", type=float, default=4.5, help="seconds between two calls")
    parser.add_argument("--replace", action="store_true", help="drop marks that aren't finished")
    options = parser.parse_args()
    tool = TOOLS[options.tool]
    if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
        parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
    if path_of(tool.name).exists() and not options.replace:
        left = load(tool.name).unmarked
        if left:
            parser.exit(1, f"{len(left)} answers still need a mark. Use --replace to drop them.\n")

    notes = load_notes(tool.notes)
    calls: list[AiCall] = []
    gemini = connect_to_gemini(settings.gemini_api_key.get_secret_value())
    ai = GeminiClient(gemini, model=settings.gemini_model, record=calls.append)
    try:
        results = await ask_all(ai, tool, notes, options.pause)
    except NothingLeftToday as error:
        parser.exit(1, f"Nothing saved: the calls of today are used up. {error}.\n")
    finally:
        await gemini.aio.aclose()

    failed = [
        f"{note.id}: {result.problem}. {result}"
        for note, result in zip(notes, results, strict=True)
        if isinstance(result, AiError)
    ]
    if failed:  # half a run gives no score
        parser.exit(1, "\n".join(["Nothing saved. These failed:", *failed]) + "\n")

    run = Run(
        tool=tool.name,
        model=settings.gemini_model,
        date=date.today().isoformat(),
        what_changed=options.note,
        cost_usd=f"{sum(call.cost_usd or 0 for call in calls):.4f}",
        answers={
            note.id: {"ai": build_answer(tool, note, str(text))}
            for note, text in zip(notes, results, strict=True)
        },
        to_mark=list(tool.to_mark) or [note.id for note in notes],
    )
    save(run)
    show_totals(run)


if __name__ == "__main__":
    asyncio.run(main())
