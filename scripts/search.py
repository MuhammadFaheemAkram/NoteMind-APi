"""
Print the closest pieces of the library for a question. Uses the real Gemini and the database.

    python -m scripts.search "How do I stop two servers from doing the same job?"
"""

import argparse
import asyncio

from app.ai.client import AiError
from app.core.database import SessionLocal
from app.main import app, lifespan
from app.repositories.note_repository import NoteRepository
from app.services.library import LIBRARY


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", nargs="+")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()

    async with lifespan(app):
        if app.state.embedder is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        for question in args.questions:
            try:
                embedding = await app.state.embedder.embed_question(question)
            except AiError as error:
                parser.exit(1, f"Failed: {error.problem}. {error}\n")
            async with SessionLocal() as db:
                matches = await NoteRepository(db).find_closest(
                    embedding, device_ids=[LIBRARY], limit=args.limit
                )
            print(f"\n{question}")
            for match in matches:
                project = match.note.local_id.split(".")[0]
                start = " ".join(match.chunk.text.split())[:90]
                print(f"  {match.closeness:.2f}  {match.note.title} ({project})\n        {start}")


if __name__ == "__main__":
    asyncio.run(main())
