"""
The notes that are saved in an account. And, for a phone that keeps its own notes, a copy of them:
there the phone always wins.
"""

import hashlib
import logging
from collections.abc import Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import TooManyNotesError
from app.models import User
from app.models.note import ACCOUNT
from app.repositories.note_repository import NoteRepository
from app.repositories.question_repository import QuestionRepository
from app.schemas.notes import (
    MAX_NOTES_IN_ACCOUNT,
    NotesResponse,
    NoteToSave,
    SavedNote,
    SyncRequest,
    SyncResponse,
    UploadRequest,
)

logger = logging.getLogger(__name__)


class NoteService:
    def __init__(self, db: AsyncSession, user_id: UUID, on_new_notes: Callable[[], None]) -> None:
        self._db = db
        self._user_id = user_id
        self._on_new_notes = on_new_notes
        self._notes = NoteRepository(db)
        self._questions = QuestionRepository(db)

    async def get_all(self) -> NotesResponse:
        notes = await self._notes.get_all(self._user_id)
        return NotesResponse(notes=[SavedNote.model_validate(note) for note in notes])

    async def save(self, local_id: str, note: NoteToSave) -> None:
        """Add or replace. The last one wins."""
        if await self._notes.count_others(self._user_id, local_id) >= MAX_NOTES_IN_ACCOUNT:
            raise TooManyNotesError(f"An account can have {MAX_NOTES_IN_ACCOUNT:,} notes.")
        await self._notes.save(
            [
                {
                    "user_id": self._user_id,
                    "device_id": ACCOUNT,
                    "local_id": local_id,
                    "title": note.title,
                    "content": note.content,
                    "content_hash": hash_text(note.title, note.content),
                    "created_at": note.created_at,
                    "updated_at": note.updated_at,
                }
            ]
        )
        await self._db.commit()
        self._on_new_notes()

    async def delete(self, local_id: str) -> None:
        """A note that is already gone is fine: the answer to the first try may be lost."""
        deleted = await self._notes.delete(self._user_id, ACCOUNT, [local_id])
        await self._questions.delete_with_notes(deleted)
        await self._db.commit()

    async def ask_my_notes(self, user: User, on: bool) -> None:
        """Off: the notes stay, but the search and the saved answers forget them."""
        user.ask_my_notes = on
        self._db.add(user)
        if not on:
            await self._questions.delete_all(self._user_id, ACCOUNT)
            await self._notes.forget_index(self._user_id)
        await self._db.commit()
        self._on_new_notes()

    async def sync(self, request: SyncRequest) -> SyncResponse:
        """
        Compare the phone's list with ours. A different time is enough to ask for the note,
        older or newer: a restored backup can bring an older one.
        """
        device_id = str(request.device_id)
        ours = await self._notes.get_versions(self._user_id, device_id)
        theirs = {note.local_id: note.updated_at for note in request.notes}
        needed = [id for id, updated_at in theirs.items() if ours.get(id) != updated_at]
        gone = ours.keys() - theirs.keys()
        if gone:
            deleted = await self._notes.delete(self._user_id, device_id, gone)
            await self._questions.delete_with_notes(deleted)
            await self._db.commit()
        logger.info("Sync: %d notes, %d needed, %d deleted", len(theirs), len(needed), len(gone))
        return SyncResponse(needed=needed, deleted=len(gone))

    async def upload(self, request: UploadRequest) -> int:
        await self._notes.save(
            [
                {
                    "user_id": self._user_id,
                    "device_id": str(request.device_id),
                    "local_id": note.local_id,
                    "title": note.title,
                    "content": note.content,
                    "content_hash": hash_text(note.title, note.content),
                    "updated_at": note.updated_at,
                }
                for note in request.notes
            ]
        )
        await self._db.commit()
        self._on_new_notes()
        return len(request.notes)

    async def forget(self, device_id: UUID | None) -> None:
        """None is the account."""
        owner = ACCOUNT if device_id is None else str(device_id)
        await self._questions.delete_all(self._user_id, owner)
        await self._notes.delete_all(self._user_id, owner)
        await self._db.commit()


def hash_text(title: str, content: str) -> str:
    return hashlib.sha256(f"{title}\n{content}".encode()).hexdigest()
