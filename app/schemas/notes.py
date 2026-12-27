from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator

MAX_NOTES_IN_SYNC = 10_000  # only ids and times, so a long list is still small
MAX_NOTES_IN_UPLOAD = 50
MAX_NOTE_LENGTH = 100_000
MAX_NOTES_IN_ACCOUNT = 1_000  # they all come in one answer


def without_nul(text: str) -> str:
    return text.replace("\x00", "")  # PostgreSQL can't store it, and nobody can see it


Text = Annotated[str, AfterValidator(without_nul)]
# Not just any text: "library" is ours, and an app must not be able to replace it.
DeviceId = Annotated[UUID, Field(description="A random UUID, made at the first launch.")]
LocalId = Annotated[
    str,
    Field(pattern=r"^[A-Za-z0-9._-]{1,64}$", description="The id of the note on the phone."),
]


class NoteVersion(BaseModel):
    local_id: LocalId
    updated_at: AwareDatetime = Field(description="With a time zone, and the same each time.")


class NoteUpload(NoteVersion):
    title: Text = Field(max_length=1_000)
    content: Text = Field(max_length=MAX_NOTE_LENGTH)


class NoteToSave(BaseModel):
    title: Text = Field(max_length=1_000)
    content: Text = Field(max_length=MAX_NOTE_LENGTH)
    created_at: AwareDatetime
    updated_at: AwareDatetime


class SavedNote(NoteToSave):
    model_config = ConfigDict(from_attributes=True)

    local_id: str


class NotesResponse(BaseModel):
    notes: list[SavedNote] = Field(description="All of them, the newest first.")


def _check_ids(notes: list[NoteVersion]) -> None:
    if len({note.local_id for note in notes}) != len(notes):
        raise ValueError("A local_id is in the list twice")


class SyncRequest(BaseModel):
    device_id: DeviceId
    notes: list[NoteVersion] = Field(
        max_length=MAX_NOTES_IN_SYNC,
        description="ALL notes on the phone. The server deletes its copy of every other note.",
    )

    @model_validator(mode="after")
    def every_note_once(self) -> Self:
        _check_ids(self.notes)
        return self


class SyncResponse(BaseModel):
    needed: list[str] = Field(description="Upload these: they are new here, or have changed.")
    deleted: int = Field(description="Copies removed, because the phone doesn't have the note.")


class UploadRequest(BaseModel):
    device_id: DeviceId
    notes: list[NoteUpload] = Field(min_length=1, max_length=MAX_NOTES_IN_UPLOAD)

    @model_validator(mode="after")
    def every_note_once(self) -> Self:
        _check_ids(self.notes)
        return self


class UploadResponse(BaseModel):
    saved: int
