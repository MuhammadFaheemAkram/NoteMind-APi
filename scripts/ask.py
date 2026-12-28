"""
Ask all notes, and see the sources and the answer. Uses the real Gemini and the real database.

    python -m scripts.ask "Mera BP kitna tha?"
    python -m scripts.ask --talk "Nayi laptop battery kitne ki hai?" "Aur online?"

It searches the library and the made-up notes. Run evals.run_search once before, to upload those.
"""

import argparse
import asyncio
import time
from collections.abc import Sequence
from contextlib import aclosing

from app.ai.full_question import Turn
from app.core.database import SessionLocal
from app.main import app, lifespan
from app.schemas.ai import MOST_TURNS
from app.services.ask_service import AskService
from app.services.library import LIBRARY
from app.services.search_service import SearchService


async def show_answer(question: str, phone: str, history: Sequence[Turn]) -> str:
    started = time.perf_counter()
    async with SessionLocal() as db:
        search = SearchService(db, app.state.embedder, app.state.budget)
        service = AskService(db, search, app.state.ai)
        events = await service.ask(question, [phone, LIBRARY], history)
    print(f"\n{question}")
    answer = ""
    async with aclosing(events):
        async for event in events:
            seconds = f"{time.perf_counter() - started:5.2f} s"
            for source in event.get("sources", []):
                print(f"  [{source['n']}] {source['title']}")
            answer += event.get("delta", "")
            if "delta" in event:
                print(f"{seconds}  {event['delta']!r}")
            elif "sources" not in event:
                print(f"{seconds}  {dict(event)}")
    return answer


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", nargs="+")
    parser.add_argument("--phone", default="evals", help="the device_id of the notes")
    parser.add_argument("--talk", action="store_true", help="each question follows the last one")
    options = parser.parse_args()
    async with lifespan(app):
        if app.state.ai is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        history: list[Turn] = []
        for question in options.questions:
            answer = await show_answer(question, options.phone, history)
            if options.talk:
                history = [*history, Turn(question, answer)][-MOST_TURNS:]


if __name__ == "__main__":
    asyncio.run(main())
