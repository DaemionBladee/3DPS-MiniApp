"""The API only receives a bounded JPEG without uploaded metadata."""

import base64
import io

import pytest

from app.core.errors import AuthError
from app.intake.images import JPEG, Pixels, decode, encode_jpeg
from app.intake.receipt import MAX_BYTES, sanitize_receipt
from app.intake.validation import InvalidModel, inspect_reference
from tests.image_fixtures import chunk, jpeg, png


@pytest.mark.parametrize("format", ["PNG", "JPEG"])
async def test_receipt_is_reencoded_from_pixels_only(format):
    metadata = b"private-metadata"
    if format == "PNG":
        original = png(80, 120, "green", chunk(b"tEXt", b"Comment\0" + metadata))
    else:
        raw = jpeg(80, 120)
        original = (
            raw[:2] + b"\xff\xfe" + (len(metadata) + 2).to_bytes(2, "big") + metadata + raw[2:]
        )
    assert metadata in original
    cleaned = await sanitize_receipt(base64.b64encode(original + b"trailing-data").decode())
    assert metadata not in cleaned and b"trailing-data" not in cleaned
    assert cleaned.startswith(JPEG)
    decoded = decode(cleaned, 4_000_000)
    assert (decoded.width, decoded.height) == (80, 120)
    assert decoded.rgb[1] > 100


async def test_invalid_receipts_have_generic_errors():
    for data in [png(2001, 2000), b"x" * (MAX_BYTES + 1), b"private-invalid-content"]:
        with pytest.raises(AuthError) as error:
            await sanitize_receipt(base64.b64encode(data).decode())
        assert error.value.status == 422 and error.value.code == "invalid_receipt"
        assert "private" not in error.value.message


@pytest.mark.parametrize(
    "raw",
    [
        b"II*\0\x08\0\0\0\0\0\0\0\0\0",
        png(8, 8, extra=chunk(b"acTL", b"\0\0\0\x02\0\0\0\0")),
        png(8, 8)[:-1] + b"x",
        jpeg(8, 8)[:-8],
    ],
)
async def test_invalid_images_rejected_by_both_parsers(raw):
    with pytest.raises(AuthError) as error:
        await sanitize_receipt(base64.b64encode(raw).decode())
    assert error.value.code == "invalid_receipt"
    with pytest.raises(InvalidModel):
        inspect_reference(io.BytesIO(raw))


def test_reference_limits_and_trailing_data():
    for raw in [png(8001, 1), png(8, 8) + b"x", jpeg(8, 8) + b"x"]:
        with pytest.raises(InvalidModel):
            inspect_reference(io.BytesIO(raw))


def test_encoder_rejects_inconsistent_buffer_and_oversize_output():
    with pytest.raises(ValueError):
        encode_jpeg(Pixels(10, 10, b"x"), MAX_BYTES)
    with pytest.raises(ValueError):
        encode_jpeg(Pixels(1, 1, bytes(3)), 10)
