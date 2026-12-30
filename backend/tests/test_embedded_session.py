"""Staging WebViews may accept only cookies partitioned by top-level site."""

import pytest

from tests.signing import signed_data

ORIGIN_HEADERS = {"Sec-Fetch-Site": "same-origin"}
PROBE = ORIGIN_HEADERS | {"X-Launch-Fingerprint": "a" * 64}
LOGIN = "/api/v1/auth/telegram"
ME = "/api/v1/auth/me"
MARKER = "__Host-3dps_partition_probe=1"
LAX = "__Host-3dps_lax_probe=1"


async def test_staging_probes_have_no_identity_and_require_launch_context(client, app):
    app.state.settings.app_env = "staging"
    for headers in [
        {},
        ORIGIN_HEADERS,
        {"X-Launch-Fingerprint": "a" * 64},
        PROBE | {"X-Launch-Fingerprint": "bad"},
    ]:
        response = await client.get(ME, headers=headers)
        assert response.status_code == 401 and "set-cookie" not in response.headers
    result = await client.get(ME, headers=PROBE)
    assert result.status_code == 401 and result.json()["code"] == "authentication_required"
    first, second = result.headers.get_list("set-cookie")
    assert first.startswith(LAX + ";") and "SameSite=lax" in first
    assert second.startswith(MARKER + ";") and "SameSite=none" in second and "Partitioned" in second
    for value in (first, second):
        assert all(t in value for t in ("Secure", "HttpOnly", "Max-Age=30", "Path=/"))
        assert "Domain=" not in value
    assert (await client.get(ME)).status_code == 401
    bad = await client.post(
        LOGIN, headers=ORIGIN_HEADERS | {"Cookie": MARKER}, json={"init_data": "forged"}
    )
    assert bad.status_code == 401 and "set-cookie" not in bad.headers


@pytest.mark.parametrize(
    "env,markers,site",
    [
        ("production", MARKER, True),
        ("test", MARKER, True),
        ("staging", MARKER, False),
        ("staging", MARKER + "; " + LAX, True),
        ("staging", LAX, True),
        ("staging", "", True),
    ],
)
async def test_lax_is_the_default(client, app, env, markers, site):
    app.state.settings.app_env = env
    if env != "staging":
        assert "set-cookie" not in (await client.get(ME, headers=PROBE)).headers
    headers = (ORIGIN_HEADERS if site else {}) | {"Cookie": markers}
    login = await client.post(LOGIN, headers=headers, json={"init_data": signed_data()})
    assert login.status_code == 200
    (cookie,) = login.headers.get_list("set-cookie")
    assert "SameSite=lax" in cookie and "Partitioned" not in cookie


async def test_partitioned_session_still_checks_identity_and_revocation(client, app):
    app.state.settings.app_env = "staging"
    proof = signed_data()
    login = await client.post(
        LOGIN, headers=ORIGIN_HEADERS | {"Cookie": MARKER}, json={"init_data": proof}
    )
    assert login.status_code == 200
    (cookie,) = login.headers.get_list("set-cookie")
    assert cookie.startswith("__Host-3dps_session=") and "Domain=" not in cookie
    assert all(
        t in cookie
        for t in ("HttpOnly", "Secure", "Path=/", "Partitioned", "SameSite=none", "Max-Age=3600")
    )
    assert (await client.get(ME, headers=PROBE)).json()["code"] == "launch_changed"
    assert (await client.get(ME, headers=ORIGIN_HEADERS)).status_code == 200
    assert (await client.get(ME, headers={"Sec-Fetch-Site": "cross-site"})).status_code == 403
    assert (await client.get("/api/v1/owner/auth-check")).status_code == 403
    assert (
        await client.post(LOGIN, headers=ORIGIN_HEADERS, json={"init_data": proof})
    ).status_code == 409
    assert (await client.post("/api/v1/auth/logout", headers=ORIGIN_HEADERS)).status_code == 403
    headers = ORIGIN_HEADERS | {"X-CSRF-Token": login.json()["csrf_token"]}
    logout = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    expired = logout.headers.get_list("set-cookie")
    assert len(expired) == 2 and all("Max-Age=0" in v for v in expired)
    assert "Partitioned" in expired[1]
    assert (await client.get(ME, headers={"Cookie": cookie.split(";")[0]})).status_code == 401
