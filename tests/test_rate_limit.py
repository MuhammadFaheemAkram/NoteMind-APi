from uuid import UUID

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import TooManyRequestsError
from app.main import app
from app.services.daily_budget import DailyUserLimit
from app.services.rate_limit import RateLimit
from tests.ai.test_ask import FakeAi
from tests.conftest import add_user, bearer

BILAL = UUID("b1b1b1b1-1111-4222-8333-444444444444")

NOTE = {"tool": "summary", "content": "My note"}


def test_only_so_many_in_any_minute() -> None:
    now = 100.0
    limit = RateLimit(2, now=lambda: now)
    limit.check()
    now = 130.5
    limit.check()

    for _ in range(3):  # a refused one doesn't make the wait longer
        with pytest.raises(TooManyRequestsError) as error:
            limit.check()
        assert error.value.headers == {"Retry-After": "30"}

    now = 160.0  # the first one is a minute ago
    limit.check()
    with pytest.raises(TooManyRequestsError):
        limit.check()


async def test_the_ai_endpoints_share_one_limit(client: AsyncClient, auth: dict[str, str]) -> None:
    app.state.ai, app.state.rate_limit = FakeAi(), RateLimit(1)

    without_token = await client.post("/api/v1/ai/stream", json=NOTE)
    first = await client.post("/api/v1/ai/stream", headers=auth, json=NOTE)
    second = await client.post("/api/v1/ai/tasks", headers=auth, json={"content": "x"})

    assert (without_token.status_code, first.status_code) == (401, 200)
    assert (second.status_code, second.json()["code"]) == (429, "TOO_MANY_REQUESTS")
    assert 0 < int(second.headers["Retry-After"]) <= 60


async def test_one_user_cannot_use_up_the_day_of_the_others(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    await add_user(db, BILAL, "bilal@example.com")
    app.state.ai, app.state.user_limit = FakeAi(), DailyUserLimit(1)
    app.state.rate_limit = RateLimit(2)

    first = await client.post("/api/v1/ai/stream", headers=auth, json=NOTE)
    refused = [await client.post("/api/v1/ai/stream", headers=auth, json=NOTE) for _ in range(3)]
    other = await client.post("/api/v1/ai/stream", headers=bearer(BILAL), json=NOTE)

    assert (first.status_code, other.status_code) == (200, 200)  # the refused ones took no place
    for response in refused:
        assert (response.status_code, response.json()["code"]) == (429, "DAILY_LIMIT_REACHED")
        assert int(response.headers["Retry-After"]) > 0
