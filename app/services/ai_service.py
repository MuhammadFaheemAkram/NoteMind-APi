"""Runs one tool on one note, and turns what happens into the events the apps expect."""

import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing

from app.ai.action_items import stream_action_items
from app.ai.ask import stream_answer
from app.ai.client import AiClient, AiError, AiProblem
from app.ai.improve_writing import stream_improved
from app.ai.key_points import stream_key_points
from app.ai.summary import stream_summary
from app.ai.tasks import Task, find_tasks
from app.core.exceptions import AiFailedError
from app.core.sse import Event
from app.schemas.ai import StreamRequest, TasksRequest

logger = logging.getLogger(__name__)

# What the apps see. A refused call is our mistake, such as a wrong key, so for the app the
# AI is just not available. The log has the real reason.
ERROR_CODES = {
    AiProblem.BUSY: "AI_BUSY",
    AiProblem.UNAVAILABLE: "AI_UNAVAILABLE",
    AiProblem.REFUSED: "AI_UNAVAILABLE",
    AiProblem.BAD_ANSWER: "AI_BAD_ANSWER",
}


def start_tool(ai: AiClient, request: StreamRequest) -> AsyncGenerator[str]:
    points = {} if request.max_points is None else {"max_points": request.max_points}
    match request.tool:
        case "summary":
            return stream_summary(ai, request.content, **points)
        case "action_items":
            return stream_action_items(ai, request.content)
        case "ask":
            return stream_answer(ai, request.content, request.question or "")
        case "improve_writing":
            return stream_improved(ai, request.content)
        case "key_points":
            return stream_key_points(ai, request.content, **points)


def stream_tool(ai: AiClient, request: StreamRequest) -> AsyncGenerator[Event]:
    return stream_events(request.tool, lambda: start_tool(ai, request))


async def stream_events(
    name: str, start: Callable[[], AsyncGenerator[str]]
) -> AsyncGenerator[Event]:
    """
    The status 200 is already sent, so a failure becomes an `error` event. Exactly one `done`
    or `error` ends the stream. When the caller has left, nothing more is sent.
    """
    try:
        async with aclosing(start()) as answer:
            async for piece in answer:
                yield {"delta": piece}
    except AiError as error:
        logger.warning("The %s failed: %s. %s", name, error.problem, error)
        yield {"error": ERROR_CODES[error.problem]}
    except Exception:
        logger.exception("The %s crashed", name)
        yield {"error": "INTERNAL_ERROR"}
    else:
        yield {"done": True}


async def suggest_tasks(ai: AiClient, request: TasksRequest) -> list[Task]:
    """Not streamed: a task can only be shown after its quote is checked."""
    try:
        found = await find_tasks(ai, request.content, written_on=request.written_on)
    except AiError as error:
        logger.warning("The tasks failed: %s. %s", error.problem, error)
        raise AiFailedError(ERROR_CODES[error.problem]) from error
    if found.dropped:
        logger.warning("Dropped %d of the suggested tasks: no real quote", found.dropped)
    return found.tasks
