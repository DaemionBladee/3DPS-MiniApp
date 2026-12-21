"""Decode untrusted screenshots in a short-lived process with no application secrets."""

import asyncio
import base64
import io
import os
import resource
import sys
import warnings
from pathlib import Path

MAX_BYTES = 512 * 1024
MAX_PIXELS = 4_000_000


def reencode() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2, 256 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
    warnings.simplefilter("error")
    from PIL import Image

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.intake.isolation import confine

    Image.preinit()
    confine()
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError
    with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG"]) as image:
        if (
            image.width * image.height > MAX_PIXELS
            or max(image.size) > 8000
            or getattr(image, "is_animated", False)
        ):
            raise ValueError
        # Copy only pixels. EXIF, comments and trailing bytes must not cross back.
        pixels = image.convert("RGB")
        pixels.info.clear()
        output = io.BytesIO()
        pixels.save(output, format="JPEG", quality=85)
        if output.tell() > MAX_BYTES:
            raise ValueError
        sys.stdout.buffer.write(output.getvalue())


async def sanitize_receipt(encoded: str) -> bytes:
    from app.core.errors import AuthError
    from app.intake.isolation import bounded_output

    invalid = AuthError(422, "invalid_receipt", "Use a smaller PNG or JPEG test receipt.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise invalid from None
    if not raw or len(raw) > MAX_BYTES:
        raise invalid
    try:
        child = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            "-B",
            __file__,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={"PATH": os.defpath, "LANG": "C.UTF-8"},
            close_fds=True,
        )
    except OSError:
        raise AuthError(503, "receipt_unavailable", "Please try submitting again later.") from None
    try:
        data = await bounded_output(child, MAX_BYTES, 8, raw)
    except (TimeoutError, ValueError):
        raise invalid from None
    if (
        child.returncode != 0
        or len(data) > MAX_BYTES
        or not data.startswith(b"\xff\xd8\xff")
        or not data.endswith(b"\xff\xd9")
    ):
        raise invalid
    return data


if __name__ == "__main__":
    reencode()
