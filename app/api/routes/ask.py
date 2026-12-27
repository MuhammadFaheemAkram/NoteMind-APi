from uuid import UUID

from fastapi import APIRouter, Request, status

from app.ai.full_question import Turn
from app.api.deps import Ai, Budget, CurrentUser, Db
from app.api.routes.ai import NO_AI
from app.core.sse import EventStreamResponse
from app.models.note import ACCOUNT
from app.schemas.ai import AskRequest, RatingRequest
from app.schemas.errors import ErrorResponse
from app.services.ask_service import AskService
from app.services.question_service import QuestionService
from app.services.search_service import SearchService

router = APIRouter(prefix="/ask", tags=["Ask my notes"])

EXAMPLE = (
    'data: {"sources": [{"n": 1, "local_id": "7f3a", "title": "Client call", '
    '"snippet": "login ke liye OTP", "project": null}]}\n\n'
    'data: {"delta": "Login ke liye OTP "}\n\ndata: {"delta": "use hoga [1]."}\n\n'
    'data: {"done": true, "id": "0b6f1c1e-7d0c-4a52-9a53-5d1f0c1f2a77"}\n\n'
)


@router.post(
    "",
    status_code=200,  # FastAPI can't read it from our own response class
    response_class=EventStreamResponse,
    responses={
        200: {
            "description": "First the notes that were found, then the answer as in `/ai/stream`. "
            "`[1]` in the answer is the source with `n` 1. A source without a number in the "
            "answer was not used. With the `id` in `done`, the answer can be rated. It is null "
            "when the answer could not be saved.",
            "content": {"text/event-stream": {"example": EXAMPLE}},
        },
        429: NO_AI[429],
        503: {
            "model": NO_AI[503]["model"],
            "description": "No AI on this server (`AI_UNAVAILABLE`), or no database "
            "(`UNAVAILABLE`).",
        },
    },
)
async def ask(
    body: AskRequest, request: Request, user: CurrentUser, db: Db, budget: Budget, ai: Ai
) -> EventStreamResponse:
    """Ask a question across the notes in the account and the learning notes."""
    search = SearchService(db, request.app.state.embedder, budget)
    history = [Turn(turn.question, turn.answer) for turn in body.history]
    events = await AskService(db, search, ai).ask(
        body.question, str(body.device_id or ACCOUNT), history, user_id=user.id
    )
    return EventStreamResponse(events)


@router.post(
    "/{id}/rating",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"model": ErrorResponse, "description": "No such answer, or it was deleted."},
        503: {"model": ErrorResponse, "description": "No database (`UNAVAILABLE`)."},
    },
)
async def rate(id: UUID, body: RatingRequest, user: CurrentUser, db: Db) -> None:
    """Thumbs up or down for an answer. The last one counts."""
    await QuestionService(db).rate(user.id, id, body.rating)
