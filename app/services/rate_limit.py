"""
Stops an app that asks the AI again and again, such as a loop by mistake. Counts in memory for all
phones together, like the daily limit, so it only works with one server process.
"""

import math
import time
from collections import deque
from collections.abc import Callable

from app.core.exceptions import TooManyRequestsError

WINDOW_SECONDS = 60


class RateLimit:
    def __init__(self, per_minute: int, now: Callable[[], float] = time.monotonic) -> None:
        self._per_minute = per_minute
        self._now = now
        self._times: deque[float] = deque()

    def check(self) -> None:
        """Count this request, or raise TooManyRequestsError. A refused one doesn't count."""
        now = self._now()
        while self._times and self._times[0] <= now - WINDOW_SECONDS:
            self._times.popleft()
        if len(self._times) >= self._per_minute:
            wait = self._times[0] + WINDOW_SECONDS - now
            raise TooManyRequestsError(retry_after_seconds=math.ceil(wait))
        self._times.append(now)

    @property
    def is_empty(self) -> bool:
        return not self._times or self._times[-1] <= self._now() - WINDOW_SECONDS


class LoginLimit:
    """
    Against guessing passwords: a limit for each email, and a higher one for each address, because
    a whole family can be behind one.
    """

    def __init__(
        self, per_email: int, per_address: int, now: Callable[[], float] = time.monotonic
    ) -> None:
        self._now = now
        self._per_minute = {"email": per_email, "address": per_address}
        self._limits: dict[tuple[str, str], RateLimit] = {}

    def check_email(self, email: str) -> None:
        self._check("email", email)

    def check_address(self, address: str) -> None:
        self._check("address", address)

    def _check(self, kind: str, value: str) -> None:
        for key in [key for key, limit in self._limits.items() if limit.is_empty]:
            del self._limits[key]
        limit = self._limits.setdefault(
            (kind, value), RateLimit(self._per_minute[kind], now=self._now)
        )
        try:
            limit.check()
        except TooManyRequestsError as error:
            raise TooManyRequestsError(
                error.retry_after_seconds, "Too many tries. Please wait a moment."
            ) from None
