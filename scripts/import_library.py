"""
Import learning notes as the library, and index them. Uses the real Gemini and the real database.
On the free tier, import only files that are already public.

    python -m scripts.import_library devjourney=../devjourney-api/docs/LEARNING_NOTES.md

Run it again after a change: only changed sections are indexed again.
"""

import argparse
import asyncio
import re
from datetime import UTC, datetime
from pathlib import Path

from app.core.database import SessionLocal
from app.main import app, lifespan
from app.repositories.note_repository import NoteRepository
from app.services.library import LIBRARY, import_project


def project_file(text: str) -> tuple[str, Path]:
    name, _, path = text.partition("=")
    if not re.fullmatch(r"[a-z0-9-]{1,40}", name) or not Path(path).is_file():
        raise argparse.ArgumentTypeError(f"{text!r} is not name=file")
    return name, Path(path)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=project_file, metavar="name=file")
    files = parser.parse_args().files

    async with lifespan(app):
        if app.state.indexer is None:
            parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")
        for name, path in files:
            changed = datetime.fromtimestamp(path.stat().st_mtime, UTC)
            async with SessionLocal() as db:
                result = await import_project(db, name, path.read_text(), changed)
            print(f"{name}: {result.saved} notes, {result.deleted} old ones deleted")
        app.state.indexer.wake()
        await wait_until_indexed(LIBRARY)


async def wait_until_indexed(device_id: str) -> None:
    """The indexer tries again by itself when Gemini is busy. Its log says why it waits."""
    before = -1
    while True:
        async with SessionLocal() as db:
            waiting = await NoteRepository(db).count_waiting(device_id)
        if waiting != before:
            print(f"{waiting} notes left to index")
        if waiting == 0:
            return
        before = waiting
        await asyncio.sleep(0.5)


if __name__ == "__main__":
    asyncio.run(main())
