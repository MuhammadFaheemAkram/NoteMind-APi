import pytest
from httpx2 import AsyncClient

from app.core.exceptions import TooManyRequestsError
from app.main import app
from app.services.rate_limit import RateLimit
from tests.ai.test_ask import FakeAi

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
