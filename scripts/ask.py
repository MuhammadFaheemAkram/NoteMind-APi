"""
Ask all notes, and see the sources and the answer. Uses the real Gemini and the real database.

    python -m scripts.ask "Mera BP kitna tha?"

It searches the library and the made-up notes. Run evals.run_search once before, to upload those.
"""

import argparse
import asyncio
import time
from contextlib import aclosing

from app.core.database import SessionLocal
from app.main import app, lifespan
from app.services.ask_service import AskService
from app.services.search_service import SearchService


async def show_answer(question: str, phone: str) -> None:
    started = time.perf_counter()
    async with SessionLocal() as db:
        search = SearchService(db, app.state.embedder, app.state.budget)
        events = await AskService(db, search, app.state.ai).ask(question, phone)
    print(f"\n{question}")
    async with aclosing(events):
        async for event in events:
            seconds = f"{time.perf_counter() - started:5.2f} s"
            for source in event.get("sources", []):
                print(f"  [{source['n']}] {source['title']} ({source['project'] or 'mine'})")
            if "delta" in event:
                print(f"{seconds}  {event['delta']!r}")
            elif "sources" not in event:
                print(f"{seconds}  {dict(event)}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", nargs="+")
    parser.add_argument("--phone", default="evals", help="the device_id of the notes")
    options = parser.parse_args()
    async with lifespan(app):
        if app.state.ai is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        for question in options.questions:
            await show_answer(question, options.phone)


if __name__ == "__main__":
    asyncio.run(main())
