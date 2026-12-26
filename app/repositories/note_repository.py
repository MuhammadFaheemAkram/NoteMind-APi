from collections.abc import Collection
from datetime import datetime

from sqlalchemy import case, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Note


class NoteRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_versions(self, device_id: str) -> dict[str, datetime]:
        """The local id of every note, with the time of its last change."""
        rows = await self._db.execute(
            select(Note.local_id, Note.updated_at).where(Note.device_id == device_id)
        )
        return {local_id: updated_at for local_id, updated_at in rows}

    async def save(self, notes: list[dict[str, object]]) -> None:
        """
        Add or replace. When only the time has changed, `indexed_at` stays, so the note is not
        indexed again for nothing.
        """
        new = insert(Note).values(notes)
        same_text = Note.content_hash == new.excluded.content_hash
        await self._db.execute(
            new.on_conflict_do_update(
                index_elements=[Note.device_id, Note.local_id],
                set_={
                    "title": new.excluded.title,
                    "content": new.excluded.content,
                    "content_hash": new.excluded.content_hash,
                    "updated_at": new.excluded.updated_at,
                    "indexed_at": case((same_text, Note.indexed_at), else_=None),
                },
            )
        )

    async def delete(self, device_id: str, local_ids: Collection[str]) -> None:
        await self._db.execute(
            delete(Note).where(Note.device_id == device_id, Note.local_id.in_(local_ids))
        )

    async def delete_all(self, device_id: str) -> None:
        await self._db.execute(delete(Note).where(Note.device_id == device_id))
