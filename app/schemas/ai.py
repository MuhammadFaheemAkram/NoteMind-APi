from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.schemas.notes import DeviceId, without_nul

NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]

Question = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    BeforeValidator(without_nul),  # the last one runs first
]


class StreamRequest(BaseModel):
    tool: Literal["summary", "action_items", "ask", "improve_writing", "key_points"]
    content: NoteText = Field(description="The text of the note.")
    max_points: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="The most lines in a `summary` (3 if not given) or `key_points` (5).",
    )
    question: Question | None = Field(default=None, description="Only for `ask`, which needs it.")

    @model_validator(mode="after")
    def ask_needs_a_question(self) -> Self:
        if self.tool == "ask" and self.question is None:
            raise ValueError("The tool ask needs a question")
        return self


MOST_TURNS = 3  # enough to understand a follow-up


class TurnIn(BaseModel):
    question: Question
    # Longer than any answer of ours, so sending one back always works.
    answer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]


class AskRequest(BaseModel):
    device_id: DeviceId | None = Field(
        default=None,
        description="Leave it out for the notes in the account. Only a phone that uploads its "
        "notes with `PUT /notes` sends its id.",
    )
    question: Question
    history: list[TurnIn] = Field(
        default=[],
        max_length=MOST_TURNS,
        description="The last questions and answers on the screen, the oldest first, so that "
        "`Aur online?` can be understood. Empty for a new conversation.",
    )


class RatingRequest(BaseModel):
    rating: Literal["up", "down"] | None = Field(description="Null takes the thumb back.")


class TasksRequest(BaseModel):
    content: NoteText = Field(description="The text of the note.")
    written_on: date = Field(
        description="The day the note was written, where the phone is. `kal` counts from here."
    )


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    quote: str = Field(
        description="The words in the note, exactly as they stand there. The next time it can be "
        "a little shorter or longer, so match an old task by overlap and not by equal text."
    )
    due_text: str | None = Field(description="When, in the words of the note: `Friday tak`.")
    due_date: date | None = Field(description="Only when the note names one exact day.")


class TasksResponse(BaseModel):
    tasks: list[TaskOut] = Field(description="In the order of the note. Empty: nothing to do.")
