from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.ai.client import AiCall, CallEnd
from app.core.exceptions import DailyLimitError
from app.services.daily_budget import DailyBudget, DailyUserLimit


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 25, 23, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def call(cost: str | None, end: CallEnd = CallEnd.DONE) -> AiCall:
    return AiCall(
        purpose="summary",
        model="gemini-3.5-flash-lite",
        end=end,
        input_chars=2000,
        output_chars=200,
        input_tokens=None,
        output_tokens=None,
        cost_usd=None if cost is None else Decimal(cost),
        first_piece_ms=None,
        duration_ms=1,
    )


def test_stops_when_the_money_is_used_up() -> None:
    budget = DailyBudget(Decimal("0.02"), now=Clock())
    budget.add(call("0.01"))
    budget.check()
    budget.add(call("0.01"))

    with pytest.raises(DailyLimitError) as error:
        budget.check()

    assert error.value.headers == {"Retry-After": "3601"}


def test_a_new_day_starts_at_zero() -> None:
    clock = Clock()
    budget = DailyBudget(Decimal("0.01"), now=clock)
    budget.add(call("0.01"))
    clock.now += timedelta(hours=1)

    budget.check()

    assert budget.spent_usd == 0


def test_a_stopped_call_is_estimated() -> None:
    budget = DailyBudget(Decimal(1), now=Clock())
    budget.add(call(None, CallEnd.STOPPED))

    # 1001 tokens in at $0.30 and 101 out at $2.50, for a million
    assert budget.spent_usd == Decimal("0.0005528")


def test_zero_switches_the_ai_off() -> None:
    with pytest.raises(DailyLimitError):
        DailyBudget(Decimal(0), now=Clock()).check()


def test_each_user_has_an_own_day() -> None:
    clock = Clock()
    sara, bilal = uuid4(), uuid4()
    limit = DailyUserLimit(2, now=clock)
    limit.add(sara)
    limit.check(sara)
    limit.add(sara)

    with pytest.raises(DailyLimitError) as error:
        limit.check(sara)
    limit.check(bilal)
    assert error.value.headers == {"Retry-After": "3601"}

    clock.now += timedelta(hours=1)
    limit.check(sara)
