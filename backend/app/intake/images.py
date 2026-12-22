"""In-memory codecs for the isolated intake children. Load libraries before seccomp."""

import ctypes as c
import zlib
from dataclasses import dataclass


class ImageLimit(ValueError):
    pass


@dataclass(frozen=True)
class Pixels:
    width: int
    height: int
    rgb: bytes


def _check(width: int, height: int, limit: int) -> None:
    if not (0 < width <= 8000 and 0 < height <= 8000 and width * height <= limit):
        raise ImageLimit


# Public png_image v1 ABI from png.h, including the fixed-size error message.
class _PNGImage(c.Structure):
    _fields_ = [
        ("opaque", c.c_void_p),
        ("version", c.c_uint32),
        ("width", c.c_uint32),
        ("height", c.c_uint32),
        ("format", c.c_uint32),
        ("flags", c.c_uint32),
        ("colormap_entries", c.c_uint32),
        ("warning_or_error", c.c_uint32),
        ("message", c.c_char * 64),
    ]


_png = c.CDLL("libpng16.so.16")
_png.png_image_begin_read_from_memory.argtypes = [c.POINTER(_PNGImage), c.c_char_p, c.c_size_t]
_png.png_image_finish_read.argtypes = [
    c.POINTER(_PNGImage),
    c.c_void_p,
    c.c_void_p,
    c.c_int32,
    c.c_void_p,
]
_png.png_image_free.argtypes = [c.POINTER(_PNGImage)]
_png.png_image_free.restype = None

# TurboJPEG 2.x API, also supported by 3.x. Declare pointer sizes explicitly.
_jpeg = c.CDLL("libturbojpeg.so.0")
_jpeg.tjInitDecompress.argtypes = []
_jpeg.tjInitDecompress.restype = c.c_void_p
_jpeg.tjInitCompress.argtypes = []
_jpeg.tjInitCompress.restype = c.c_void_p
_jpeg.tjDestroy.argtypes = [c.c_void_p]
_jpeg.tjDecompressHeader3.argtypes = [
    c.c_void_p,
    c.c_char_p,
    c.c_ulong,
    c.POINTER(c.c_int),
    c.POINTER(c.c_int),
    c.POINTER(c.c_int),
    c.POINTER(c.c_int),
]
_jpeg.tjDecompress2.argtypes = [
    c.c_void_p,
    c.c_char_p,
    c.c_ulong,
    c.c_void_p,
    c.c_int,
    c.c_int,
    c.c_int,
    c.c_int,
    c.c_int,
]
_jpeg.tjCompress2.argtypes = [
    c.c_void_p,
    c.c_char_p,
    c.c_int,
    c.c_int,
    c.c_int,
    c.c_int,
    c.POINTER(c.c_void_p),
    c.POINTER(c.c_ulong),
    c.c_int,
    c.c_int,
    c.c_int,
]
_jpeg.tjFree.argtypes = [c.c_void_p]
_jpeg.tjFree.restype = None
_RGB = 0
_YUV420 = 2
_STOP_ON_WARNING = 8192
PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"


def _decode_png(data: bytes, limit: int, strict: bool) -> Pixels:
    # libpng would silently decode the first frame of an animated PNG.
    offset = len(PNG)
    view = memoryview(data)
    while True:
        size = int.from_bytes(data[offset : offset + 4], "big")
        kind = data[offset + 4 : offset + 8]
        end = offset + 8 + size
        if end + 4 > len(data) or kind in (b"acTL", b"fcTL", b"fdAT"):
            raise ValueError
        if zlib.crc32(view[offset + 4 : end]) != int.from_bytes(data[end : end + 4], "big"):
            raise ValueError
        offset = end + 4
        if kind == b"IEND":
            if size or (strict and offset != len(data)):
                raise ValueError
            break

    image = _PNGImage(version=1)
    try:
        if not _png.png_image_begin_read_from_memory(c.byref(image), data, offset):
            raise ValueError
        _check(image.width, image.height, limit)
        image.format = 3  # PNG_FORMAT_RGBA, 8 bits per component
        rgba = bytearray(image.width * image.height * 4)
        buf = (c.c_ubyte * len(rgba)).from_buffer(rgba)
        if (
            not _png.png_image_finish_read(c.byref(image), None, buf, 0, None)
            or image.warning_or_error
        ):
            raise ValueError
        del buf
        del rgba[3::4]
        return Pixels(image.width, image.height, bytes(rgba))
    finally:
        _png.png_image_free(c.byref(image))


def decode(data: bytes, limit: int, *, strict: bool = True) -> Pixels:
    if data.startswith(PNG):
        return _decode_png(data, limit, strict)
    if not data.startswith(JPEG) or (strict and not data.endswith(b"\xff\xd9")):
        raise ValueError
    handle = _jpeg.tjInitDecompress()
    if not handle:
        raise ValueError
    try:
        fields = [c.c_int() for _ in range(4)]
        if _jpeg.tjDecompressHeader3(handle, data, len(data), *(c.byref(v) for v in fields)):
            raise ValueError
        w, h = fields[0].value, fields[1].value
        _check(w, h, limit)
        buf = c.create_string_buffer(w * h * 3)
        if _jpeg.tjDecompress2(handle, data, len(data), buf, w, 0, h, _RGB, _STOP_ON_WARNING):
            raise ValueError
        return Pixels(w, h, buf.raw)
    finally:
        _jpeg.tjDestroy(handle)


def encode_jpeg(image: Pixels, max_bytes: int) -> bytes:
    _check(image.width, image.height, 4_000_000)
    if len(image.rgb) != image.width * image.height * 3:
        raise ValueError
    handle = _jpeg.tjInitCompress()
    if not handle:
        raise ValueError
    output = c.c_void_p()
    size = c.c_ulong()
    try:
        if _jpeg.tjCompress2(
            handle,
            image.rgb,
            image.width,
            0,
            image.height,
            _RGB,
            c.byref(output),
            c.byref(size),
            _YUV420,
            85,
            _STOP_ON_WARNING,
        ):
            raise ValueError
        if not output.value or not 0 < size.value <= max_bytes:
            raise ValueError
        return c.string_at(output, size.value)
    finally:
        if output.value:
            _jpeg.tjFree(output)
        _jpeg.tjDestroy(handle)
