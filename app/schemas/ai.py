from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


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
