from httpx2 import AsyncClient


async def test_unknown_page(client: AsyncClient) -> None:
    response = await client.get("/nope")

    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"detail", "code", "requestId"}
    assert body["code"] == "NOT_FOUND"
    assert body["requestId"] == response.headers["X-Request-ID"]


async def test_wrong_method_says_what_is_allowed(client: AsyncClient) -> None:
    response = await client.post("/health")

    assert response.status_code == 405
    assert response.json()["code"] == "METHOD_NOT_ALLOWED"
    assert response.headers["Allow"] == "GET"


async def test_validation_error_never_repeats_the_input(
    probe_client: AsyncClient, auth: dict[str, str]
) -> None:
    response = await probe_client.get("/api/v1/number?value=my-private-note", headers=auth)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["errors"][0]["field"] == "value"
    assert body["errors"][0]["location"] == "query"
    assert "my-private-note" not in response.text


async def test_a_crash_tells_the_caller_nothing_internal(
    probe_client: AsyncClient, auth: dict[str, str]
) -> None:
    headers = {**auth, "X-Request-ID": "crash-1"}
    response = await probe_client.get("/api/v1/crash", headers=headers)

    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert response.json()["requestId"] == "crash-1"
    assert "secret detail" not in response.text
