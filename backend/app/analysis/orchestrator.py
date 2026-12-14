"""Separate trusted host process: SQL/storage access never enters the native sandbox."""

import json
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Protocol

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.sandbox import SandboxFailure
from app.analysis.tasks import Job, LeaseLost, claim, failed, publish, started
from app.intake.storage import PrivateStorage


class Sandbox(Protocol):
    async def execute(
        self, job: Job, storage: PrivateStorage, on_started: Callable[[], Awaitable[None]]
    ) -> bytes: ...


async def process_one(
    factory: async_sessionmaker[AsyncSession], storage: PrivateStorage, sandbox: Sandbox, owner: str
) -> bool:
    job = await claim(factory, owner)
    if job is None:
        return False
    try:
        output = await sandbox.execute(job, storage, lambda: started(factory, job))
        if len(output) > 32768:
            raise SandboxFailure("worker_output_limit")
        try:
            decoded = json.loads(output)
        except RecursionError:
            # Deeply nested JSON can exceed the decoder stack within the byte limit.
            raise SandboxFailure("output_verification_failed") from None
        if isinstance(decoded, dict) and set(decoded) == {"error", "retryable"}:
            # The orchestrator owns retry classification; ignore untrusted retry advice.
            await failed(factory, job, str(decoded["error"]))
        else:
            await publish(factory, job, output)
    except LeaseLost:
        return True  # Expired/duplicate results are deliberately discarded.
    except SandboxFailure as error:
        with suppress(LeaseLost):
            await failed(factory, job, error.code)
    except (ValueError, TypeError):
        with suppress(LeaseLost):
            await failed(factory, job, "output_verification_failed")
    except SQLAlchemyError:
        # Preserve the original publication error. Lease expiry handles an unavailable DB.
        with suppress(SQLAlchemyError, LeaseLost):
            await failed(factory, job, "publication_failed")
        raise
    return True
