from httpx2 import AsyncClient


async def test_health_needs_no_token(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
