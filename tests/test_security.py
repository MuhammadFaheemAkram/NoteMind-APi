import pytest
from httpx2 import AsyncClient

from app.core.config import settings
from app.main import app


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer a.b.c"},
        {"Authorization": "Basic b25seS1mb3ItdGVzdHM="},
        {"Authorization": "Bearer påron".encode("latin-1")},
    ],
)
async def test_refuses_a_missing_or_wrong_token(
    probe_client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await probe_client.get("/api/v1/hello", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_accepts_the_right_token(probe_client: AsyncClient, auth: dict[str, str]) -> None:
    response = await probe_client.get("/api/v1/hello", headers=auth)

    assert response.status_code == 200


async def test_every_real_endpoint_needs_the_token(client: AsyncClient) -> None:
    """Only the way in has none."""
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith(settings.api_v1_prefix) or "/auth/" in path:
            continue
        for method in operations:
            response = await client.request(method, path)
            assert response.status_code == 401, f"{method} {path}"
