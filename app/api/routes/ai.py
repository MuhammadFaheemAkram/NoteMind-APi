from fastapi import APIRouter

from app.api.deps import Ai
from app.core.sse import EventStreamResponse
from app.schemas.ai import StreamRequest, TasksRequest, TasksResponse
from app.schemas.errors import ErrorResponse
from app.services.ai_service import stream_tool, suggest_tasks

router = APIRouter(prefix="/ai", tags=["AI"])

EXAMPLE = 'data: {"delta": "Use "}\n\ndata: {"delta": "OTP."}\n\ndata: {"done": true}\n\n'


NO_AI = {
    429: {
        "model": ErrorResponse,
        "description": "Nothing left today "
        "(`DAILY_LIMIT_REACHED`), or too many in one minute (`TOO_MANY_REQUESTS`). `Retry-After` "
        "has the seconds to wait.",
    },
    503: {"model": ErrorResponse, "description": "No AI on this server (`AI_UNAVAILABLE`)."},
}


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
        **NO_AI,
    },
)
async def stream(request: StreamRequest, ai: Ai) -> EventStreamResponse:
    """
    Run one tool on one note, streamed. The answer starts at once and the model is called
    inside the stream, so leaving stops the model from the first moment.
    """
    return EventStreamResponse(stream_tool(ai, request))


@router.post(
    "/tasks",
    responses={
        502: {
            "model": ErrorResponse,
            "description": "The AI failed: `AI_BUSY`, `AI_UNAVAILABLE` or `AI_BAD_ANSWER`.",
        },
        **NO_AI,
    },
)
async def tasks(request: TasksRequest, ai: Ai) -> TasksResponse:
    """
    Suggest the tasks in one note. Each has a quote that is really in the note, and nothing is
    saved.
    """
    return TasksResponse(tasks=await suggest_tasks(ai, request))
