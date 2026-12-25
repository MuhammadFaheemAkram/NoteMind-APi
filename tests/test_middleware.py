import json
import logging

import pytest
from httpx2 import AsyncClient

from app.core.logging import JsonFormatter


async def test_keeps_the_callers_request_id(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"X-Request-ID": "phone-42"})

    assert response.headers["X-Request-ID"] == "phone-42"


@pytest.mark.parametrize("unsafe", ["has space", "x" * 65, "a;b"])
async def test_replaces_an_unsafe_request_id(client: AsyncClient, unsafe: str) -> None:
    response = await client.get("/health", headers={"X-Request-ID": unsafe})

    assert response.headers["X-Request-ID"] != unsafe


async def test_private_answers_are_never_cached(
    client: AsyncClient, probe_client: AsyncClient, auth: dict[str, str]
) -> None:
    private = await probe_client.get("/api/v1/hello", headers=auth)
    public = await client.get("/health")

    assert private.headers["Cache-Control"] == "private, no-store"
    assert "Cache-Control" not in public.headers


async def test_logs_one_line_without_the_query_or_token(
    probe_client: AsyncClient, auth: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.requests"):
        await probe_client.get("/api/v1/number?value=77", headers=auth)

    lines = [record.getMessage() for record in caplog.records if record.name == "app.requests"]
    assert len(lines) == 1
    assert lines[0].startswith("GET /api/v1/number 200 ")
    assert "value=" not in lines[0]
    assert auth["Authorization"] not in caplog.text


def test_json_log_keeps_the_extra_fields() -> None:
    record = logging.makeLogRecord({"msg": "done", "levelname": "INFO", "input_tokens": 12})

    entry = json.loads(JsonFormatter().format(record))

    assert entry["message"] == "done"
    assert entry["input_tokens"] == 12
