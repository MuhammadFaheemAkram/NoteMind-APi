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
