from fastapi import APIRouter, Request

from app.ai.full_question import Turn
from app.api.deps import Ai, Budget, Db
from app.api.routes.ai import NO_AI
from app.core.sse import EventStreamResponse
from app.schemas.ai import AskRequest
from app.services.ask_service import AskService
from app.services.search_service import SearchService

router = APIRouter(prefix="/ask", tags=["Ask my notes"])

EXAMPLE = (
    'data: {"sources": [{"n": 1, "local_id": "7f3a", "title": "Client call", '
    '"snippet": "login ke liye OTP", "project": null}]}\n\n'
    'data: {"delta": "Login ke liye OTP "}\n\ndata: {"delta": "use hoga [1]."}\n\n'
    'data: {"done": true}\n\n'
)


@router.post(
    "",
    status_code=200,  # FastAPI can't read it from our own response class
    response_class=EventStreamResponse,
    responses={
        200: {
            "description": "First the notes that were found, then the answer as in `/ai/stream`. "
            "`[1]` in the answer is the source with `n` 1. A source without a number in the "
            "answer was not used.",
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
    body: AskRequest, request: Request, db: Db, budget: Budget, ai: Ai
) -> EventStreamResponse:
    """Ask a question across the notes of this phone and the learning notes."""
    search = SearchService(db, request.app.state.embedder, budget)
    history = [Turn(turn.question, turn.answer) for turn in body.history]
    events = await AskService(db, search, ai).ask(body.question, str(body.device_id), history)
    return EventStreamResponse(events)
