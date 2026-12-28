"""Sign up, log in, stay logged in, log out, and delete the account."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx2 import AsyncClient, Response
from pydantic import SecretStr
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token
from app.main import app
from app.models import Base, RefreshToken, User
from app.services.auth_service import AuthService
from app.services.rate_limit import LoginLimit
from tests.conftest import USER_ID, bearer

AUTH, ME = "/api/v1/auth", "/api/v1/me"
ALI = {"name": "Ali", "email": "ali@example.com", "password": "a-long-secret"}


async def register(client: AsyncClient, **change: object) -> Response:
    return await client.post(f"{AUTH}/register", json={**ALI, **change})


async def login(
    client: AsyncClient, email: str = ALI["email"], password: str = ALI["password"]
) -> Response:
    return await client.post(f"{AUTH}/login", json={"email": email, "password": password})


async def refresh(client: AsyncClient, token: str) -> Response:
    return await client.post(f"{AUTH}/refresh", json={"refresh_token": token})


async def who(client: AsyncClient, session: dict) -> Response:
    return await client.get(ME, headers={"Authorization": f"Bearer {session['access_token']}"})


async def test_a_new_account_is_logged_in(client: AsyncClient, db: AsyncSession) -> None:
    response = await register(client, name=" Ali ", email=" Ali@Example.com ")

    assert response.status_code == 201
    session = response.json()
    assert (session["expires_in"], session["refresh_expires_in"]) == (3_600, 30 * 86_400)
    assert {**session["user"], "id": ""} == {
        "id": "",
        "name": "Ali",
        "email": "ali@example.com",
        "ask_my_notes": False,
    }
    assert (await who(client, session)).json() == session["user"]


async def test_the_database_has_no_password_and_no_token(
    client: AsyncClient, db: AsyncSession
) -> None:
    session = (await register(client)).json()

    user = await db.scalar(select(User).where(User.email == ALI["email"]))
    token = await db.scalar(select(RefreshToken))

    assert user is not None and user.password_hash.startswith("$argon2id$")
    assert token is not None and token.token_hash != session["refresh_token"]


async def test_one_account_for_each_email(client: AsyncClient, db: AsyncSession) -> None:
    both = await asyncio.gather(register(client), register(client, email="ALI@example.com"))
    later = await register(client)

    assert sorted(response.status_code for response in both) == [201, 409]
    assert (later.status_code, later.json()["code"]) == (409, "EMAIL_TAKEN")


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"name": "x" * 51},
        {"email": "ali"},
        {"password": "7 chars"},
        {"password": "x" * 129},
        {"password": None},
    ],
)
async def test_bad_sign_ups(client: AsyncClient, db: AsyncSession, change: dict) -> None:
    response = await register(client, **change)

    assert response.status_code == 422
    assert [error["field"] for error in response.json()["errors"]] == list(change)
    assert "a-long-secret" not in response.text


async def test_login(client: AsyncClient, db: AsyncSession) -> None:
    await register(client)

    right = await login(client, email="ALI@example.com")
    wrong = await login(client, password="a-long-secreT")
    nobody = await login(client, email="nobody@example.com")

    assert right.status_code == 200
    assert (await who(client, right.json())).status_code == 200
    assert (wrong.status_code, wrong.json()["code"]) == (401, "UNAUTHORIZED")
    # The same words, so nobody learns who has an account.
    assert (nobody.status_code, nobody.json()["detail"]) == (401, wrong.json()["detail"])


async def test_a_refresh_token_works_once(client: AsyncClient, db: AsyncSession) -> None:
    first = (await register(client)).json()
    other_phone = (await login(client)).json()

    second = await refresh(client, first["refresh_token"])
    assert second.status_code == 200
    assert (await who(client, second.json())).status_code == 200

    # Somebody has copied the first one. We can't know who is who, so this login ends.
    assert (await refresh(client, first["refresh_token"])).status_code == 401
    assert (await refresh(client, second.json()["refresh_token"])).status_code == 401
    assert (await refresh(client, other_phone["refresh_token"])).status_code == 200


async def test_two_refreshes_at_the_same_moment(client: AsyncClient, db: AsyncSession) -> None:
    token = (await register(client)).json()["refresh_token"]

    both = await asyncio.gather(refresh(client, token), refresh(client, token))

    assert sorted(response.status_code for response in both) == [200, 401]


async def test_old_and_unknown_refresh_tokens(client: AsyncClient, db: AsyncSession) -> None:
    token = (await register(client)).json()["refresh_token"]
    await db.execute(update(RefreshToken).values(expires_at=datetime.now(UTC)))
    await db.commit()

    assert (await refresh(client, token)).status_code == 401
    assert (await refresh(client, "never seen")).status_code == 401
    await login(client)  # cleans up
    assert await db.scalar(select(func.count()).select_from(RefreshToken)) == 1


async def test_logout_ends_only_this_login(client: AsyncClient, db: AsyncSession) -> None:
    here = (await register(client)).json()
    there = (await login(client)).json()

    for _ in range(2):  # the second time there is nothing to end
        body = {"refresh_token": here["refresh_token"]}
        assert (await client.post(f"{AUTH}/logout", json=body)).status_code == 204

    assert (await refresh(client, here["refresh_token"])).status_code == 401
    assert (await refresh(client, there["refresh_token"])).status_code == 200


async def test_access_tokens_that_are_not_good(client: AsyncClient, db: AsyncSession) -> None:
    claims = {"sub": str(USER_ID), "iat": datetime.now(UTC)}
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    bad = [
        create_access_token(USER_ID, now=datetime.now(UTC) - timedelta(minutes=61)),
        jwt.encode({**claims, "exp": tomorrow}, "somebody else's key " * 3),
        jwt.encode({**claims, "exp": tomorrow}, None, algorithm="none"),
        jwt.encode(claims, settings.jwt_secret_key.get_secret_value()),
        jwt.encode(
            {**claims, "exp": tomorrow, "sub": "7"}, settings.jwt_secret_key.get_secret_value()
        ),
    ]

    for token in bad:
        response = await client.get(ME, headers={"Authorization": f"Bearer {token}"})
        assert (response.status_code, response.json()["code"]) == (401, "UNAUTHORIZED")


async def test_guessing_is_slowed_down(client: AsyncClient, db: AsyncSession) -> None:
    app.state.login_limit = LoginLimit(per_email=2, per_address=4)
    await register(client)

    codes = [(await login(client, password="guess")).status_code for _ in range(3)]
    other = [(await login(client, email=f"{i}@example.com")).status_code for i in range(2)]

    assert codes == [401, 401, 429]  # the third one is not even checked
    assert other == [429, 429]  # the address has used up its four


NEW_YEAR = "2027-01-01T00:00:00Z"


async def test_delete_my_account(client: AsyncClient, db: AsyncSession) -> None:
    session = (await register(client)).json()
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    await client.put(
        "/api/v1/notes/1",
        headers=headers,
        json={"title": "", "content": "x", "created_at": NEW_YEAR, "updated_at": NEW_YEAR},
    )

    wrong = await client.post(f"{ME}/delete", headers=headers, json={"password": "guess"})
    assert (wrong.status_code, wrong.json()["code"]) == (422, "WRONG_PASSWORD")
    gone = await client.post(f"{ME}/delete", headers=headers, json={"password": ALI["password"]})
    assert (gone.status_code, gone.content) == (204, b"")

    assert (await who(client, session)).status_code == 401
    assert (await refresh(client, session["refresh_token"])).status_code == 401
    left = {
        table.name: await db.scalar(select(func.count()).select_from(table))
        for table in Base.metadata.sorted_tables
    }
    assert {name: count for name, count in left.items() if count} == {"users": 1}  # Sara


async def test_a_new_password_from_the_script(client: AsyncClient, db: AsyncSession) -> None:
    session = (await register(client)).json()

    assert await AuthService(db).set_password(ALI["email"], "a-new-secret")
    assert not await AuthService(db).set_password("nobody@example.com", "a-new-secret")

    assert (await login(client)).status_code == 401
    assert (await login(client, password="a-new-secret")).status_code == 200
    assert (await refresh(client, session["refresh_token"])).status_code == 401


async def test_nothing_private_in_the_log(
    client: AsyncClient, db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        session = (await register(client)).json()
        await login(client, password="guess-guess")
        await refresh(client, session["refresh_token"])
        await refresh(client, session["refresh_token"])

    assert "A used refresh token came back" in caplog.text
    private = (ALI["email"], ALI["password"], "guess-guess", session["refresh_token"])
    ours = "\n".join(record.getMessage() for record in caplog.records)
    assert not [text for text in private if text in ours]


async def test_who_needs_a_login(client: AsyncClient, db: AsyncSession) -> None:
    assert (await client.get(ME)).status_code == 401
    assert (await client.get(ME, headers=bearer(USER_ID))).json()["name"] == "Sara"


@pytest.mark.parametrize(
    ("code", "status"),
    [("chai-aur-kitab", 201), (" chai-aur-kitab ", 201), ("wrong", 422), ("ä", 422), (None, 422)],
)
async def test_only_who_has_the_code_can_sign_up(
    client: AsyncClient,
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    code: str | None,
    status: int,
) -> None:
    monkeypatch.setattr(settings, "signup_code", SecretStr("chai-aur-kitab"))

    response = await register(client, invite_code=code)

    assert response.status_code == status
    if status == 422:
        assert response.json()["code"] == "WRONG_INVITE_CODE"


async def test_without_the_code_nobody_sees_who_has_an_account(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await register(client)
    monkeypatch.setattr(settings, "signup_code", SecretStr("chai-aur-kitab"))

    assert (await register(client)).json()["code"] == "WRONG_INVITE_CODE"
