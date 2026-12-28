"""
Stops new AI calls when today's money is used up, or when one user has asked enough for today.

Counts in memory, so it only works with one server process. After a restart the money goes on with
what the database knows (call_log.py), and the users start at zero.
"""

from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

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
            raise DailyLimitError(retry_after_seconds=seconds_until_tomorrow(self._now()))

    def _start_new_day(self) -> None:
        today = self._now().date()
        if today != self._day:
            self._day = today
            self._spent_usd = Decimal(0)


class DailyUserLimit:
    """How often each user has asked the AI today. An answer from all notes counts as one."""

    def __init__(self, per_user: int, now: Callable[[], datetime] = utc_now) -> None:
        self._per_user = per_user
        self._now = now
        self._day = now().date()
        self._asked: Counter[UUID] = Counter()

    def check(self, user_id: UUID) -> None:
        self._start_new_day()
        if self._asked[user_id] >= self._per_user:
            raise DailyLimitError(
                seconds_until_tomorrow(self._now()), "You have used all your AI answers for today."
            )

    def add(self, user_id: UUID) -> None:
        self._start_new_day()
        self._asked[user_id] += 1

    def _start_new_day(self) -> None:
        today = self._now().date()
        if today != self._day:
            self._day = today
            self._asked.clear()


def seconds_until_tomorrow(now: datetime) -> int:
    midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=now.tzinfo)
    return int((midnight - now).total_seconds()) + 1


def _estimate(call: AiCall) -> Decimal:
    input_tokens = call.input_chars // CHARS_PER_TOKEN + 1
    output_tokens = call.output_chars // CHARS_PER_TOKEN + 1
    return calculate_cost(call.model, input_tokens, output_tokens) or Decimal(0)
