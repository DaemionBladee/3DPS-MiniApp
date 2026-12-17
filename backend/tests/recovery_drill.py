"""Opt-in, synthetic recovery drill. Run only via the isolated staging Compose project."""

import hashlib
import io
import os
import re
import secrets
import subprocess
import time
import zipfile
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url

from app.main import create_app
from tests.api_helpers import command, headers
from tests.conftest import guarded_test_database_url, make_settings
from tests.model_fixtures import BINARY_STL
from tests.order_helpers import BASE, DESK, act_on_order, screenshot, view
from tests.printing_helpers import submitted
from tests.signing import CUSTOMER_ID, ORIGIN, OWNER_ID
from tests.test_orders import design


@pytest.fixture(scope="session")
def database_url():
    # Validate the ephemeral service before the shared migration/cleanup fixtures.
    raw = guarded_test_database_url()
    url = make_url(raw)
    container = os.environ["M14_DATABASE_CONTAINER"]
    if (
        not re.fullmatch("[0-9a-f]{64}", container)
        or url.query
        or url.database != "3dps_test_staging"
        or url.username != "3dps_test"
    ):
        raise RuntimeError("Expected disposable staging database")
    endpoint = subprocess.check_output(["docker", "port", container, "5432/tcp"], text=True).strip()
    if endpoint != f"127.0.0.1:{url.port}" or url.host != "127.0.0.1":
        raise RuntimeError("Staging container does not match the target database")
    return raw


def pg(*args: str, data: bytes = b"") -> bytes:
    container = os.environ["M14_DATABASE_CONTAINER"]
    if not re.fullmatch("[0-9a-f]{64}", container):
        raise ValueError("Expected staging container ID")
    return subprocess.run(
        ["docker", "exec", "-i", container, *args],
        input=data,
        capture_output=True,
        check=True,
        timeout=90,
    ).stdout


def crypt(home: Path, key: bytes, data: bytes, *, decrypt: bool = False) -> bytes:
    # Never pass credentials in argv, environment, logs or a persistent keyring.
    read, write = os.pipe()
    with os.fdopen(write, "wb") as stream:
        stream.write(key + b"\n")
    action = ["--decrypt"] if decrypt else ["--symmetric", "--cipher-algo", "AES256"]
    try:
        result = subprocess.run(
            [
                "gpg",
                "--homedir",
                str(home),
                "--batch",
                "--no-options",
                "--pinentry-mode",
                "loopback",
                "--no-symkey-cache",
                "--passphrase-fd",
                str(read),
                "--output",
                "-",
                *action,
            ],
            input=data,
            pass_fds=(read,),
            capture_output=True,
            check=True,
            timeout=30,
        )
        # Only pass plaintext on after GnuPG verifies the whole message.
        return result.stdout
    finally:
        os.close(read)


