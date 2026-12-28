"""
Create (or repair) the demo user, with the test notes: the 16 made-up notes of the evals and 158
learning notes of my other projects. All of them are public, so Gemini may read them.

    python -m scripts.seed_demo_user            # adds what is missing
    python -m scripts.seed_demo_user --reset    # deletes the notes and saved answers of the demo
                                                # user first

The password is DEMO_USER_PASSWORD in .env. Safe to run many times: notes that are still the same
keep their date and are not indexed again. Notes that somebody added stay, without --reset.
"""

import argparse
import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password, verify_password
from app.main import app, lifespan
from app.models import User
from app.models.note import ACCOUNT
from app.repositories.note_repository import NoteRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.library import read_sections
from app.services.note_service import NoteService, hash_text
from evals.notes import load_notes
from scripts.import_library import wait_until_indexed

EMAIL = "demo@notemind.app"
LEARNING_NOTES = Path(__file__).parent / "demo_notes"  # one file for each project
SHORTEST_PASSWORD = 8


def demo_notes(now: datetime) -> list[dict[str, object]]:
    """The made-up notes are from the last days, and the learning notes are older."""
    notes = [
        (f"made-up/{note.id}", note.title, note.text, now - timedelta(hours=7 * number))
        for number, note in enumerate(load_notes(), start=1)
    ]
    older = now - timedelta(days=30)
    for file in sorted(LEARNING_NOTES.glob("*.md")):
        seen: Counter[str] = Counter()
        for section in read_sections(file.read_text(encoding="utf-8")):
            seen[section.title] += 1  # the same heading can come twice in one file
            name = f"{file.stem}/{section.title}/{seen[section.title]}"
            older -= timedelta(hours=1)
            notes.append((name, section.title, section.content, older))
    return [
        {
            "device_id": ACCOUNT,
            # The same id every time, and a UUID as from a phone.
            "local_id": str(uuid5(NAMESPACE_URL, f"notemind-demo/{name}")),
            "title": title,
            "content": content,
            "content_hash": hash_text(title, content),
            "created_at": written,
            "updated_at": written,
        }
        for name, title, content, written in notes
    ]


async def get_demo_user(db: AsyncSession, password: str) -> User:
    user = await UserRepository(db).get_by_email(EMAIL)
    if user is None:
        user = User(name="Demo", email=EMAIL, password_hash=await hash_password(password))
        await UserRepository(db).add(user)
        await db.commit()
    elif not await verify_password(password, user.password_hash):
        await AuthService(db).set_password(EMAIL, password)  # ends the logins of the demo user
    return user


async def seed(db: AsyncSession, password: str, *, reset: bool = False) -> tuple[UUID, int]:
    """The id of the demo user, and how many notes were added or put right."""
    user = await get_demo_user(db, password)
    service = NoteService(db, user.id, on_new_notes=lambda: None)
    if reset:
        await service.delete_all()
    if not user.ask_my_notes:
        await service.ask_my_notes(user, on=True)
    there = {note.local_id: note.content_hash for note in await NoteRepository(db).get_all(user.id)}
    changed = [
        {**note, "user_id": user.id}
        for note in demo_notes(datetime.now(UTC))
        if there.get(str(note["local_id"])) != note["content_hash"]
    ]
    if changed:
        await NoteRepository(db).save(changed)
        await db.commit()
    return user.id, len(changed)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="delete the demo user's notes first")
    reset = parser.parse_args().reset
    secret = settings.demo_user_password
    password = secret.get_secret_value() if secret else ""
    if len(password) < SHORTEST_PASSWORD:
        parser.exit(1, "Set DEMO_USER_PASSWORD (at least 8 characters) in .env first.\n")

    async with lifespan(app):
        async with SessionLocal() as db:
            user_id, changed = await seed(db, password, reset=reset)
        print(f"{changed} notes added or put right")
        if app.state.indexer is None:
            print("Not indexed, because there is no GEMINI_API_KEY.")
        else:
            app.state.indexer.wake()
            await wait_until_indexed(ACCOUNT, user_id)
    print(f"Done. Log in as {EMAIL} with DEMO_USER_PASSWORD.")


if __name__ == "__main__":
    asyncio.run(main())
