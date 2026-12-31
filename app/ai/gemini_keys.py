"""
One or more Gemini keys, used one at a time.

When Google doesn't accept a key any more, because its free calls are used up or it is not valid,
the same call goes out again with the next key. The next calls stay on that key. After the last
one it starts again with the first, whose free calls may be back by then.
"""

import logging
from collections.abc import Awaitable, Callable

from google import genai
from google.genai import errors
from google.genai._interactions import APIError as InteractionError

logger = logging.getLogger(__name__)

# 401 and 403: not valid, expired or blocked. 402: no money left. 429: too many calls.
KEY_STATUS_CODES = {401, 402, 403, 429}

GeminiError = InteractionError | errors.APIError


class GeminiKeys:
    def __init__(self, clients: list[genai.Client]) -> None:
        if not clients:
            raise ValueError("GEMINI_API_KEY has no key in it")
        self._clients = clients
        self._current = 0

    async def call[T](self, send: Callable[[genai.Client], Awaitable[T]]) -> T:
        """
        Try each key at most once. Raises Google's own error.

        `send` runs again for the next key, so it must only start the call.
        """
        position = self._current
        failed: list[GeminiError] = []
        for _ in self._clients:
            try:
                return await send(self._clients[position])
            except (InteractionError, errors.APIError) as error:
                if not _is_about_the_key(error):
                    raise
                failed.append(error)
                position = self._leave(position, _status(error))
        # "Busy, try again" helps the user more than "a wrong key", and the soonest key counts.
        busy = [error for error in failed if _status(error) == 429]
        raise min(busy, key=_seconds_to_wait) if busy else failed[-1]

    def _leave(self, position: int, status: int | None) -> int:
        """The next key. Two calls can fail at the same time, and only the first one moves on."""
        following = (position + 1) % len(self._clients)
        if self._current == position:
            self._current = following
        if len(self._clients) > 1:  # the position is safe to log, the key is not
            logger.warning(
                "Gemini key %d of %d answered %s, next is key %d",
                position + 1,
                len(self._clients),
                status,
                following + 1,
            )
        return following

    async def aclose(self) -> None:
        for client in self._clients:
            await client.aio.aclose()


def split_keys(text: str) -> list[str]:
    """From GEMINI_API_KEY: one key, or more with commas between them."""
    keys = (key.strip() for key in text.split(","))
    return list(dict.fromkeys(key for key in keys if key))


def _status(error: GeminiError) -> int | None:
    return error.code if isinstance(error, errors.APIError) else error.status_code


def _is_about_the_key(error: GeminiError) -> bool:
    status = _status(error)
    # Some Google services answer 400 for a wrong key, and also for a wrong request.
    return status in KEY_STATUS_CODES or (status == 400 and "api key" in str(error).lower())


def _seconds_to_wait(error: GeminiError) -> float:
    headers = getattr(getattr(error, "response", None), "headers", None) or {}
    seconds = headers.get("retry-after") or ""
    return int(seconds) if seconds.isdigit() else float("inf")
