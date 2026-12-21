"""Validate the wire format before framework coercion or business operations."""

import json
import math
import re

# Keep tabs, newlines and multilingual text. Disallow control characters, lone
# surrogates and explicit direction overrides that can disguise adjacent text.
_UNSAFE_TEXT = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\u202a-\u202e\u2066-\u2069]"
)


def validate_text(value: str) -> None:
    if _UNSAFE_TEXT.search(value):
        raise ValueError("Invalid text")


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _validate_value(value: object, depth: int) -> None:
    if depth > 32:
        raise ValueError("Too many nested values")
    if isinstance(value, str):
        validate_text(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            validate_text(key)
            _validate_value(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _validate_value(item, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite number")


def validate_command(body: bytes) -> None:
    # FastAPI's default decoder accepts duplicate keys and non-finite numbers.
    data = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    _validate_value(data, 0)
