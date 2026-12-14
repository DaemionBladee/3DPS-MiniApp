"""Session and command headers for HTTP integration tests."""

from uuid import uuid4

from httpx import AsyncClient

from tests.signing import CUSTOMER_ID, signed_data


async def login(client: AsyncClient, user_id: int = CUSTOMER_ID) -> dict[str, object]:
    response = await client.post("/api/v1/auth/telegram", json={"init_data": signed_data(user_id)})
    assert response.status_code == 200
    result = response.json()
    assert isinstance(result, dict)
    return result


async def headers(client: AsyncClient, user_id: int = CUSTOMER_ID) -> dict[str, str]:
    session = await login(client, user_id)
    return {"X-CSRF-Token": str(session["csrf_token"]), "Idempotency-Key": uuid4().hex}


def command(auth: dict[str, str]) -> dict[str, str]:
    return {**auth, "Idempotency-Key": uuid4().hex}
