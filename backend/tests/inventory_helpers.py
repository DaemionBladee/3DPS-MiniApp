from tests.api_helpers import command

STOCK = "/api/v1/owner/inventory"
RECEIPT = dict(
    kind="opening_stock",
    label="A-101",
    brand="Workshop",
    material_key="dev-pla",
    color_key="dev-white",
    diameter_mm="1.75",
    supplier="Test Supply",
    contact="Test branch",
    location="Shelf A",
    grams="1000",
    cost_total="50000",
    minimum_g="100",
    reason="Opening stock verified",
)


async def receive(client, owner, **kwargs):
    result = await client.post(STOCK + "/spools", headers=command(owner), json=RECEIPT | kwargs)
    assert result.status_code == 201, result.text
    return result.json()["spool_id"]
