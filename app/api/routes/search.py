from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import Budget, Db
from app.schemas.errors import ErrorResponse
from app.schemas.notes import DeviceId
from app.schemas.search import SearchResponse, SearchResult, SearchText
from app.services.library import LIBRARY
from app.services.search_service import SearchService

router = APIRouter(
    prefix="/search",
    tags=["Search"],
    responses={503: {"model": ErrorResponse, "description": "No database (`UNAVAILABLE`)."}},
)


@router.get("")
async def search(
    request: Request,
    db: Db,
    budget: Budget,
    device_id: Annotated[DeviceId, Query()],
    q: Annotated[SearchText, Query(description="A question, or a few words.")],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> SearchResponse:
    """
    Search the notes of this phone and the learning notes, by meaning and in any language.
    Without the AI it still works, by words. A note that was just uploaded needs some seconds.
    """
    service = SearchService(db, request.app.state.embedder, budget)
    found_by, hits = await service.search(q, device_ids=[str(device_id), LIBRARY], limit=limit)
    return SearchResponse(found_by=found_by, results=[SearchResult.of(hit) for hit in hits])
