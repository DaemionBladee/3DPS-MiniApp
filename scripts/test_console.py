"""Run with python3 -m unittest discover -s scripts -p test_console.py."""

import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import console as cli


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.space = tempfile.TemporaryDirectory()
        self.addCleanup(self.space.cleanup)
        self.home = Path(self.space.name) / "with spaces"
        cli.private(self.home)
        for k, v in {"HOME": self.home, "CONFIG": self.home / "settings.json"}.items():
            change = patch.object(cli, k, v)
            change.start()
            self.addCleanup(change.stop)
        self.c = {
            "token": "123456:" + "x" * 35,
            "ids": "12,345",
            "password": "a" * 64,
            "secret": "b" * 64,
            "project": "sim" + "0" * 16,
            "host": "localhost",
        }

    def test_gateway_requires_real_bundles_and_ignores_external_scripts(self):
        html = (
            b'<script src="/assets/index-01.js"></script>'
            b'<link href="/assets/index-02.css">'
            b'<link href="https://telegram.org/sdk.js">'
        )
        for status, mime, size, ready in [
            (200, "application/javascript; charset=utf-8", "45", True),
            (200, "text/html", "20", False),
            (403, "text/javascript", "20", False),
            (200, "text/javascript", "0", False),
        ]:
            with self.subTest(status=status, mime=mime, size=size):
                conn = Mock()
                api, app, js, css = (Mock(status=200) for _ in range(4))
                api.read.return_value = b'{"status":"ok"}'
                app.read.return_value = html
                js.status = status
                js.getheader.side_effect = [mime, size]
                css.getheader.side_effect = ["text/css", "21"]
                conn.getresponse.side_effect = [api, app, js, css]
                self.assertEqual(cli.gateway_ready(conn), ready)
                conn.close.assert_called_once()
                if ready:
                    self.assertEqual(
                        conn.request.call_args_list,
                        [
                            call("GET", "/api/v1/health"),
                            call("GET", "/app"),
                            call("HEAD", "/assets/index-01.js"),
                            call("HEAD", "/assets/index-02.css"),
                        ],
                    )

    def test_only_node_dns_names_are_accepted(self):
        for host in [
            "print.lab.ts.net.evil",
            "print.ts.net",
            "print.bad-.ts.net",
            "print.lab.ts.net:443",
            "print.lab.ts.net\n",
            "a.b.c.ts.net",
        ]:
            with self.assertRaises(cli.Problem):
                cli.validate(dict(self.c, host=host))
        status = {"Self": {"DNSName": "Print.lab.ts.net."}, "BackendState": "Running"}
        with patch.object(cli, "run", return_value=json.dumps(status)):
            self.assertEqual(cli.node_host(), "print.lab.ts.net")

    def test_boot_pins_node_and_avoids_secrets(self):
        project = self.c["project"]
        host = "print.lab.ts.net"
        self.c["host"] = host
        cli.save(cli.CONFIG, self.c)
        (self.home / project).mkdir()
        (self.home / project / "initialized").touch()
        with (
            patch.dict(os.environ, XDG_CONFIG_HOME=str(self.home)),
            patch.object(cli, "run") as run,
            patch.object(cli, "doctor"),
            patch.object(cli, "node_host", return_value="other.lab.ts.net") as node,
            patch.object(cli, "start") as start,
        ):
            cli.enable_boot(self.c)
            path = cli.boot_path(self.c)
            text = path.read_text()
            self.assertIn("_boot " + project + " " + host, text)
            for key in ("token", "password", "secret"):
                self.assertNotIn(self.c[key], text)
            with self.assertRaises(cli.Problem):
                cli.boot(project, host)
            start.assert_not_called()
            node.return_value = host
            cli.boot(project, host)
            start.assert_called_once_with(self.c, funnel=host, unattended=True)
            cli.disable_boot(self.c)
            run.assert_any_call(["systemctl", "--user", "disable", "--now", path.name])
            with self.assertRaises(cli.Problem):
                cli.boot(project, host)

    def test_funnel_refuses_existing_routes_and_targets_gateway_only(self):
        host = "print.lab.ts.net"
        self.c["host"] = host
        with (
            patch.object(cli, "node_host", return_value=host),
            patch.object(
                cli, "gateway_target", return_value=("unix:/private/app.sock", 1, 2)
            ) as target,
            patch.object(cli.shutil, "which", return_value="/usr/bin/tailscale"),
            patch.object(cli, "relay_url", return_value="http://127.0.0.1:39000"),
            patch.object(cli, "public_ready", return_value=True) as health,
            patch.object(cli, "run", return_value='{"Web":{"other":{}}}') as run,
        ):
            with self.assertRaises(cli.Problem):
                cli.publish_funnel(self.c)
            target.assert_not_called()
            run.side_effect = [
                "null",
                "",
                "active",
                json.dumps(
                    {
                        "Foreground": {
                            "session": {
                                "AllowFunnel": {host + ":443": True},
                                "Web": {
                                    host + ":443": {
                                        "Handlers": {
                                            "/": {"Proxy": "http://127.0.0.1:39000"}
                                        }
                                    }
                                },
                            }
                        }
                    }
                ),
            ]
            cli.publish_funnel(self.c)
            self.assertEqual(target.call_count, 2)
            command = run.call_args_list[-3].args[0]
            self.assertEqual(
                command[-5:],
                ["_relay", self.c["project"], "1", "2", "/usr/bin/tailscale"],
            )
            self.assertNotIn("sudo", command)
            health.assert_called_once_with(self.c)

    def test_funnel_publishes_before_bot_and_enables_boot_only_after_confirmation(self):
        host = "print.lab.ts.net"
        worker = "sha256:" + "1" * 64
        events = []

        def compose(c, *args, **kwargs):
            if "bot" in args:
                self.assertEqual(cli.env(c)["PUBLIC_BASE_URL"], "https://" + host)
                events.append(args[0])
                return "simulation_menu_verified"

        with (
            patch.object(cli, "security", return_value=worker),
            patch.object(cli, "stop") as stop,
            patch.object(cli, "db"),
            patch.object(cli, "private"),
            patch.object(cli, "run"),
            patch.object(cli, "compose", side_effect=compose),
            patch.object(cli, "sql", return_value="1|" + worker),
            patch.object(cli, "controller"),
            patch.object(cli, "healthy", return_value=True),
            patch.object(cli, "running", return_value=["bot"]),
            patch.object(cli, "verify_funnel", return_value="one") as verify,
            patch.object(cli.time, "sleep"),
            patch.object(
                cli, "publish_funnel", side_effect=cli.Problem("unreachable")
            ) as publish,
            patch.object(
                cli, "enable_boot", side_effect=lambda c: events.append("enabled")
            ),
        ):
            with self.assertRaises(cli.Problem):
                cli.start(self.c, funnel=host)
            self.assertEqual(stop.call_count, 2)
            self.assertEqual(events, [])
            publish.side_effect = lambda c: (events.append("https"), "one")
            cli.start(self.c, funnel=host)
            self.assertEqual(events, ["https", "up", "logs", "enabled"])
            events.clear()
            verify.side_effect = ["one", "other"]
            with self.assertRaisesRegex(cli.Problem, "replaced"):
                cli.start(self.c, funnel=host)
            self.assertNotIn("enabled", events)

    def test_replaced_settings_and_lock_links(self):
        cli.save(cli.CONFIG, self.c)
        with cli.open_checked(cli.CONFIG) as stream:
            cli.save(cli.CONFIG, dict(self.c, ids="999"))
            self.assertEqual(json.load(stream), self.c)
        lock = self.home / "lock"
        lock.symlink_to(cli.CONFIG)
        with self.assertRaises(OSError), cli.open_checked(lock, lock=True):
            self.fail("Followed lock symlink")
        lock.unlink()
        with (
            cli.open_checked(lock, lock=True) as first,
            cli.open_checked(lock, lock=True) as second,
        ):
            cli.fcntl.flock(first, cli.fcntl.LOCK_EX | cli.fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                cli.fcntl.flock(second, cli.fcntl.LOCK_EX | cli.fcntl.LOCK_NB)

    def test_archive_hashes_exact_bytes_even_if_path_changes(self):
        key = "c" * 32
        ready = Path(cli.env(self.c)["PRIVATE_STORE"]) / "ready"
        ready.mkdir(parents=True)
        blob = ready / key
        blob.write_bytes(b"original")
        row = f"{key}|8|{cli.digest(blob)}"
        with patch.object(cli, "sql", return_value=row):
            with tarfile.open(self.home / "test.tar", "w") as archive:
                add = archive.addfile

                def replace(member, reader):
                    blob.rename(ready / "old")
                    blob.write_bytes(b"switched")
                    add(member, reader)

                with patch.object(archive, "addfile", side_effect=replace):
                    cli.ready_files(self.c, archive)
            with tarfile.open(self.home / "test.tar") as archive:
                self.assertEqual(archive.extractfile(key).read(), b"original")
            with self.assertRaises(cli.Problem):
                cli.ready_files(self.c)
            ready.rename(ready.parent / "renamed")
            ready.symlink_to(ready.parent / "renamed")
            with self.assertRaises(OSError):
                cli.ready_files(self.c)

    def test_reject_changed_funnel_target_or_replaced_socket(self):
        import socket

        self.c["host"] = "print.lab.ts.net"
        directory = Path(cli.env(self.c)["GATEWAY_DIR"])
        directory.mkdir(parents=True, mode=0o700)
        path = directory / "app.sock"
        with (
            socket.socket(socket.AF_UNIX) as first,
            socket.socket(socket.AF_UNIX) as second,
            patch.object(cli, "node_host", return_value=self.c["host"]),
        ):
            first.bind(str(path))
            binding = cli.gateway_target(self.c)
            cli.save(self.home / self.c["project"] / "relay.json", 39000)
            address = self.c["host"] + ":443"
            route = {"Proxy": "http://127.0.0.1:80"}
            entry = {
                "AllowFunnel": {address: True},
                "Web": {address: {"Handlers": {"/": route}}},
            }
            status = {"Foreground": {"one": entry}}
            with self.assertRaises(cli.Problem):
                cli.verify_funnel(self.c, binding, status)
            route["Proxy"] = cli.relay_url(self.c)
            self.assertEqual(cli.verify_funnel(self.c, binding, status), "one")
            path.unlink()
            second.bind(str(path))
            with self.assertRaises(cli.Problem):
                cli.verify_funnel(self.c, binding, status)

    def test_restore_refuses_replacement_during_selection(self):
        directory = self.home / "backups"
        cli.private(directory)
        path = directory / "test.tar.age"
        cli.save(path, ["selected"])

        def select(_):
            cli.save(path, ["changed"])
            return "1"

        with (
            patch("builtins.input", side_effect=select),
            patch.object(cli, "restore_selected") as restore,
        ):
            with self.assertRaisesRegex(cli.Problem, "changed during selection"):
                cli.restore(self.c)
            restore.assert_not_called()

    def test_loopback_relay_uses_pinned_socket_and_stops_on_change(self):
        import asyncio
        import http.client
        import socket

        project = self.c["project"]
        folder = self.home / project
        folder.mkdir()
        directory = folder / "gateway"
        cli.private(directory)
        path = directory / "app.sock"
        client = folder / "mock-tailscale"
        client.write_text(
            '#!/bin/sh\n[ "$1" = funnel ] && [ "$2" = --https=443 ] || exit 1\necho "$3" > "$0.url"\nexec sleep 15\n'
        )
        client.chmod(0o700)

        def request():
            port = cli.read(folder / "relay.json")
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                conn.request("GET", "/api/v1/health")
                return conn.getresponse().read()
            finally:
                conn.close()

        async def exercise():
            async def respond(reader, writer):
                await reader.readuntil(b"\r\n\r\n")
                writer.write(
                    b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"
                )
                await writer.drain()
                writer.close()

            async with await asyncio.start_unix_server(respond, str(path)):
                _, dev, ino = cli.gateway_target(self.c)
                task = asyncio.create_task(cli.relay(project, dev, ino, str(client)))
                try:
                    url = folder / "mock-tailscale.url"
                    for _ in range(100):
                        if url.exists() and url.stat().st_size:
                            break
                        await asyncio.sleep(0.02)
                    self.assertEqual(url.read_text().strip(), cli.relay_url(self.c))
                    self.assertEqual(await asyncio.to_thread(request), b"ok")
                    with socket.socket(socket.AF_UNIX) as other:
                        path.unlink()
                        other.bind(str(path))
                        with self.assertRaisesRegex(cli.Problem, "Gateway changed"):
                            await asyncio.wait_for(task, 3)
                finally:
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)

        asyncio.run(exercise())

    def test_registration_preserves_owner_and_invitations(self):
        self.c["host"] = "print.lab.ts.net"
        folder = self.home / self.c["project"]
        folder.mkdir()
        (folder / "initialized").touch()
        cli.save(cli.CONFIG, self.c)
        with (
            patch.object(cli, "node_host", return_value=self.c["host"]),
            patch.object(cli, "compose") as compose,
            patch.object(cli, "agree", return_value=True),
            patch.object(cli, "stop"),
            patch.object(cli, "start") as start,
        ):
            cli.dispatch("public")
            compose.assert_called_once_with(self.c, "build", "api", show=True)
            updated = start.call_args.args[0]
            self.assertEqual(cli.env(updated)["SIMULATION_TESTERS"], "public")
            self.assertEqual(cli.env(updated)["OWNER_TELEGRAM_IDS"], "12")
            self.assertEqual(updated["project"], self.c["project"])
            cli.save(cli.CONFIG, updated)
            cli.dispatch("invite-only")
            self.assertEqual(
                cli.env(cli.read(cli.CONFIG))["SIMULATION_TESTERS"], "12,345"
            )
            start.side_effect = cli.Problem("menu failed")
            with self.assertRaises(cli.Problem):
                cli.dispatch("public")
            self.assertEqual(cli.read(cli.CONFIG)["registration"], "invite-only")

    @unittest.skipUnless(shutil.which("docker"), "Docker Compose needed")
    def test_public_compose_protects_owner_and_gates(self):
        config = json.loads(
            cli.compose(
                dict(self.c, registration="public"), "config", "--format", "json"
            )
        )
        for name in ("api", "bot"):
            settings = config["services"][name]["environment"]
            self.assertEqual(settings["SIMULATION_TESTERS"], "public")
            self.assertEqual(settings["OWNER_TELEGRAM_IDS"], "12")
            self.assertEqual(settings["SIMULATION_MODE"], "true")
            for flag in (
                "LIVE_PAYMENTS_ENABLED",
                "BINDING_QUOTES_ENABLED",
                "REAL_PRINTING_ENABLED",
                "DEVELOPMENT_AUTH_ENABLED",
            ):
                self.assertEqual(settings[flag], "false")
        with self.assertRaises(cli.Problem):
            cli.env(dict(self.c, registration="unknown"))

    def test_absolute_launcher_from_elsewhere(self):
        p = subprocess.run(
            [cli.ROOT / "3dps", "--help"],
            cwd=self.home,
            capture_output=True,
            check=True,
        )
        self.assertIn(b"setup", p.stdout)

    def test_preserve_settings_and_permissions(self):
        cli.save(cli.CONFIG, self.c)
        self.assertEqual(cli.CONFIG.stat().st_mode & 0o777, 0o600)
        with (
            patch.object(cli, "doctor"),
            patch.object(cli, "configure") as ask,
            patch.object(cli, "setup") as setup,
        ):
            cli.dispatch("setup")
            setup.assert_called_once_with(self.c)
            ask.assert_not_called()
        cli.CONFIG.chmod(0o644)
        with self.assertRaises(cli.Problem):
            cli.dispatch("status")

    def test_injection_and_invalid_values(self):
        for key, value in [
            ("token", "x\nAPP_ENV=production"),
            ("ids", "12,-2"),
            ("project", "../db"),
            ("password", "test"),
            ("host", "print.lab.ts.net.example"),
        ]:
            with self.subTest(key=key), self.assertRaises(cli.Problem):
                cli.validate(self.c | {key: value})

    def test_ambient_configuration_is_not_inherited(self):
        with patch.dict(
            os.environ,
            {
                "DOCKER_HOST": "tcp://remote:1",
                "M14_SYNTHETIC_FIXTURES": "1",
                "LIVE_PAYMENTS_ENABLED": "true",
            },
        ):
            settings = cli.env(self.c)
            for key in (
                "DOCKER_HOST",
                "M14_SYNTHETIC_FIXTURES",
                "LIVE_PAYMENTS_ENABLED",
            ):
                self.assertNotIn(key, settings)
            with patch.object(cli, "port", return_value=54321):
                self.assertNotIn(self.c["token"], str(cli.host_env(self.c)))

    @unittest.skipUnless(shutil.which("docker"), "Docker Compose needed")
    def test_real_compose_model(self):
        config = json.loads(cli.compose(self.c, "config", "--format", "json"))
        services = config["services"]
        self.assertEqual(
            Path(services["db"]["build"]["context"]), cli.ROOT / "deploy/postgres"
        )
        self.assertEqual(services["bot"]["image"], services["api"]["image"])
        self.assertEqual(services["bot"]["command"], ["python", "-m", "telegram_bot"])
        for name in ("api", "bot"):
            s = services[name]
            self.assertFalse(s.get("ports"))
            self.assertEqual(s["environment"]["SIMULATION_TESTERS"], self.c["ids"])
            self.assertEqual(s["environment"]["SIMULATION_MODE"], "true")
            for flag in (
                "DEVELOPMENT_AUTH_ENABLED",
                "LIVE_PAYMENTS_ENABLED",
                "REAL_PRINTING_ENABLED",
                "AUTO_QUOTE_ENABLED",
                "BINDING_QUOTES_ENABLED",
            ):
                self.assertEqual(s["environment"][flag], "false")
        for name in ("db", "gateway"):
            self.assertEqual(services[name]["ports"][0]["host_ip"], "127.0.0.1")
        self.assertNotIn("docker.sock", str(services))
        self.assertEqual(set(services), {"db", "api", "bot", "gateway"})
        self.assertTrue(
            config["volumes"]["development_db"]["name"].startswith(
                self.c["project"] + "_"
            )
        )

    @unittest.skipUnless(shutil.which("docker"), "Docker Compose needed")
    def test_disposable_postgres_is_loopback_only_and_ephemeral(self):
        for port, database in (("", "3dps_test_staging"), ("55467", "3dps_test_m14")):
            with self.subTest(port=port):
                output = subprocess.check_output(
                    [
                        *cli.DOCKER,
                        "compose",
                        "--env-file",
                        "/dev/null",
                        "-f",
                        "deploy/staging/compose.yaml",
                        "config",
                        "--format",
                        "json",
                    ],
                    cwd=cli.ROOT,
                    env={
                        **os.environ,
                        "M14_TEST_PASSWORD": "test-only",
                        "M14_TEST_PORT": port,
                        "M14_TEST_DATABASE": database,
                    },
                    text=True,
                )
                services = json.loads(output)["services"]
                self.assertEqual(set(services), {"postgres"})
                db = services["postgres"]
                self.assertEqual(
                    Path(db["build"]["context"]), cli.ROOT / "deploy/postgres"
                )
                self.assertEqual(db["environment"]["POSTGRES_DB"], database)
                self.assertFalse(db.get("volumes"))
                self.assertTrue(
                    any(
                        mount.startswith("/var/lib/postgresql/data:")
                        for mount in db["tmpfs"]
                    )
                )
                (endpoint,) = db["ports"]
                self.assertEqual(endpoint["host_ip"], "127.0.0.1")
                self.assertEqual(endpoint.get("published", ""), port)

    def test_no_publication_when_preflight_fails(self):
        with (
            patch.object(cli, "agree", return_value=True),
            patch.object(cli, "security", side_effect=cli.Problem),
            patch.object(cli, "compose") as call,
        ):
            with self.assertRaises(cli.Problem):
                cli.start(self.c, funnel="print.lab.ts.net")
            call.assert_not_called()

    def test_private_start_reuses_profile_without_bot(self):
        worker = "sha256:" + "a" * 64
        with (
            patch.object(cli, "security", return_value=worker),
            patch.object(cli, "stop"),
            patch.object(cli, "db"),
            patch.object(cli, "private"),
            patch.object(cli, "run"),
            patch.object(cli.time, "sleep"),
            patch.object(cli, "compose") as compose,
            patch.object(cli, "sql", return_value="4|" + worker),
            patch.object(cli, "controller") as controller,
            patch.object(cli, "healthy", return_value=True),
        ):
            cli.start(self.c)
            controller.assert_called_once_with(
                self.c, "--seed-image", worker, "--profile-revision", "4"
            )
            self.assertFalse(any("bot" in call.args for call in compose.call_args_list))

    def test_security_checks_only_application_images(self):
        cli.save(cli.CONFIG, self.c)
        with (
            patch.object(cli, "image", side_effect=lambda tag: tag) as image,
            patch.object(cli, "run") as run,
        ):
            cli.dispatch("security")
        project = self.c["project"]
        self.assertCountEqual(
            [call.args[0] for call in image.call_args_list],
            [project + "-" + name for name in ("worker", "api", "db", "gateway")],
        )
        release, gateway = run.call_args_list
        self.assertEqual(release.args[0], ["bash", "deploy/staging/release-check.sh"])
        for variable, name in (
            ("M06_TEST_WORKER_IMAGE", "worker"),
            ("M14_API_IMAGE", "api"),
            ("M14_DB_IMAGE", "db"),
        ):
            self.assertEqual(release.kwargs["env"][variable], project + "-" + name)
        self.assertEqual(gateway.args[0][:2], ["trivy", "image"])
        self.assertEqual(
            gateway.args[0][-5:],
            ["--severity", "HIGH,CRITICAL", "--exit-code", "1", project + "-gateway"],
        )

    def test_restore_files_are_private_even_with_permissive_umask(self):
        source = self.home / "a.tar"
        names = ["db.dump", "identity", "0" * 32]
        with tarfile.open(source, "w") as archive:
            for name in names:
                archive.addfile(tarfile.TarInfo(name), io.BytesIO())
        old = os.umask(0o022)
        try:
            cli.unpack(source, self.home)
        finally:
            os.umask(old)
        for name in names:
            self.assertEqual((self.home / name).stat().st_mode & 0o777, 0o600)

    def test_restore_rejects_paths_links_and_duplicates(self):
        for name, mode in [
            ("../outside", tarfile.REGTYPE),
            ("db.dump", tarfile.SYMTYPE),
            ("db.dump", tarfile.REGTYPE),
        ]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory)
                with tarfile.open(path / "a.tar", "w") as archive:
                    archive.addfile(tarfile.TarInfo("db.dump"), io.BytesIO())
                    entry = tarfile.TarInfo(name)
                    entry.type = mode
                    archive.addfile(entry, io.BytesIO())
                with self.assertRaises(cli.Problem):
                    cli.unpack(path / "a.tar", path)

    def test_setup_creates_storage_and_keeps_existing_secret(self):
        cli.save(cli.CONFIG, self.c)
        with (
            patch.object(cli, "compose"),
            patch.object(cli, "run"),
            patch.object(cli, "start"),
            patch.object(cli, "stop"),
        ):
            for _ in range(2):
                cli.setup(self.c)
                for name in ("jobs", "uploads"):
                    folder = self.home / self.c["project"] / name
                    self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
            self.assertEqual(cli.read(cli.CONFIG), self.c)

    def test_funnel_failure_stops_stack_before_bot(self):
        worker = "sha256:" + "1" * 64
        with (
            patch.object(cli, "agree", return_value=True),
            patch.object(cli, "security", return_value=worker),
            patch.object(cli, "stop") as stop,
            patch.object(cli, "publish_funnel", side_effect=cli.Problem("down")),
            patch.object(cli, "db"),
            patch.object(cli, "private"),
            patch.object(cli, "run"),
            patch.object(cli, "compose") as compose,
            patch.object(cli, "sql", return_value=""),
            patch.object(cli, "controller"),
            patch.object(cli, "wait_for"),
        ):
            with self.assertRaisesRegex(cli.Problem, "down"):
                cli.start(self.c, funnel="print.lab.ts.net")
            self.assertEqual(stop.call_count, 2)
            self.assertFalse(any("bot" in call.args for call in compose.call_args_list))

    def test_snapshot_and_distinct_restore_target(self):
        # Exercise the real archive, selection and integrity code with stand-ins for age and Postgres.
        folder = self.home / self.c["project"]
        ready = folder / "uploads" / "ready"
        ready.mkdir(parents=True)
        key = "d" * 32
        blob = ready / key
        blob.write_bytes(b"fixture")
        cli.save(cli.CONFIG, self.c)

        def fake_run(args, **kwargs):
            self.assertEqual(args[0], "age")
            if "stdin" in kwargs:
                with args[-1].open("wb") as out:
                    shutil.copyfileobj(kwargs["stdin"], out)
            else:
                shutil.copyfile(args[-1], args[-2])
                args[-2].chmod(0o600)

        def fake_compose(config, *args, **kwargs):
            if "pg_dump" in args:
                kwargs["stdout"].write(b"synthetic dump")
            if "pg_restore" in args:
                self.assertNotEqual(config["project"], self.c["project"])
                self.assertIn("--single-transaction", args)
                self.assertEqual(kwargs["stdin"].read(), b"synthetic dump")

        def fake_sql(config, statement):
            if "uploaded_files" in statement:
                return f"{key}|7|{cli.digest(blob)}"
            return "revision"

        with (
            patch.object(cli, "stop"),
            patch.object(cli, "db"),
            patch.object(cli, "compose", side_effect=fake_compose),
            patch.object(cli, "run", side_effect=fake_run),
            patch.object(cli, "sql", side_effect=fake_sql) as query,
            patch("builtins.input", side_effect=["1", "y", "y"]),
        ):
            cli.backup(self.c)
            cli.restore(self.c)
            restored = cli.read(cli.CONFIG)
            self.assertNotEqual(restored["password"], self.c["password"])
            self.assertTrue(
                any("UPDATE sessions" in call.args[1] for call in query.call_args_list)
            )
            self.assertEqual(
                (
                    self.home / restored["project"] / "uploads" / "ready" / key
                ).read_bytes(),
                blob.read_bytes(),
            )
            self.assertEqual(cli.read(folder / "previous.json"), self.c)
