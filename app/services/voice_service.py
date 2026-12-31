"""One recording in, a tidy note and the original words out. Nothing is saved."""

import asyncio
import logging

from app.ai.client import AiClient, AiError, AiProblem
from app.ai.speech import Recording, Transcriber
from app.ai.tidy_note import TidyNote, tidy_up
from app.core.exceptions import AiFailedError, NoSpeechError
from app.schemas.voice import VoiceNote
from app.services.ai_service import ERROR_CODES
from app.services.second_try import with_second_try

logger = logging.getLogger(__name__)

LONGEST_SECONDS = 60  # for both calls together: after that, the app offers "Try again"
# The tidy note usually takes 1 to 2 seconds, but some calls hang for more than 30.
SECOND_TRY = 4


async def write_down(speech: Transcriber, ai: AiClient, recording: Recording) -> VoiceNote:
    try:
        async with asyncio.timeout(LONGEST_SECONDS):
            spoken = await speech.transcribe(recording)
            if not any(c.isalnum() for c in spoken):
                raise NoSpeechError("There was nothing to hear in this recording.")
            note = await with_second_try(lambda: tidy_or_again(ai, spoken), after=SECOND_TRY)
    except AiError as error:
        logger.warning("The voice note failed: %s. %s", error.problem, error)
        raise AiFailedError(ERROR_CODES[error.problem]) from error
    except TimeoutError as error:
        logger.warning("The voice note took more than %d seconds", LONGEST_SECONDS)
        raise AiFailedError("AI_UNAVAILABLE") from error
    logger.info("A voice note: %d bytes, %d letters", len(recording.audio), len(spoken))
    return VoiceNote(title=note.title, content=note.text, transcript=spoken)


async def tidy_or_again(ai: AiClient, spoken: str) -> TidyNote:
    """Google breaks off about 1 call in 15 half-way. Nobody has seen any text yet, so ask again."""
    try:
        return await tidy_up(ai, spoken)
    except AiError as error:
        if error.problem != AiProblem.UNAVAILABLE:
            raise
        logger.info("The tidy note broke off, asking once more. %s", error)
        return await tidy_up(ai, spoken)
