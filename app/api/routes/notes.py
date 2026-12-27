from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status

from app.api.deps import CurrentUser, Db
from app.schemas.errors import ErrorResponse
from app.schemas.notes import (
    DeviceId,
    LocalId,
    NotesResponse,
    NoteToSave,
    SyncRequest,
    SyncResponse,
    UploadRequest,
    UploadResponse,
)
from app.services.indexer import Indexer
from app.services.note_service import NoteService

router = APIRouter(
    prefix="/notes",
    tags=["Notes"],
    responses={503: {"model": ErrorResponse, "description": "No database (`UNAVAILABLE`)."}},
)


async def get_service(request: Request, user: CurrentUser, db: Db) -> NoteService:
    indexer: Indexer | None = request.app.state.indexer
    # Without an AI, notes are only stored. They are indexed when there is one.
    return NoteService(db, user.id, on_new_notes=indexer.wake if indexer else lambda: None)


Service = Annotated[NoteService, Depends(get_service)]


@router.get("")
async def get_all(service: Service) -> NotesResponse:
    """Every note that is saved in the account, in one answer. After a login."""
    return await service.get_all()


@router.put(
    "/{local_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        409: {"model": ErrorResponse, "description": "The account is full (`TOO_MANY_NOTES`)."}
    },
)
async def save(local_id: Annotated[LocalId, Path()], note: NoteToSave, service: Service) -> None:
    """Save a new note in the account, or replace one. Sending it twice is fine."""
    await service.save(local_id, note)


@router.delete("/{local_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(local_id: Annotated[LocalId, Path()], service: Service) -> None:
    """Delete a note from the account. It is also fine when it is already gone."""
    await service.delete(local_id)


@router.post("/sync")
async def sync(request: SyncRequest, service: Service) -> SyncResponse:
    """
    Step 1. Send the id and time of every note on the phone. Upload what comes back in
    `needed`. When that breaks half-way, just sync again.
    """
    return await service.sync(request)


@router.put("")
async def upload(request: UploadRequest, service: Service) -> UploadResponse:
    """Step 2. Add or replace these notes. Sending the same one twice is fine."""
    return UploadResponse(saved=await service.upload(request))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def forget(service: Service, device_id: Annotated[DeviceId | None, Query()] = None) -> None:
    """
    Delete all notes in the account, with the questions about them. With a `device_id`, only the
    copy of that phone, such as when sync is switched off.
    """
    await service.forget(device_id)
