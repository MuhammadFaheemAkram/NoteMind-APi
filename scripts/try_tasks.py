"""
Find the tasks in one made-up note, a few times. Calls the real Gemini.

    python -m scripts.try_tasks
    python -m scripts.try_tasks --note mix-4 --times 1
"""

import argparse
import asyncio
from datetime import date

from app.ai.call_log import log_call
from app.ai.client import AiError, GeminiClient, connect_to_gemini
from app.ai.tasks import FoundTasks, find_tasks
from app.core.config import settings
from evals.notes import load_notes

WRITTEN_ON = date(2027, 3, 3)  # a Wednesday, the same day as in evals/tasks.md


def show(found: FoundTasks) -> None:
    for task in found.tasks:
        print(f"  title     {task.title}")
        print(f"  quote     {task.quote}")
        print(f"  due_text  {task.due_text or '-'}")
        print(f"  due_date  {task.due_date.strftime('%A %Y-%m-%d') if task.due_date else '-'}\n")
    print(f"  {len(found.tasks)} tasks, {found.dropped} dropped because the quote was not real\n")


async def main() -> None:
    notes = {note.id: note for note in load_notes()}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--note", choices=notes, default="ru-1", help="an id from evals/notes.md")
    parser.add_argument("--times", type=int, default=3)
    options = parser.parse_args()
    if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
        parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")

    note = notes[options.note]
    print(f"{note.title}, written on {WRITTEN_ON:%A %Y-%m-%d}\n{note.text}\n")
    gemini = connect_to_gemini(settings.gemini_api_key.get_secret_value())
    ai = GeminiClient(gemini, model=settings.gemini_model, record=log_call)
    try:
        for time in range(1, options.times + 1):
            print(f"Run {time}")
            show(await find_tasks(ai, note.text, written_on=WRITTEN_ON))
    except AiError as error:
        print(f"Failed: {error.problem}. {error}")
    finally:
        await gemini.aio.aclose()


if __name__ == "__main__":
    asyncio.run(main())
