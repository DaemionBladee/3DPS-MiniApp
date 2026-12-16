from datetime import UTC, datetime, timedelta

from tests.api_helpers import command

OWNER = "/api/v1/owner"
PRINTERS = OWNER + "/printers"
JOBS = OWNER + "/jobs"


async def printer(client, owner, name="Test A", **kwargs):
    info = await client.get(PRINTERS)
    assert info.status_code == 200, info.text
    models = info.json()["models"]
    start = datetime.now(UTC) + timedelta(hours=1)
    data = dict(
        model_id=models[0]["id"],
        display_name=name,
        material="both",
        window_start=start.isoformat(),
        window_end=(start + timedelta(hours=24)).isoformat(),
        reason="Synthetic workshop shift",
    )
    result = await client.post(PRINTERS, headers=command(owner), json=data | kwargs)
    assert result.status_code == 201, result.text
    return result.json()["id"]


async def approve(client, owner, rid, **params):
    r = await client.get(f"{JOBS}/{rid}", params=params)
    assert r.status_code == 200, r.text
    plan = r.json()
    result = await client.post(
        f"{JOBS}/{rid}/assignments",
        headers=command(owner),
        json={k: plan[k] for k in ("revision", "order_version", "token")}
        | params
        | {"reason": "Reviewed time and material"},
    )
    assert result.status_code == 201, (result.text, plan)
    return result.json()
