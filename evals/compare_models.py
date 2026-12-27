"""
Search by meaning with an older embedding model, next to the one that we use. Uses the real
Gemini. Run evals.run_search first, because this one takes the notes from the database.

    python -m evals.compare_models

Two models can't be mixed, so all pieces get new embeddings. They stay in memory: nothing in the
database changes, and both models are compared by the same code here.
"""

import argparse
import asyncio
import math
from functools import partial
from typing import Self

from sqlalchemy import select

from app.ai.embeddings import MODEL, MOST_TEXTS, Embedder, Embedding, GeminiEmbedder, Piece
from app.core.database import SessionLocal
from app.main import app, lifespan
from app.models import Note, NoteChunk
from app.services.library import LIBRARY
from evals.run import keep_trying
from evals.run_search import AT_ONCE, MINE, name_of, save, score_lines
from evals.search_questions import SearchQuestion, load_questions, place_of

OLDER = "gemini-embedding-001"
NamedPiece = tuple[str, Piece]  # the name of the note, as in search_questions.md


class OlderEmbedder(GeminiEmbedder):
    """This model has a setting for the task. The newer one reads it in the text."""

    model = OLDER

    @classmethod
    def like(cls, other: GeminiEmbedder) -> Self:
        """The same connection, and its calls count for the daily limit too."""
        return cls(other._gemini, record=other._record)

    async def embed_pieces(self, pieces: list[Piece]) -> list[Embedding]:
        texts = [f"{piece.title}\n{piece.text}".strip() for piece in pieces]
        return await self._embed("index", texts, "RETRIEVAL_DOCUMENT")

    async def embed_question(self, question: str) -> Embedding:
        [embedding] = await self._embed("search", [question], "RETRIEVAL_QUERY")
        return embedding


def closeness(one: Embedding, other: Embedding) -> float:
    """The same as in PostgreSQL. The length doesn't matter: the older model doesn't make it 1."""
    return math.sumprod(one, other) / (math.hypot(*one) * math.hypot(*other))


def closest_notes(
    question: Embedding, pieces: list[NamedPiece], embeddings: list[Embedding]
) -> list[str]:
    """Names, the closest first. The best piece of a note decides its place."""
    scored = [
        (closeness(question, embedding), name)
        for (name, _), embedding in zip(pieces, embeddings, strict=True)
    ]
    return list(dict.fromkeys(name for _, name in sorted(scored, reverse=True)))


async def embed_all(embedder: Embedder, pieces: list[NamedPiece]) -> list[Embedding]:
    embeddings: list[Embedding] = []
    for start in range(0, len(pieces), MOST_TEXTS):
        some = [piece for _, piece in pieces[start : start + MOST_TEXTS]]
        embeddings += await keep_trying(partial(embedder.embed_pieces, some), f"pieces {start}")
    return embeddings


async def places_for(
    embedder: Embedder,
    questions: list[SearchQuestion],
    pieces: list[NamedPiece],
    saved: list[Embedding] | None = None,
) -> list[int | None]:
    free = asyncio.Semaphore(AT_ONCE)

    async def embed(question: SearchQuestion) -> Embedding:
        async with free:
            return await keep_trying(
                partial(embedder.embed_question, question.text), f"question {question.number}"
            )

    embeddings = saved or await embed_all(embedder, pieces)
    asked = await asyncio.gather(*map(embed, questions))
    return [
        place_of(question.right, closest_notes(embedding, pieces, embeddings))
        for question, embedding in zip(questions, asked, strict=True)
    ]


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    questions = load_questions()

    async with SessionLocal() as db:
        rows = await db.execute(
            select(Note, NoteChunk)
            .join(NoteChunk, NoteChunk.note_id == Note.id)
            .where(Note.device_id.in_([LIBRARY, MINE]), NoteChunk.embedding_model == MODEL)
            .order_by(NoteChunk.id)
        )
        found = [(note, chunk) for note, chunk in rows]
    pieces = [(name_of(note), Piece(note.title, chunk.text)) for note, chunk in found]
    missing = {name for question in questions for name in question.right} - dict(pieces).keys()
    if missing:
        parser.exit(1, f"Run evals.run_search first. Not in the database: {sorted(missing)}\n")

    async with lifespan(app):
        now: GeminiEmbedder | None = app.state.embedder
        if now is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        saved = [[float(number) for number in chunk.embedding] for _, chunk in found]
        newer, older = await asyncio.gather(
            places_for(now, questions, pieces, saved),
            places_for(OlderEmbedder.like(now), questions, pieces),
        )

    print(f"\nnewer  older   ({MODEL} and {OLDER}, {len(pieces)} pieces)\n")
    for question, one, other in zip(questions, newer, older, strict=True):
        print(f"{one or '-':>5}  {other or '-':>5}   {question.number}. {question.text}")
    lines = score_lines("the same code for both models", questions, {"meaning": newer})
    save([*lines, *score_lines("the older model", questions, {"meaning": older}, OLDER)])


if __name__ == "__main__":
    asyncio.run(main())
