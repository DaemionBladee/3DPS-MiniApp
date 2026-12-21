"""Cold restore exercise for disposable PostgreSQL and synthetic private data only."""

import os
import re
import secrets
import subprocess
from uuid import uuid4

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url

from app.main import create_app
from tests.api_helpers import headers
from tests.conftest import make_settings
from tests.model_fixtures import BINARY_STL
from tests.printing_helpers import draft, item, upload
from tests.signing import CUSTOMER_ID, ORIGIN, OWNER_ID, signed_data


def crypt(home, secret, payload, *, decrypt=False):
    # GnuPG reads the passphrase from a separate pipe, never argv or a backup.
    read_fd, write_fd = os.pipe()
    try:
        os.write(write_fd, secret + b"\n")
    finally:
        os.close(write_fd)
    try:
        mode = ["--decrypt"] if decrypt else ["--symmetric", "--cipher-algo", "AES256"]
        result = subprocess.run(
            [
                "gpg",
                "--no-options",
                "--batch",
                "--homedir",
                str(home),
                "--pinentry-mode",
                "loopback",
                "--no-symkey-cache",
                "--passphrase-fd",
                str(read_fd),
                "--output",
                "-",
                *mode,
            ],
            pass_fds=(read_fd,),
            input=payload,
            capture_output=True,
            timeout=30,
        )
        # Never release partial plaintext on an integrity failure.
        if result.returncode:
            raise ValueError("Backup integrity or decryption failure")
        return result.stdout
    finally:
        os.close(read_fd)


def postgres(program, url, *flags, data=None):
    container = os.environ.get("M14_POSTGRES_CONTAINER")
    if container:
        assert re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]*", container)
        prefix = ["docker", "exec", "-i", container, program]
        env = os.environ.copy()
    else:
        prefix = [program, "-h", url.host, "-p", str(url.port or 5432)]
        env = {"PATH": os.defpath, "PGPASSWORD": url.password or ""}
        for key in ("PATH", "LD_LIBRARY_PATH"):
            if key in os.environ:
                env[key] = os.environ[key]
    return subprocess.run(
        [*prefix, "-U", url.username, "-d", url.database, *flags],
        env=env,
        input=data,
        capture_output=True,
        timeout=60,
        check=True,
    ).stdout


async def test_encrypted_restore_revokes_sessions_preserves_authorization(
    app, client, clean_database, tmp_path
):
    if not (os.getenv("M14_POSTGRES_CONTAINER") or os.getenv("M14_LOCAL_PG_TOOLS") == "1"):
        pytest.skip("Set M14_LOCAL_PG_TOOLS=1 or M14_POSTGRES_CONTAINER for the restore drill")
    url = make_url(clean_database)
    assert not url.query and re.fullmatch("3dps_test_[a-z0-9_]+", url.database)
    proof = {"init_data": signed_data()}
    login = await client.post("/api/v1/auth/telegram", json=proof)
    assert login.status_code == 200
    auth = {"X-CSRF-Token": login.json()["csrf_token"]}
    created = await upload(client, auth, await item(client, auth, await draft(client, auth)))
    assert created.status_code == 201
    file_id = created.json()["items"][0]["model_file"]["id"]
    path = f"/api/v1/files/{file_id}/download"
    [blob] = list((app.state.storage.root / "ready").iterdir())
    assert blob.read_bytes() == BINARY_STL

    # Only this test writes to the source. Capture one quiescent DB/file pair.
    key = secrets.token_hex(32).encode("ascii")
    home = tmp_path / "gnupg"
    home.mkdir(mode=0o700)
    db_backup, file_backup = tmp_path / "database.gpg", tmp_path / "ready.gpg"
    dump = postgres("pg_dump", url, "-Fc", "--no-owner", "--no-privileges")
    db_backup.write_bytes(crypt(home, key, dump))
    file_backup.write_bytes(crypt(home, key, blob.name.encode("ascii") + blob.read_bytes()))
    for archive in (db_backup, file_backup):
        corrupted = bytearray(archive.read_bytes())
        corrupted[-1] ^= 1
        with pytest.raises(ValueError, match="integrity"):
            crypt(home, key, corrupted, decrypt=True)

    target = url.set(database="3dps_test_restore_" + uuid4().hex)
    admin = await asyncpg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    )
    await admin.execute(f'CREATE DATABASE "{target.database}"')
    try:
        dump = crypt(home, key, db_backup.read_bytes(), decrypt=True)
        ready = crypt(home, key, file_backup.read_bytes(), decrypt=True)
        postgres(
            "pg_restore",
            target,
            "--exit-on-error",
            "--single-transaction",
            "--no-owner",
            "--no-privileges",
            data=dump,
        )
        restored = await asyncpg.connect(
            target.set(drivername="postgresql").render_as_string(hide_password=False)
        )
        try:
            assert (
                await restored.execute(
                    "UPDATE sessions SET revoked_at=now() WHERE revoked_at IS NULL"
                )
                == "UPDATE 1"
            )
        finally:
            await restored.close()
        settings = make_settings(
            target.render_as_string(hide_password=False), storage_root=tmp_path / "restored"
        )
        recovered = create_app(settings)
        async with (
            recovered.router.lifespan_context(recovered),
            AsyncClient(
                transport=ASGITransport(app=recovered),
                base_url=ORIGIN,
                headers={"Origin": ORIGIN},
                cookies=client.cookies,
            ) as http,
        ):
            assert (await http.get(path)).status_code == 401
            assert (await http.post("/api/v1/auth/telegram", json=proof)).status_code == 409
            await headers(http, CUSTOMER_ID)
            assert (await http.get(path)).status_code == 404
            restored_blob = recovered.state.storage.path("ready", ready[:32].decode("ascii"))
            restored_blob.touch(mode=0o600, exist_ok=False)
            restored_blob.write_bytes(ready[32:])
            assert (await http.get(path)).content == BINARY_STL
            await headers(http, CUSTOMER_ID + 1)
            assert (await http.get(path)).status_code == 404
            assert (await http.get("/api/v1/owner/requests")).status_code == 403
            await headers(http, OWNER_ID)
            assert (await http.get(path)).content == BINARY_STL
    finally:
        await admin.execute(f'DROP DATABASE "{target.database}" WITH (FORCE)')
        await admin.close()
