from fastapi import APIRouter, Request

from app.api.deps import Budget, CurrentUser, Db
from app.models.note import ACCOUNT
from app.schemas.errors import ErrorResponse
from app.schemas.search import SearchRequest, SearchResponse, SearchResult
from app.services.library import LIBRARY
from app.services.search_service import SearchService

router = APIRouter(
    prefix="/search",
    tags=["Search"],
    responses={503: {"model": ErrorResponse, "description": "No database (`UNAVAILABLE`)."}},
)


@router.post("")
async def search(
    body: SearchRequest, request: Request, user: CurrentUser, db: Db, budget: Budget
) -> SearchResponse:
    """
    Search the notes in the account and the learning notes, by meaning and in any language.
    Without the AI it still works, by words. A note that was just uploaded needs some seconds.
    Not a GET, because then the question would be in the address, and in the log of a proxy.
    """
    service = SearchService(db, request.app.state.embedder, budget)
    found_by, hits = await service.search(
        body.query,
        device_ids=[str(body.device_id or ACCOUNT), LIBRARY],
        limit=body.limit,
        user_id=user.id,
    )
    return SearchResponse(found_by=found_by, results=[SearchResult.of(hit) for hit in hits])
