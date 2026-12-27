from typing import Annotated, Self

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

from app.schemas.notes import DeviceId, without_nul
from app.services.library import LIBRARY
from app.services.search_service import FoundBy, Hit

SNIPPET_LENGTH = 200

SearchText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1_000),
    BeforeValidator(without_nul),  # the last one runs first
]


class SearchRequest(BaseModel):
    device_id: DeviceId | None = Field(
        default=None,
        description="Leave it out for the notes in the account. Only a phone that uploads its "
        "notes with `PUT /notes` sends its id.",
    )
    query: SearchText = Field(description="A question, or a few words.")
    limit: int = Field(default=5, ge=1, le=20)


class SearchResult(BaseModel):
    local_id: str
    title: str
    snippet: str = Field(description="The start of the part that fits best, on one line.")
    project: str | None = Field(
        description="Null for a note of the user. Otherwise a learning note of this project, "
        "which is only on the server."
    )

    @classmethod
    def of(cls, hit: Hit) -> Self:
        note = hit.note
        text = " ".join(hit.text.split())
        return cls(
            local_id=note.local_id,
            title=note.title,
            snippet=text if len(text) <= SNIPPET_LENGTH else text[:SNIPPET_LENGTH].rstrip() + "…",
            project=note.local_id.split(".")[0] if note.device_id == LIBRARY else None,
        )


class Source(SearchResult):
    n: int = Field(description="[1] in the answer is the source with n = 1.")

    @classmethod
    def numbered(cls, n: int, hit: Hit) -> Self:
        return cls(n=n, **SearchResult.of(hit).model_dump())


class SearchResponse(BaseModel):
    found_by: FoundBy = Field(
        description="`words` when the AI is not available: only notes with the same words."
    )
    results: list[SearchResult] = Field(
        description="The best one first. There is always a best "
        "one by meaning, even when no note has the answer."
    )
