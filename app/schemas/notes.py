from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

MAX_NOTE_LENGTH = 100_000
MAX_NOTES_IN_ACCOUNT = 1_000  # they all come in one answer


def without_nul(text: str) -> str:
    return text.replace("\x00", "")  # PostgreSQL can't store it, and nobody can see it


Text = Annotated[str, AfterValidator(without_nul)]
LocalId = Annotated[
    str,
    Field(pattern=r"^[A-Za-z0-9._-]{1,64}$", description="The id of the note on the phone."),
]


class NoteToSave(BaseModel):
    title: Text = Field(max_length=1_000)
    content: Text = Field(max_length=MAX_NOTE_LENGTH)
    transcript: Text | None = Field(
        default=None,
        max_length=MAX_NOTE_LENGTH,
        description="Only for a spoken note: the words from `/voice`. Leaving it out changes "
        "nothing, and null deletes it.",
    )
    created_at: AwareDatetime
    updated_at: AwareDatetime


class SavedNote(NoteToSave):
    model_config = ConfigDict(from_attributes=True)

    local_id: str


class NotesResponse(BaseModel):
    notes: list[SavedNote] = Field(description="All of them, the newest first.")
