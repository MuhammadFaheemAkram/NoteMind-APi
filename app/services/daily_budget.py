"""
Stops new AI calls when today's money is used up.

Counts in memory, so it only works with one server process. After a restart it goes on with what
the database knows (call_log.py).
"""

from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from app.ai.client import AiCall, calculate_cost
from app.core.exceptions import DailyLimitError

# For calls without token counts, such as a stopped one. Real notes had 3 to 5 characters for
# each token, so 2 guesses too high. That is the safe side for a limit.
CHARS_PER_TOKEN = 2


def utc_now() -> datetime:
    return datetime.now(UTC)


class DailyBudget:
    def __init__(self, limit_usd: Decimal, now: Callable[[], datetime] = utc_now) -> None:
        self._limit_usd = limit_usd
        self._now = now
        self._day = now().date()
        self._spent_usd = Decimal(0)

    @property
    def spent_usd(self) -> Decimal:
        self._start_new_day()
        return self._spent_usd

    def add(self, call: AiCall) -> Decimal:
        """Count this call, and give back what it cost."""
        self._start_new_day()
        cost_usd = call.cost_usd if call.cost_usd is not None else _estimate(call)
        self._spent_usd += cost_usd
        return cost_usd

    def add_earlier(self, spent_usd: Decimal) -> None:
        """What was spent today before the server started."""
        self._start_new_day()
        self._spent_usd += spent_usd

    def check(self) -> None:
        """Raise DailyLimitError when nothing is left. A call that has started may finish."""
        if self.spent_usd >= self._limit_usd:
            raise DailyLimitError(retry_after_seconds=self._seconds_until_tomorrow())

    def _start_new_day(self) -> None:
        today = self._now().date()
        if today != self._day:
            self._day = today
            self._spent_usd = Decimal(0)

    def _seconds_until_tomorrow(self) -> int:
        now = self._now()
        midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=now.tzinfo)
        return int((midnight - now).total_seconds()) + 1


def _estimate(call: AiCall) -> Decimal:
    input_tokens = call.input_chars // CHARS_PER_TOKEN + 1
    output_tokens = call.output_chars // CHARS_PER_TOKEN + 1
    return calculate_cost(call.model, input_tokens, output_tokens) or Decimal(0)
