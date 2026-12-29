"""For a call that is usually quick and sometimes hangs: ask again, and take what comes first."""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any


async def with_second_try[T](call: Callable[[], Coroutine[Any, Any, T]], *, after: float) -> T:
    """
    Starts the same call again when the first one is still silent after some seconds. The first
    good result wins, and the other call is stopped. A call that fails early is not repeated.
    """
    calls = {asyncio.create_task(call())}
    try:
        done, waiting = await asyncio.wait(calls, timeout=after)
        if not done:
            calls.add(asyncio.create_task(call()))
            waiting = calls
        while waiting and not any(_is_good(one) for one in done):
            done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
        best = next((one for one in done if _is_good(one)), None) or next(iter(done))
        return best.result()  # raises, when no call was good
    finally:
        for one in calls:
            one.cancel()
        await asyncio.gather(*calls, return_exceptions=True)


def _is_good(call: asyncio.Task[Any]) -> bool:
    return not call.cancelled() and call.exception() is None
