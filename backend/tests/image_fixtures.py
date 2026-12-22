import struct
import zlib

from app.intake.images import PNG, Pixels, encode_jpeg

COLORS = {"orange": b"\xff\x80\0", "blue": b"\0\0\xff", "red": b"\xff\0\0", "green": b"\0\x80\0"}


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(width: int, height: int, color: str = "orange", extra: bytes = b"") -> bytes:
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = (b"\0" + COLORS[color] * width) * height
    return (
        PNG
        + chunk(b"IHDR", header)
        + extra
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def jpeg(width: int, height: int) -> bytes:
    return encode_jpeg(Pixels(width, height, COLORS["green"] * width * height), 512 * 1024)
