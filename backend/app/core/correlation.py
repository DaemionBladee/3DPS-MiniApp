"""Server-generated request identifiers. Background events get their own ID."""

from contextvars import ContextVar
from uuid import UUID, uuid4

request_id: ContextVar[UUID | None] = ContextVar("request_id", default=None)


def correlation_id() -> UUID:
    return request_id.get() or uuid4()
