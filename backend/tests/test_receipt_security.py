"""The API only receives a bounded JPEG without uploaded metadata."""

import base64
import io

import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from app.core.errors import AuthError
from app.intake.receipt import MAX_BYTES, sanitize_receipt


@pytest.mark.parametrize("format", ["PNG", "JPEG"])
async def test_receipt_is_reencoded_from_pixels_only(format):
    image = Image.new("RGB", (80, 120), "green")
    buffer = io.BytesIO()
    metadata = PngInfo()
    metadata.add_text("Comment", "private-metadata")
    image.save(buffer, format=format, pnginfo=metadata, comment=b"private-metadata")
    original = buffer.getvalue()
    assert b"private-metadata" in original
    cleaned = await sanitize_receipt(base64.b64encode(original + b"trailing-data").decode())
    assert b"private-metadata" not in cleaned and b"trailing-data" not in cleaned
    with Image.open(io.BytesIO(cleaned)) as decoded:
        assert decoded.format == "JPEG" and decoded.size == image.size
        decoded.load()


async def test_invalid_receipts_have_generic_errors():
    buffer = io.BytesIO()
    Image.new("RGB", (2001, 2000)).save(buffer, format="PNG")
    for data in [buffer.getvalue(), b"x" * (MAX_BYTES + 1), b"private-invalid-content"]:
        with pytest.raises(AuthError) as error:
            await sanitize_receipt(base64.b64encode(data).decode())
        assert error.value.status == 422 and error.value.code == "invalid_receipt"
        assert "private" not in error.value.message


async def test_tiff_is_not_a_receipt():
    stream = io.BytesIO()
    Image.new("RGB", (16, 16)).save(stream, format="TIFF")
    with pytest.raises(AuthError) as error:
        await sanitize_receipt(base64.b64encode(stream.getvalue()).decode())
    assert error.value.code == "invalid_receipt"
