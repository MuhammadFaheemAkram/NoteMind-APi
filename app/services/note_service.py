"""Keeps the copy of the notes the same as on the phone. The phone always wins."""

import hashlib
import logging
from collections.abc import Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.note_repository import NoteRepository
from app.repositories.question_repository import QuestionRepository
from app.schemas.notes import SyncRequest, SyncResponse, UploadRequest

logger = logging.getLogger(__name__)


class NoteService:
    def __init__(self, db: AsyncSession, user_id: UUID, on_new_notes: Callable[[], None]) -> None:
        self._db = db
        self._user_id = user_id
        self._on_new_notes = on_new_notes
        self._notes = NoteRepository(db)
        self._questions = QuestionRepository(db)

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

    async def forget(self, device_id: UUID) -> None:
        await self._questions.delete_all(self._user_id, str(device_id))
        await self._notes.delete_all(self._user_id, str(device_id))
        await self._db.commit()


def hash_text(title: str, content: str) -> str:
    return hashlib.sha256(f"{title}\n{content}".encode()).hexdigest()
