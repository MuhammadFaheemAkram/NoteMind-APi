from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]


class StreamRequest(BaseModel):
    tool: Literal["summary", "action_items"]
    content: NoteText = Field(description="The text of the note.")
    max_points: int = Field(default=3, ge=1, le=10, description="The most lines in a summary.")
