"""
Search the answer to all 30 questions in three ways, and score them. Uses the real Gemini for
the embeddings, and the real database with the library in it.

    python -m evals.run_search --note "first search"

Code does the scoring: is one of the right notes in the first five?
"""

import argparse
import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path

from sqlalchemy import select

from app.ai.embeddings import MODEL, Embedder
from app.ai.ranking import combine_by_place
from app.core.database import SessionLocal
from app.main import app, lifespan
from app.models import Note
from app.repositories.note_repository import NoteRepository
from app.services.library import LIBRARY
from app.services.note_service import hash_text
from app.services.search_service import SearchService
from evals.notes import load_notes
from evals.run import keep_trying
from evals.search_questions import SearchQuestion, in_top, load_questions, place_of
from scripts.import_library import wait_until_indexed

MINE = "evals"  # a pretend phone with the made-up notes of notes.md
AT_ONCE = 5  # more calls than this, and Gemini drops some
SCORES = Path(__file__).parent / "SEARCH_SCORES.md"
HEADER = """# Scores for the search

30 questions from `search_questions.md`, compared by code. The goal: a right note in the first five
for at least 27 of 30. With so few questions, a difference of one or two can be luck.

| Date | Embeddings | What changed | Search | In the first 5 | First | English | Roman Urdu |
|---|---|---|---|---|---|---|---|
"""
CANDIDATES = 50  # from each search, before they are combined
WORDS_COUNT = 0.5  # next to meaning. Common words such as "tha" find many wrong notes
Places = dict[str, list[int | None]]  # for each way of searching, one place for each question


def name_of(note: Note) -> str:
    """As in search_questions.md."""
    if note.device_id == MINE:
        return f"mine > {note.local_id}"
    return f"{note.local_id.split('.')[0]} > {note.title}"


async def upload_mine() -> None:
    """Notes that are still the same are not indexed again."""
    rows = [
        {
            "device_id": MINE,
            "local_id": note.id,
            "title": note.title,
            "content": note.text,
            "content_hash": hash_text(note.title, note.text),
            "updated_at": datetime(2027, 3, 3, tzinfo=UTC),
        }
        for note in load_notes()
    ]
    async with SessionLocal() as db:
        await NoteRepository(db).save(rows)
        await db.commit()


@dataclass(frozen=True)
class Found:
    """The best note comes first in each list."""

    words: list[Note]
    meaning: list[Note]
    both: list[Note]


async def find_three_ways(embedder: Embedder, question: str, device_ids: list[str]) -> Found:
    embedding = await embedder.embed_question(question)
    async with SessionLocal() as db:
        search = SearchService(db, embedder, app.state.budget)
        words = [hit.note for hit in await search.by_words(question, device_ids, CANDIDATES)]
        meaning = [hit.note for hit in await search.by_meaning(embedding, device_ids, CANDIDATES)]
    by_id = {note.id: note for note in [*words, *meaning]}
    order = combine_by_place(
        [[note.id for note in meaning], [note.id for note in words]], [1, WORDS_COUNT]
    )
    return Found(words, meaning, [by_id[id] for id in order])


async def find_all(embedder: Embedder, questions: list[SearchQuestion]) -> list[Found]:
    free = asyncio.Semaphore(AT_ONCE)

    async def find(question: SearchQuestion) -> Found:
        async with free:
            return await keep_trying(
                partial(find_three_ways, embedder, question.text, [LIBRARY, MINE]),
                f"question {question.number}",
            )

    return await asyncio.gather(*map(find, questions))


def places_in(questions: list[SearchQuestion], results: list[Found]) -> Places:
    return {
        way: [
            place_of(question.right, [name_of(note) for note in getattr(found, way)])
            for question, found in zip(questions, results, strict=True)
        ]
        for way in ("words", "meaning", "both")
    }


def show(questions: list[SearchQuestion], places: Places) -> None:
    """The place of the first right note. A dash: not found at all."""
    print("\nwords  meaning  both")
    for i, question in enumerate(questions):
        if i == 0 or question.group != questions[i - 1].group:
            print(f"\n{question.group}")
        words, meaning, both = (str(places[way][i] or "-") for way in places)
        print(f"{words:>5}  {meaning:>7}  {both:>4}   {question.number}. {question.text}")


def score_lines(
    what_changed: str, questions: list[SearchQuestion], places: Places, model: str = MODEL
) -> list[str]:
    urdu = ["Roman Urdu" in question.group for question in questions]
    lines = []
    for way, all_places in places.items():
        roman = [place for place, is_urdu in zip(all_places, urdu, strict=True) if is_urdu]
        english = [place for place, is_urdu in zip(all_places, urdu, strict=True) if not is_urdu]
        lines.append(
            f"| {date.today()} | {model} | {what_changed.replace('|', '/')} | {way} "
            f"| {in_top(all_places)} of {len(all_places)} | {in_top(all_places, 1)} "
            f"| {in_top(english)} of {len(english)} | {in_top(roman)} of {len(roman)} |"
        )
    return lines


def save(lines: list[str]) -> None:
    text = "\n".join(lines)
    before = SCORES.read_text(encoding="utf-8") if SCORES.exists() else HEADER
    SCORES.write_text(f"{before}{text}\n", encoding="utf-8")
    print(f"\n{text}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--note", required=True, help="what you changed since the last run")
    options = parser.parse_args()
    questions = load_questions()

    async with lifespan(app):
        if app.state.embedder is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        await upload_mine()
        app.state.indexer.wake()
        await wait_until_indexed(MINE)
        await wait_until_indexed(LIBRARY)
        async with SessionLocal() as db:
            notes = await db.scalars(select(Note).where(Note.device_id.in_([LIBRARY, MINE])))
            known = {name_of(note) for note in notes}
        missing = {name for question in questions for name in question.right} - known
        if missing:  # it would count as not found
            parser.exit(1, f"These notes are not in the database: {sorted(missing)}\n")
        results = await find_all(app.state.embedder, questions)

    places = places_in(questions, results)
    show(questions, places)
    save(score_lines(options.note, questions, places))


if __name__ == "__main__":
    asyncio.run(main())
