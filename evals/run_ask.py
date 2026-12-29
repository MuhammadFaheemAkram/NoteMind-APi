"""
Ask all questions with the real search and the real AI.

    python -m evals.run_ask --note "first version"

It shows only totals. Then: python -m evals.grade_ask
To mark some of them yourself, do that first, with fresh eyes: python -m evals.mark_ask

    python -m evals.run_ask --slow --note "first version"

Asks only the follow-ups, as if the call that makes them complete was too slow. The normal run
waits for that call, so it can't see what happens then. Next: python -m evals.grade_ask --slow
"""

import argparse
import asyncio
from collections import Counter
from contextlib import aclosing
from datetime import date
from functools import partial

from app.ai.ask_notes import stream_answer_from_notes
from app.ai.client import AiError
from app.ai.full_question import complete_question, without_ai
from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app, lifespan
from app.services.ask_service import AskService, as_pieces
from app.services.library import LIBRARY
from app.services.search_service import SearchService
from evals.ask_answers import FILE, SLOW_FILE, AskAnswer, AskRun, load, save
from evals.ask_questions import AskQuestion, check_ask_answer, load_ask_questions
from evals.run import NothingLeftToday, keep_trying, one_by_one
from evals.run_search import MINE, name_of

SLOW_TIMES = 3  # there are few follow-ups, so one round says little


async def answer(question: AskQuestion, slow: bool = False) -> AskAnswer:
    async def ask() -> AskAnswer:
        async with SessionLocal() as db:
            search = SearchService(db, app.state.embedder, app.state.budget)
            service = AskService(db, search, app.state.ai)
            # Not service.complete: it hides a failure, and we would score something else.
            if slow:
                full = without_ai(question.text, question.history)
            else:
                full = await complete_question(app.state.ai, question.text, question.history)
            hits = await service.find(full, [MINE, LIBRARY])
        pieces = stream_answer_from_notes(app.state.ai, as_pieces(hits), full.text, full.history)
        async with aclosing(pieces):
            text = "".join([piece async for piece in pieces]).strip()
        sources = [name_of(hit.note) for hit in hits]
        return AskAnswer(
            number=question.number,
            text=text,
            sources=sources,
            found=question.is_found_in(sources) if question.answer else None,
            flags=[*check_ask_answer(question, sources, text)],
            searched=full.searches,
        )

    return await keep_trying(ask, f"question {question.number}")


def show_totals(run: AskRun) -> None:
    searched = [one for one in run.answers if one.found is not None]
    missed = [str(one.number) for one in searched if not one.found]
    print(f"The search found the notes for {len(searched) - len(missed)} of {len(searched)}.")
    print(f"Not for question {', '.join(missed)}." if missed else "")
    flags = Counter(flag for one in run.answers for flag in one.flags)
    print("Flags: " + (", ".join(f"{flag} {count}" for flag, count in flags.items()) or "none"))
    print(f"Cost: ${run.cost_usd}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--note", required=True, help="what you changed since the last run")
    parser.add_argument("--slow", action="store_true", help="only follow-ups, without the 1st call")
    parser.add_argument("--pause", type=float, help="seconds between two questions")
    parser.add_argument("--replace", action="store_true", help="drop marks that aren't finished")
    options = parser.parse_args()
    file = SLOW_FILE if options.slow else FILE
    if file == FILE and file.exists() and not options.replace and load().marked and load().unmarked:
        parser.exit(1, "Some answers still need your mark. Use --replace to drop them.\n")

    pause = options.pause or (4.2 if options.slow else 8.4)  # one call for each question, or two
    questions = load_ask_questions()
    if options.slow:
        questions = [one for one in questions if one.history] * SLOW_TIMES
    async with lifespan(app):
        if app.state.ai is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        before = app.state.budget.spent_usd
        try:
            calls = [partial(answer, one, options.slow) for one in questions]
            results = await one_by_one(calls, pause)
        except NothingLeftToday as error:
            parser.exit(1, f"Nothing saved: the calls of today are used up. {error}.\n")
        cost = app.state.budget.spent_usd - before

    failed = [
        f"{question.number}: {result.problem}. {result}"
        for question, result in zip(questions, results, strict=True)
        if isinstance(result, AiError)
    ]
    if failed:  # half a run gives no score
        parser.exit(1, "\n".join(["Nothing saved. These failed:", *failed]) + "\n")
    run = AskRun(
        model=settings.gemini_model,
        date=date.today().isoformat(),
        what_changed=options.note,
        cost_usd=f"{cost:.4f}",
        answers=results,
    )
    save(run, file)
    show_totals(run)


if __name__ == "__main__":
    asyncio.run(main())
