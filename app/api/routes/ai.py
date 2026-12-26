from fastapi import APIRouter

from app.api.deps import Ai
from app.core.sse import EventStreamResponse
from app.schemas.ai import StreamRequest
from app.schemas.errors import ErrorResponse
from app.services.ai_service import stream_tool

router = APIRouter(prefix="/ai", tags=["AI"])

EXAMPLE = 'data: {"delta": "Use "}\n\ndata: {"delta": "OTP."}\n\ndata: {"done": true}\n\n'


@router.post(
    "/stream",
    status_code=200,  # FastAPI can't read it from our own response class
    response_class=EventStreamResponse,
    responses={
        200: {
            "description": "Pieces of text, then one `done` or `error`. A stream that ends "
            "without either is broken. Only `done` means that there are no action items. "
            "Errors: `AI_BUSY`, `AI_UNAVAILABLE`, `AI_BAD_ANSWER`, "
            "`INTERNAL_ERROR`.",
            "content": {"text/event-stream": {"example": EXAMPLE}},
        },
        429: {"model": ErrorResponse, "description": "Nothing left today (`DAILY_LIMIT_REACHED`)."},
        503: {"model": ErrorResponse, "description": "No AI on this server (`AI_UNAVAILABLE`)."},
    },
)
async def stream(request: StreamRequest, ai: Ai) -> EventStreamResponse:
    """
    Run one tool on one note, streamed. The answer starts at once and the model is called
    inside the stream, so leaving stops the model from the first moment.
    """
    return EventStreamResponse(stream_tool(ai, request))
