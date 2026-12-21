"""HTTP input boundaries and private output encoding."""

import json
from urllib.parse import quote
from uuid import uuid4

import pytest

from app.core.errors import AuthError
from app.services.uploads import file_name
from tests.api_helpers import headers
from tests.printing_helpers import draft, item, upload


@pytest.mark.parametrize(
    "path",
    [
        f"support/{uuid4()}",
        "notifications/preferences",
        f"owner/notifications/{uuid4()}/retry",
        f"orders/{uuid4()}/checkout/other",
        "future-command",
    ],
)
async def test_chunk_limit_precedes_json_parsing(client, path):
    async def chunks():
        yield b" " * 32768
        yield b"x"

    response = await client.post(
        "/api/v1/" + path, content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert response.headers["x-correlation-id"] == response.json()["correlation_id"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


async def test_checkout_has_a_separate_bounded_allowance(client):
    path = f"/api/v1/orders/{uuid4()}/checkout"
    assert (await client.post(path, json={"receipt_base64": "x" * 600000})).status_code == 401
    assert (await client.post(path, json={"receipt_base64": "x" * 710000})).status_code == 413


@pytest.mark.parametrize(
    "body",
    [
        b'{"service_type":"printing","service_type":"custom_design"}',
        b'{"nested":{"a":1,"\\u0061":2}}',
        b'{"amount":NaN}',
        b'{"amount":1e9999}',
        b'{"text":"\\ud800"}',
        b'{"text":"\xff"}',
        b'{"text":"\\u202etxt"}',
        b'{"text":"\\u001b"}',
        b'{"nested":' + b"[" * 40 + b"]" * 40 + b"}",
        b'{"nested":' + b"[" * 1200 + b"]" * 1200 + b"}",
    ],
)
async def test_reject_invalid_wire_format_before_authorization(client, body):
    result = await client.post(
        "/api/v1/requests", content=body, headers={"Content-Type": "application/json"}
    )
    assert result.status_code == 422
    assert result.json()["code"] == "validation_error"
    assert result.json()["details"] == []


async def test_content_type_and_single_value_parameters(client):
    path = "/api/v1/notifications/preferences"
    for values in [
        [],
        [("Content-Type", "text/plain")],
        [("Content-Type", "application/json")] * 2,
    ]:
        assert (await client.post(path, headers=values, content=b"{}")).status_code == 415
    for name in ["Idempotency-Key", "X-File-Name", "X-File-Size", "X-Content-SHA256"]:
        response = await client.post(path, json={}, headers=[(name, "first"), (name, "second")])
        assert response.status_code == 422
    for query in ["?offset=1&offset=2", "?search=%00"]:
        assert (await client.get("/api/v1/owner/inventory" + query)).status_code == 422


async def test_json_preserves_literal_text_and_uses_inert_response_headers(client):
    text = "မြန်မာ <b title=\"test\"> & 'sample'\n🖨️"
    result = await client.post(
        "/api/v1/requests",
        headers={**await headers(client), "Content-Type": "application/json; charset=utf-8"},
        content=json.dumps({"service_type": "printing", "customer_notes": text}),
    )
    assert result.status_code == 201
    assert result.json()["request"]["customer_notes"] == text
    assert result.headers["content-type"] == "application/json"
    assert "default-src 'none'" in result.headers["content-security-policy"]
    assert result.headers["cross-origin-resource-policy"] == "same-origin"


@pytest.mark.parametrize("name", ["bad%0.stl", "stl", "%20.stl", "con.obj", "a%E2%80%A8b.stl"])
def test_reject_ambiguous_upload_names(name):
    with pytest.raises(AuthError):
        file_name(name)


async def test_international_attachment_name_is_encoded_once(client):
    auth = await headers(client)
    details = await item(client, auth, await draft(client, auth))
    name = 'ပုံ "test"; 50% & one.stl'
    uploaded = await upload(client, auth, details, name=name)
    assert uploaded.status_code == 201
    model = uploaded.json()["items"][0]["model_file"]
    result = await client.get(f"/api/v1/files/{model['id']}/download")
    assert result.headers["content-disposition"] == (
        "attachment; filename=model; filename*=UTF-8''" + quote(name, safe="")
    )
    assert result.headers["content-type"] == "application/octet-stream"


@pytest.mark.parametrize("reason", ["   ", " x ", "  y  "])
def test_mandatory_owner_descriptions_cannot_be_padded(reason):
    from pydantic import ValidationError

    from app.api.analysis_schemas import RetryTask
    from app.api.design_schemas import PublishProof, ScopeCommand

    scope = dict(deliverables="Drawing", permitted_revisions=0, includes_digital_delivery=True)
    with pytest.raises(ValidationError):
        ScopeCommand(expected_version=1, scope=scope, reason=reason)
    with pytest.raises(ValidationError):
        ScopeCommand(expected_version=1, scope=scope | dict(deliverables=reason), reason="Scope")
    with pytest.raises(ValidationError):
        PublishProof(expected_version=1, preview_file_id=uuid4(), release_notes=reason)
    with pytest.raises(ValidationError):
        RetryTask(expected_version=1, reason=reason.ljust(8))


@pytest.mark.parametrize("control", ["\u202e", "\u2066", "\x1b", "\t", "\u2028"])
def test_telegram_name_disallows_control_characters(control):
    from app.core.telegram import verify_init_data
    from tests.signing import BOT_TOKEN, fields_for, sign_fields

    data = fields_for()
    data["user"] = json.dumps({"first_name": "Test" + control + "name", "id": 123})
    with pytest.raises(AuthError):
        verify_init_data(sign_fields(data), BOT_TOKEN)