async def test_encrypted_recovery(client, app, clean_database, tmp_path):
    url = make_url(clean_database)
    assert url.database == "3dps_test_staging" and url.username == "3dps_test"
    # Confirm the container and the HTTP fixture really use the same synthetic DB.
    identity = pg(
        "psql",
        "-U",
        "3dps_test",
        "-d",
        url.database,
        "-Atc",
        "SELECT system_identifier FROM pg_control_system()",
    )
    admin = await asyncpg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    )
    database = "3dps_test_restore_" + uuid4().hex
    try:
        assert int(identity) == await admin.fetchval(
            "SELECT system_identifier FROM pg_control_system()"
        )
        order, buyer, quotation = await design(client)
        await act_on_order(client, order, buyer, "checkout", 1, quotation_id=quotation)
        await act_on_order(client, order, buyer, "submit_evidence", 2, receipt_base64=screenshot())
        receipt = f"{BASE}/{order}/receipt"
        image = await client.get(receipt)
        assert image.status_code == 200 and image.content
        amount = (await view(client, order))["amount"]
        owner = await headers(client, OWNER_ID)
        verify = dict(
            reference="recovery-14", amount=amount, currency="MMK", reason="Test statement"
        )
        key = command(owner)
        await act_on_order(client, order, owner, "verify", 3, key=key, **verify)
        customer = await headers(client)
        data = await submitted(client, customer, data=BINARY_STL)
        model = data["items"][0]["model_file"]["id"]
        download = f"/api/v1/files/{model}/download"
        assert (await client.get(download)).content == BINARY_STL

        # No writers or dispatchers run during this test snapshot.
        home = tmp_path / "gpg"
        home.mkdir(mode=0o700)
        secret = secrets.token_hex(32).encode("ascii")
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr(
                "db", pg("pg_dump", "-U", "3dps_test", "-Fc", "--no-owner", url.database)
            )
            records = await admin.fetch(
                "SELECT storage_key,size_bytes,sha256 FROM uploaded_files WHERE storage_state='ready'"
            )
            assert records
            for name, size, checksum in records:
                with await app.state.storage.open_verified(name, size, checksum) as source:
                    bundle.writestr(name, source.read())
        backup = tmp_path / "snapshot.gpg"
        backup.write_bytes(crypt(home, secret, archive.getvalue()))
        backup.chmod(0o600)
        ciphertext = backup.read_bytes()
        assert BINARY_STL not in ciphertext and b"PGDMP" not in ciphertext
        with pytest.raises(subprocess.CalledProcessError):
            crypt(home, secret, ciphertext[:-16], decrypt=True)
        with pytest.raises(subprocess.CalledProcessError):
            crypt(home, secrets.token_hex(32).encode(), ciphertext, decrypt=True)

        start = time.monotonic()
        await admin.execute(f'CREATE DATABASE "{database}" TEMPLATE template0')
        try:
            restored = tmp_path / "restored"
            ready = restored / "ready"
            ready.mkdir(parents=True, mode=0o700)
            with zipfile.ZipFile(
                io.BytesIO(crypt(home, secret, ciphertext, decrypt=True))
            ) as bundle:
                pg(
                    "pg_restore",
                    "-U",
                    "3dps_test",
                    "-d",
                    database,
                    "--no-owner",
                    "--no-acl",
                    "--exit-on-error",
                    "--single-transaction",
                    data=bundle.read("db"),
                )
                for name, size, checksum in records:
                    assert re.fullmatch("[0-9a-f]{32}", name)
                    blob = bundle.read(name)
                    assert len(blob) == size and hashlib.sha256(blob).hexdigest() == checksum
                    (ready / name).write_bytes(blob)
            # Do not resurrect old cookies or send restored notifications.
            pg(
                "psql",
                "-U",
                "3dps_test",
                "-d",
                database,
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                "UPDATE sessions SET revoked_at=now() WHERE revoked_at IS NULL",
            )
            recovered = url.set(database=database).render_as_string(hide_password=False)
            clone = create_app(make_settings(recovered, storage_root=restored))
            async with (
                clone.router.lifespan_context(clone),
                AsyncClient(
                    transport=ASGITransport(app=clone, client=("127.0.0.9", 443)),
                    base_url=ORIGIN,
                    headers={"Origin": ORIGIN},
                    cookies=client.cookies,
                ) as http,
            ):
                assert (await http.get(download)).status_code == 401
                await headers(http, CUSTOMER_ID + 1)
                for path in (download, receipt):
                    assert (await http.get(path)).status_code == 404
                assert (await http.get("/api/v1/owner/reports/summary")).status_code == 403
                await headers(http)
                assert (await http.get(download)).content == BINARY_STL
                assert (await http.get(receipt)).content == image.content
                owner = await headers(http, OWNER_ID)
                assert (await http.get("/api/v1/ready")).status_code == 200
                assert (await http.get(f"{DESK}/{order}/receipt")).content == image.content
                await act_on_order(
                    http,
                    order,
                    owner,
                    "verify",
                    3,
                    key={**owner, "Idempotency-Key": key["Idempotency-Key"]},
                    **verify,
                )
                report = (await http.get("/api/v1/owner/reports/summary?mode=simulation")).json()
                assert report["balances"][0]["credits"] == 1
                assert not (await http.get("/api/v1/owner/reports/summary")).json()["balances"]
                (ready / records[0][0]).write_bytes(b"damaged")
                assert (await http.get(download)).status_code == 404
            print(f"Restored and verified in {time.monotonic() - start:.2f}s")
        finally:
            # The destination is a fresh UUID created above, never an input name.
            await admin.execute(f'DROP DATABASE "{database}" WITH (FORCE)')
    finally:
        await admin.close()
