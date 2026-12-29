"""A second call when the first one hangs."""

import asyncio

import pytest

from app.services.second_try import with_second_try


class Calls:
    """Each call waits and then answers, or fails with an error."""

    def __init__(self, *plan: tuple[float, str | Exception]) -> None:
        self.plan = plan
        self.started = 0
        self.stopped: list[int] = []

    async def __call__(self) -> str:
        number, self.started = self.started, self.started + 1
        seconds, result = self.plan[number]
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            self.stopped.append(number)
            raise
        if isinstance(result, Exception):
            raise result
        return result


async def test_a_quick_call_is_the_only_one() -> None:
    calls = Calls((0, "first"))

    assert await with_second_try(calls, after=0.05) == "first"
    assert calls.started == 1


async def test_when_the_first_hangs_the_second_wins_and_the_first_is_stopped() -> None:
    calls = Calls((60, "first"), (0, "second"))

    assert await with_second_try(calls, after=0.01) == "second"
    assert calls.stopped == [0]


async def test_the_first_can_still_win() -> None:
    calls = Calls((0.03, "first"), (60, "second"))

    assert await with_second_try(calls, after=0.01) == "first"
    assert calls.stopped == [1]


async def test_an_early_failure_is_not_repeated() -> None:
    calls = Calls((0, ValueError("busy")))

    with pytest.raises(ValueError, match="busy"):
        await with_second_try(calls, after=0.05)
    assert calls.started == 1


async def test_one_failure_does_not_stop_the_other_call() -> None:
    calls = Calls((0.05, "first"), (0, ValueError("busy")))

    assert await with_second_try(calls, after=0.01) == "first"


async def test_when_both_fail_it_fails() -> None:
    calls = Calls((0.03, ValueError("first")), (0, ValueError("second")))

    with pytest.raises(ValueError, match="first"):
        await with_second_try(calls, after=0.01)


async def test_when_the_caller_leaves_both_are_stopped() -> None:
    calls = Calls((60, "first"), (60, "second"))

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05):
            await with_second_try(calls, after=0.01)
    assert sorted(calls.stopped) == [0, 1]
