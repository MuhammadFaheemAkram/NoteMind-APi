from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.ai.speech import Recording, Transcriber
from app.api.deps import Ai
from app.api.routes.ai import NO_AI
from app.core.exceptions import RecordingTooLargeError, UnsupportedRecordingError
from app.schemas.errors import ErrorResponse
from app.schemas.voice import MAX_RECORDING_BYTES, RECORDING_TYPES, VoiceNote
from app.services.voice_service import write_down

router = APIRouter(prefix="/voice", tags=["AI"])


async def read_recording(request: Request) -> Recording:
    """The file is the whole body, so there is no form to take apart."""
    name = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if name not in RECORDING_TYPES:
        raise UnsupportedRecordingError("This kind of recording is not supported.")
    audio = bytearray()
    async for piece in request.stream():  # stops at the limit, also when the size is not sent
        audio += piece
        if len(audio) > MAX_RECORDING_BYTES:
            raise RecordingTooLargeError("This recording is too long.")
    return Recording(bytes(audio), RECORDING_TYPES[name])


async def get_speech(request: Request, ai: Ai) -> Transcriber:
    """Asks for the AI first: without a key there is neither."""
    return request.app.state.speech


@router.post(
    "",
    responses={
        413: {
            "model": ErrorResponse,
            "description": "More than 1,000,000 bytes (`RECORDING_TOO_LARGE`).",
        },
        415: {
            "model": ErrorResponse,
            "description": "Not a recording we can read (`UNSUPPORTED_RECORDING`).",
        },
        422: {"model": ErrorResponse, "description": "Nobody speaks in it (`NO_SPEECH`)."},
        502: {
            "model": ErrorResponse,
            "description": "The AI failed: `AI_BUSY`, `AI_UNAVAILABLE` or `AI_BAD_ANSWER`.",
        },
        **NO_AI,
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                name: {"schema": {"type": "string", "format": "binary"}} for name in RECORDING_TYPES
            },
        }
    },
)
async def voice(
    # First, so that a wrong file doesn't cost one of the answers of today.
    recording: Annotated[Recording, Depends(read_recording)],
    ai: Ai,
    speech: Annotated[Transcriber, Depends(get_speech)],
) -> VoiceNote:
    """
    Turn a recording into a tidy note, with the original words next to it. Neither the recording
    nor the note is saved: show both to the user first.
    """
    return await write_down(speech, ai, recording)
