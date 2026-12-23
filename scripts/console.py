"""Local Linux simulation console. No third-party packages needed for the launcher."""

import argparse
import asyncio
import fcntl
import getpass
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / ".local" / "console"
CONFIG = HOME / "settings.json"
PYTHON = ROOT / "backend/.venv/bin/python"
DOCKER = ["docker", "--host=unix:///var/run/docker.sock"]
TOOLS = {"docker": "docker", "uv": "uv", "age": "age", "git": "git", "trivy": "trivy"}
COMMANDS = {
    "setup": "First installation / rebuild",
    "start": "Start simulation",
    "stop": "Stop services",
    "restart": "Restart simulation",
    "status": "Service status",
    "telegram": "Configure dedicated test bot and invitations",
    "tunnel": "Launch Telegram test with a new temporary HTTPS URL",
    "funnel": "Enable stable Tailscale HTTPS, bot menu and reboot startup",
    "backup": "Encrypted local backup (stops services)",
    "restore": "Restore into fresh storage",
    "update": "Back up and update from GitHub",
    "doctor": "Check host prerequisites",
    "logs": "Recent service logs",
    "security": "Scan images and test worker isolation",
    "public": "Allow all verified Telegram customers on the existing Funnel",
    "invite-only": "Restrict customers to the saved invitation list",
}


class Problem(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Problem(message)


def agree(question):
    return input(question + " [y/N] ").strip().lower() in {"y", "yes"}


def private(path):
    path.mkdir(mode=0o700, exist_ok=True)
    require(
        not path.is_symlink()
        and path.stat().st_uid == os.getuid()
        and not path.stat().st_mode & 0o077,
        f"Expected private owner-only directory: {path}",
    )


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


@contextmanager
def open_checked(path, *, lock=False, owner_only=True):
    # Walk from the private console root using directory descriptors. Never
    # follow a replacement symlink or wait on a substituted FIFO.
    parts = path.relative_to(HOME).parts
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(HOME, flags)
    try:
        for part in parts[:-1]:
            require(part != "..", "Unsafe console path")
            child = os.open(part, flags, dir_fd=parent)
            os.close(parent)
            parent = child
        mode = os.O_RDWR | os.O_CREAT if lock else os.O_RDONLY
        fd = os.open(
            parts[-1], mode | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=parent
        )
    finally:
        os.close(parent)
    with os.fdopen(fd, "r+b" if lock else "rb") as stream:
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and info.st_uid == os.getuid()
            and not info.st_mode & (0o077 if owner_only else 0o022),
            f"Missing or insecure file: {path}",
        )
        yield stream


def read(path):
    with open_checked(path) as stream:
        return json.load(stream)


def validate(c):
    require(re.fullmatch(r"sim[0-9a-f]{16}", c["project"]), "Invalid local project")
    require(
        c.get("registration", "invite-only") in ("public", "invite-only"),
        "Invalid registration mode",
    )
    for key in ("password", "secret"):
        require(re.fullmatch("[0-9a-f]{64}", c[key]), "Invalid local secret")
    require(
        re.fullmatch(r"[1-9][0-9]{4,18}:[a-zA-Z0-9_-]{30,100}", c["token"]),
        "Invalid bot token format",
    )
    require(
        all(
            re.fullmatch("[1-9][0-9]{0,18}", x) and int(x) < 2**63
            for x in c["ids"].split(",")
        ),
        "Use comma-separated numeric Telegram IDs",
    )
    require(
        c["host"] == "localhost"
        or funnel_domain(c["host"])
        or re.fullmatch(r"[a-z0-9-]+\.trycloudflare\.com", c["host"]),
        "Invalid tunnel host",
    )
    return c


def configure(old):
    require(
        sys.stdin.isatty(), "Use a private interactive terminal to enter credentials."
    )
    token = getpass.getpass("Dedicated BotFather test token (hidden): ").strip()
    owner = input("Your numeric Telegram user ID: ").strip()
    require(owner.isdecimal(), "Enter one owner ID")
    testers = input("Invited customer IDs, comma separated (optional): ").replace(
        " ", ""
    )
    c = dict(
        old
        or {"project": "sim" + secrets.token_hex(8), "password": secrets.token_hex(32)}
    )
    if old:
        require(
            owner == old["ids"].split(",")[0]
            and token.split(":")[0] == old["token"].split(":")[0],
            "Keep this database paired with its original owner and bot.",
        )
    c.update(
        token=token,
        ids=owner + ("," + testers if testers else ""),
        secret=secrets.token_hex(32),
        host="localhost",
        registration="invite-only",
    )
    validate(c)
    if old:
        stop(old)
    save(CONFIG, c)
    return c


def run(args, *, env=None, show=False, check=True, stdin=None, stdout=None):
    result = subprocess.run(
        args,
        check=False,
        cwd=ROOT,
        env=env,
        stdin=stdin,
        stdout=stdout if stdout is not None or show else subprocess.PIPE,
        stderr=None if show else subprocess.PIPE,
    )
    if check and result.returncode:
        raise Problem(
            f"{Path(args[0]).name} failed (exit {result.returncode}). Run ./3dps doctor or logs."
        )
    return (result.stdout or b"").decode(errors="replace").strip()


def env(c):
    validate(c)
    return {
        k: os.environ[k]
        for k in ("HOME", "USER", "PATH", "XDG_RUNTIME_DIR", "LANG")
        if k in os.environ
    } | {
        "POSTGRES_PASSWORD": c["password"],
        "SESSION_SECRET": c["secret"],
        "BOT_TOKEN": c["token"],
        "OWNER_TELEGRAM_IDS": c["ids"].split(",")[0],
        "SIMULATION_TESTERS": "public"
        if c.get("registration") == "public"
        else c["ids"],
        "PUBLIC_BASE_URL": "https://" + c["host"],
        "TEST_HOST": c["host"],
        "LOCAL_UID": str(os.getuid()),
        "LOCAL_GID": str(os.getgid()),
        "GATEWAY_DIR": str(HOME / c["project"] / "gateway"),
        "PRIVATE_STORE": str(HOME / c["project"] / "uploads"),
    }


def compose(c, *args, **kwargs):
    return run(
        [
            *DOCKER,
            "compose",
            "--env-file",
            "/dev/null",
            "-f",
            "compose.console.yaml",
            "-p",
            c["project"],
            *args,
        ],
        env=env(c),
        **kwargs,
    )


def prerequisites():
    missing = [pkg for cmd, pkg in TOOLS.items() if not shutil.which(cmd)]
    for plugin in ("compose", "buildx"):
        if "docker" in missing or not run([*DOCKER, plugin, "version"], check=False):
            missing.append("docker-" + plugin)
    return missing


def doctor(install=False):
    print(
        "Simulation only. Local Linux Docker Engine, Compose v2 and a systemd user session."
    )
    missing = prerequisites()
    if (
        missing
        and install
        and shutil.which("pacman")
        and agree("Install via pacman: " + " ".join(missing) + "?")
    ):
        run(["sudo", "pacman", "-S", "--needed", *missing], show=True)
        missing = prerequisites()
    require(not missing, "Install missing host packages: " + ", ".join(missing))
    require(os.getuid() != 0, "Run as your regular desktop user.")
    require(
        shutil.which("systemd-run") and shutil.which("systemctl"),
        "systemd user services required",
    )
    run(["systemctl", "--user", "show", "-p", "Version"], stdout=subprocess.DEVNULL)
    if (
        install
        and not Path("/var/run/docker.sock").exists()
        and agree("Start Docker with systemctl?")
    ):
        run(["sudo", "systemctl", "start", "docker"], show=True)
    info = run(
        [
            *DOCKER,
            "info",
            "--format",
            "{{.CgroupVersion}} {{.CgroupDriver}} {{json .SecurityOptions}}",
        ],
        check=False,
    )
    require(
        info,
        "Start the system Docker daemon and grant your trusted operator access to its socket.",
    )
    require(
        info.startswith("2 ") and "none" not in info and "rootless" not in info,
        "This launcher requires local system Docker with cgroup v2 enforcement.",
    )
    require(
        "," not in str(ROOT),
        "Docker bind mounts require a checkout path without commas",
    )
    print(
        "Host checks passed. Free checkout space:",
        shutil.disk_usage(ROOT).free // 2**30,
        "GiB",
    )


def unit(c):
    return "3dps-" + c["project"] + ".service"


def funnel_domain(host):
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    return re.fullmatch(rf"{label}\.{label}\.ts\.net", host)


def node_host():
    status = json.loads(run(["tailscale", "status", "--json"]))
    host = status["Self"]["DNSName"].removesuffix(".").lower()
    require(
        status["BackendState"] == "Running" and funnel_domain(host),
        "Sign into Tailscale and enable MagicDNS, HTTPS and Funnel.",
    )
    return host


def funnel_unit(c):
    return "3dps-funnel-" + c["project"] + ".service"


def boot_path(c):
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "systemd/user" / ("3dps-boot-" + c["project"] + ".service")


def boot_text(c):
    # systemd parses quotes, backslashes, specifiers and environment references.
    def quote(value):
        require(value.isprintable() and "$" not in value, "Unsafe startup path")
        return (
            '"'
            + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
            + '"'
        )

    path = ":".join(p for p in os.environ["PATH"].split(":") if p.startswith("/"))
    return f"""[Unit]
Description=3DPS simulation Funnel startup
StartLimitIntervalSec=1800
StartLimitBurst=8

[Service]
Type=oneshot
UMask=0077
Environment={quote("PATH=" + path)}
ExecStart={quote(sys.executable)} -IB {quote(str(Path(__file__).resolve()))} _boot {c["project"]} {c["host"]}
TimeoutStartSec=0
Restart=on-failure
RestartSec=45s

[Install]
WantedBy=default.target
"""


def enable_boot(c):
    path = boot_path(c)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        f.write(boot_text(c))
    os.replace(f.name, path)
    run(["systemctl", "--user", "daemon-reload"])
    run(["systemctl", "--user", "enable", path.name])


def disable_boot(c):
    path = boot_path(c)
    if path.exists():
        run(["systemctl", "--user", "disable", "--now", path.name])
        path.unlink()
        run(["systemctl", "--user", "daemon-reload"])


def prepare_funnel():
    require(
        agree(
            "Publish the simulation via Tailscale Funnel, update the test bot menu and enable startup after reboot?"
        ),
        "Cancelled",
    )
    if not shutil.which("tailscale"):
        if shutil.which("pacman"):
            run(["sudo", "pacman", "-S", "--needed", "tailscale"], show=True)
        elif shutil.which("apt-get"):
            run(["sudo", "apt-get", "install", "tailscale"], show=True, check=False)
        require(
            shutil.which("tailscale"),
            "Install Tailscale from https://tailscale.com/download/linux and retry.",
        )
    run(
        [
            "sudo",
            "systemctl",
            "enable",
            "--now",
            "docker.service",
            "tailscaled.service",
        ],
        show=True,
    )
    if (
        json.loads(run(["tailscale", "status", "--json"], check=False) or "{}").get(
            "BackendState"
        )
        != "Running"
    ):
        run(["sudo", "tailscale", "up"], show=True)
    user = run(["id", "-un"])
    if agree(
        "Grant this trusted account Tailscale operator permissions? Skip if already configured."
    ):
        run(["sudo", "tailscale", "set", "--operator=" + user], show=True)
    run(["sudo", "loginctl", "enable-linger", user], show=True)
    return node_host()


def gateway_target(c):
    directory = Path(env(c)["GATEWAY_DIR"])
    private(directory)
    path = directory / "app.sock"
    try:
        info = path.lstat()
    except FileNotFoundError as error:
        raise Problem("Gateway socket missing. Rebuild with ./3dps setup.") from error
    require(
        stat.S_ISSOCK(info.st_mode)
        and info.st_uid == os.getuid()
        and len(os.fsencode(path)) < 108,
        "Invalid gateway socket or checkout path too long",
    )
    return "unix:" + str(path), info.st_dev, info.st_ino


async def relay_stream(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()


async def relay_connection(reader, writer, fd, slots):
    upstream = None
    try:
        if slots.locked():
            return
        async with slots, asyncio.timeout(150):
            peer, upstream = await asyncio.open_unix_connection(f"/proc/self/fd/{fd}")
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(relay_stream(reader, upstream))
                tasks.create_task(relay_stream(peer, writer))
    except* (OSError, TimeoutError):
        pass
    finally:
        if upstream:
            upstream.close()
        writer.close()


async def relay(project, device, inode, executable):
    # Tailscale operator mode permits HTTP on loopback, but requires root
    # for unix: targets. Pin the original socket for the whole session.
    require(re.fullmatch("sim[0-9a-f]{16}", project), "Invalid project")
    folder = HOME / project
    path = folder / "gateway/app.sock"
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        require(
            stat.S_ISSOCK(info.st_mode)
            and info.st_uid == os.getuid()
            and (info.st_dev, info.st_ino) == (int(device), int(inode)),
            "Gateway changed",
        )
        slots = asyncio.Semaphore(64)

        async def handle(reader, writer):
            await relay_connection(reader, writer, fd, slots)

        server = await asyncio.start_server(handle, "127.0.0.1", 0, reuse_address=False)
        async with server:
            port = server.sockets[0].getsockname()[1]
            save(folder / "relay.json", port)
            child = await asyncio.create_subprocess_exec(
                executable,
                "funnel",
                "--https=443",
                f"http://127.0.0.1:{port}",
                pass_fds=(server.sockets[0].fileno(),),
            )
            try:
                while child.returncode is None:
                    require(os.path.samestat(info, path.lstat()), "Gateway changed")
                    await asyncio.sleep(1)
                require(
                    child.returncode == 0,
                    "Tailscale Funnel exited. Check the user service journal.",
                )
            finally:
                if child.returncode is None:
                    child.terminate()
                    await child.wait()
    finally:
        os.close(fd)


def relay_url(c):
    port_number = read(HOME / c["project"] / "relay.json")
    require(
        type(port_number) is int and 1024 <= port_number <= 65535, "Invalid relay port"
    )
    return f"http://127.0.0.1:{port_number}"


def verify_funnel(c, binding, status=None):
    if status is None:
        status = json.loads(run(["tailscale", "serve", "status", "--json"])) or {}
    sessions = status.get("Foreground", {})
    require(
        len(sessions) == 1
        and not any(status.get(k) for k in ("Web", "TCP", "AllowFunnel")),
        "Funnel session changed",
    )
    session, entry = next(iter(sessions.items()))
    address = c["host"] + ":443"
    handlers = entry.get("Web", {}).get(address, {}).get("Handlers", {})
    require(
        entry.get("AllowFunnel") == {address: True}
        and set(handlers) == {"/"}
        and handlers["/"].get("Proxy") == relay_url(c)
        and node_host() == c["host"]
        and gateway_target(c) == binding,
        "Funnel destination changed",
    )
    return session


def publish_funnel(c):
    require(
        node_host() == c["host"], "Tailscale hostname changed. Run ./3dps funnel again."
    )
    existing = json.loads(run(["tailscale", "serve", "status", "--json"])) or {}
    require(
        not any(
            existing.get(key) for key in ("TCP", "Web", "Foreground", "AllowFunnel")
        ),
        "Existing Tailscale Serve or Funnel configuration. Use a dedicated node.",
    )
    binding = gateway_target(c)
    # Serialize foreground Funnel sessions across checkouts owned by this user.
    # The lock is held for the lifetime of the Tailscale process.
    runtime = Path("/run/user") / str(os.getuid())
    require(
        shutil.which("flock") and shutil.which("tailscale"),
        "Install util-linux and Tailscale.",
    )
    run(
        [
            "systemd-run",
            "--user",
            "--collect",
            "--unit",
            funnel_unit(c),
            shutil.which("flock"),
            "-n",
            "-F",
            str(runtime / "3dps-funnel.lock"),
            sys.executable,
            "-IB",
            Path(__file__).resolve(),
            "_relay",
            c["project"],
            str(binding[1]),
            str(binding[2]),
            shutil.which("tailscale"),
        ]
    )
    print(
        "For first-time Funnel authorization check: journalctl --user -u "
        + funnel_unit(c)
        + " -f",
        flush=True,
    )

    prompted = False
    since = str(int(time.time()) - 2)

    def ready():
        nonlocal prompted
        require(
            run(["systemctl", "--user", "is-active", funnel_unit(c)], check=False)
            in {"active", "activating"},
            "Funnel exited. Check journalctl --user -u " + funnel_unit(c) + " -n 20",
        )
        status = json.loads(run(["tailscale", "serve", "status", "--json"])) or {}
        if not status.get("Foreground") and not prompted and sys.stdin.isatty():
            output = run(
                [
                    "journalctl",
                    "--user",
                    "--no-pager",
                    "-o",
                    "cat",
                    "--since=@" + since,
                    "-u",
                    funnel_unit(c),
                    "-n",
                    "15",
                ],
                check=False,
            )
            link = re.search(
                r"https://login\.tailscale\.com/[a-zA-Z0-9_./?=&%-]+", output
            )
            if link:
                print("Approve Funnel in your browser:", link[0], flush=True)
                prompted = True
        if not status.get("Foreground"):
            return False
        session = verify_funnel(c, binding, status)
        return (binding, session) if public_ready(c) else False

    return wait_for(
        ready,
        180,
        "Funnel not ready. Check operator permissions, HTTPS and Funnel authorization.",
    )


def boot(project, host):
    c = validate(read(CONFIG))
    require(
        c["project"] == project
        and c["host"] == host
        and funnel_domain(host)
        and boot_path(c).is_file()
        and (HOME / project / "initialized").exists(),
        "Startup configuration changed. Run ./3dps funnel again.",
    )
    doctor()
    require(
        node_host() == host, "Tailscale hostname changed. Reconfirm with ./3dps funnel."
    )
    start(c, funnel=host, unattended=True)


def stop(c):
    disable_boot(c)
    stop_stack(c)


def stop_stack(c):
    name = funnel_unit(c)
    if run(["systemctl", "--user", "list-units", "--all", "--no-legend", name]):
        run(["systemctl", "--user", "stop", name])
    compose(c, "stop", "tunnel", "gateway", "bot", "api")
    name = unit(c)
    if run(["systemctl", "--user", "list-units", "--all", "--no-legend", name]):
        run(["systemctl", "--user", "stop", name])
    compose(c, "stop", "db")
    print("Simulation stopped. Storage retained.")


def port(c, service, internal):
    address = compose(c, "port", service, internal)
    require(
        re.fullmatch(r"127\.0\.0\.1:[0-9]{1,5}", address),
        "Expected a loopback-only port",
    )
    return int(address.split(":")[1])


def sql(c, statement):
    return compose(
        c,
        "exec",
        "-T",
        "db",
        "psql",
        "-XAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "3dps",
        "-d",
        "3dps_development",
        "-c",
        statement,
    )


def db(c):
    # Do not silently initialize a replacement cluster if storage disappeared.
    marker = HOME / c["project"] / "initialized"
    if marker.exists():
        run([*DOCKER, "volume", "inspect", c["project"] + "_development_db"])
    compose(c, "up", "-d", "--wait", "--wait-timeout", "90", "db")
    marker.touch(mode=0o600)


def host_env(c):
    # The controller needs the local database and staging paths, never the bot token.
    return {
        "PATH": os.environ["PATH"],
        "HOME": os.environ["HOME"],
        "PYTHONPATH": str(ROOT / "backend"),
        "APP_ENV": "staging",
        "STORAGE_ROOT": env(c)["PRIVATE_STORE"],
        "PUBLIC_BASE_URL": "https://localhost",
        "BOT_TOKEN": "unused-controller",
        "SESSION_SECRET": secrets.token_hex(32),
        "DATABASE_URL": f"postgresql+asyncpg://3dps:{c['password']}@127.0.0.1:{port(c, 'db', '5432')}/3dps_development",
    }


def controller(c, *args):
    command = [
        PYTHON,
        "backend/scripts/process_tasks.py",
        "--staging-root",
        HOME / c["project"] / "jobs",
        *args,
    ]
    if not args:
        os.chdir(ROOT)
        os.execve(PYTHON, command, host_env(c))
    run(command, env=host_env(c), stdout=subprocess.DEVNULL)


def image(tag):
    value = run([*DOCKER, "image", "inspect", "--format", "{{.Id}}", tag])
    require(re.fullmatch("sha256:[a-f0-9]{64}", value), "Image missing. Run setup.")
    return value


def security(c):
    project = c["project"]
    worker = image(project + "-worker")
    print(
        "Checking dependencies, image vulnerabilities and actual worker limits...",
        flush=True,
    )
    run(
        ["bash", "staging/release-check.sh"],
        env={
            "HOME": os.environ["HOME"],
            "PATH": os.environ["PATH"],
            "DOCKER_HOST": DOCKER[1][7:],
            "M14_API_IMAGE": image(project + "-api"),
            "M14_DB_IMAGE": image(project + "-db"),
            "M06_TEST_WORKER_IMAGE": worker,
        },
        show=True,
    )
    run(
        [
            "trivy",
            "image",
            "--scanners",
            "vuln",
            "--severity",
            "HIGH,CRITICAL",
            "--exit-code",
            "1",
            image(project + "-gateway"),
        ],
        show=True,
    )
    return worker


def scan_tunnel(c):
    spec = json.loads(compose(c, "config", "--format", "json"))
    ref = spec["services"]["tunnel"]["image"]
    require(
        re.fullmatch(r"cloudflare/cloudflared@sha256:[a-f0-9]{64}", ref),
        "Expected a pinned tunnel image",
    )
    run([*DOCKER, "pull", ref], show=True)
    run(
        [
            "trivy",
            "image",
            "--image-src",
            "docker",
            "--scanners",
            "vuln",
            "--severity",
            "HIGH,CRITICAL",
            "--exit-code",
            "1",
            image(ref),
        ],
        env={
            "PATH": os.environ["PATH"],
            "HOME": os.environ["HOME"],
            "DOCKER_HOST": DOCKER[1][7:],
        },
        show=True,
    )


def setup(c, funnel=None):
    if (HOME / c["project"] / "initialized").exists():
        require(
            Path(env(c)["PRIVATE_STORE"]).is_dir(),
            "Private store missing. Restore from backup.",
        )
        stop(c)
    private(HOME / c["project"])
    private(Path(env(c)["PRIVATE_STORE"]))
    private(HOME / c["project"] / "jobs")
    run(
        ["uv", "sync", "--project", "backend", "--frozen", "--python", "3.12"],
        show=True,
    )
    compose(c, "config", "--quiet")
    print(
        "Building database, API, production UI and sandbox. The initial build can take a while.",
        flush=True,
    )
    compose(c, "build", "db", "api", "gateway", show=True)
    run(
        [
            *DOCKER,
            "build",
            "-t",
            c["project"] + "-worker",
            "-f",
            "worker/Dockerfile",
            ".",
        ],
        show=True,
    )
    start(c, offer_tunnel=not funnel, funnel=funnel)


def wait_for(check, seconds, message):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            value = check()
            if value:
                return value
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(1)
    raise Problem(message)


def healthy(c):
    conn = http.client.HTTPConnection(
        "127.0.0.1", port(c, "gateway", "8080"), timeout=4
    )
    try:
        for path in ("/api/v1/health", "/app"):
            conn.request("GET", path)
            response = conn.getresponse()
            if response.status != 200 or not response.read():
                return False
        return True
    finally:
        conn.close()


def tunnel_host(c):
    output = compose(c, "logs", "--no-color", "tunnel")
    match = re.search(r"https://([a-z0-9-]+\.trycloudflare\.com)\s", output)
    return match[1] if match else None


def public_ready(c):
    conn = http.client.HTTPSConnection(validate(c)["host"], timeout=5)
    try:
        conn.request("GET", "/api/v1/health")
        response = conn.getresponse()
        return response.status == 200 and json.loads(response.read(1024)) == {
            "status": "ok"
        }
    except ValueError:
        return False
    finally:
        conn.close()


def start(c, public=False, offer_tunnel=False, *, funnel=None, unattended=False):
    if public:
        require(
            agree(
                "Expose the test gateway through Cloudflare and update your test bot menu?"
            ),
            "Cancelled",
        )
    worker = security(c)
    if offer_tunnel:
        public = agree(
            "Open a temporary public Cloudflare tunnel and update the dedicated Telegram test bot menu?"
        )
    if public:
        scan_tunnel(c)
    shutdown = stop_stack if unattended else stop
    shutdown(c)
    try:
        db(c)
        print("Applying migrations and checking simulation profiles...")
        compose(
            c, "run", "--rm", "--no-deps", "-T", "api", "alembic", "upgrade", "head"
        )
        revision, current = sql(
            c,
            "SELECT version, worker_image FROM slicer_profiles ORDER BY version DESC LIMIT 1",
        ).partition("|")[::2]
        if worker != current:
            require(not unattended, "Worker approval required. Run ./3dps setup.")
            require(
                agree(f"Approve simulation profiles for verified slicer {worker}?"),
                "Approval required",
            )
        controller(
            c,
            "--seed-image",
            worker,
            "--profile-revision",
            str(int(revision or 0) + (current != worker)),
        )
        c["host"] = funnel or "localhost"
        if public:
            compose(c, "up", "-d", "--force-recreate", "tunnel")
            c["host"] = wait_for(
                lambda: tunnel_host(c), 60, "Cloudflare did not issue a test URL."
            )
        save(CONFIG, c)
        private(Path(env(c)["GATEWAY_DIR"]))
        compose(c, "up", "-d", "api", "gateway")
        wait_for(lambda: healthy(c), 60, "Gateway or API failed readiness checks.")
        run(
            [
                "systemd-run",
                "--user",
                "--collect",
                "--unit",
                unit(c),
                "--property=UMask=0077",
                "--property=Restart=on-failure",
                "--property=RestartSec=5s",
                sys.executable,
                "-IB",
                Path(__file__).resolve(),
                "_controller",
                c["project"],
            ]
        )
        if funnel:
            binding, session = publish_funnel(c)
            require(
                verify_funnel(c, binding) == session,
                "Funnel replaced before bot startup",
            )
        elif public:
            wait_for(
                lambda: public_ready(c),
                60,
                "Temporary HTTPS gateway did not pass its health check.",
            )
        if public or funnel:
            compose(c, "up", "-d", "--force-recreate", "bot")
            wait_for(
                lambda: (
                    "simulation_menu_verified"
                    in compose(c, "logs", "--no-color", "bot")
                ),
                40,
                "Telegram did not confirm the menu. Verify the token and use a dedicated bot without a webhook.",
            )
        time.sleep(3)
        run(["systemctl", "--user", "is-active", unit(c)])
        if funnel:
            run(["systemctl", "--user", "is-active", funnel_unit(c)])
            require(
                verify_funnel(c, binding) == session,
                "Funnel replaced during menu update",
            )
        if public or funnel:
            require(
                "bot" in running(c) and (bool(funnel) or "tunnel" in running(c)),
                "Bot or tunnel exited. Check logs.",
            )
            if funnel and not unattended:
                enable_boot(c)
            print(
                "Open /start in the test bot. Mini App URL: https://"
                + c["host"]
                + "/app"
            )
        else:
            print(
                "Private services ready. Use ./3dps tunnel for Telegram authentication."
            )
    except BaseException:
        shutdown(c)
        raise


def running(c):
    return compose(c, "ps", "--services", "--status", "running").splitlines()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class HashingReader:
    def __init__(self, stream):
        self.stream = stream
        self.hash = hashlib.sha256()

    def read(self, size):
        data = self.stream.read(size)
        self.hash.update(data)
        return data


def ready_files(c, archive=None):
    result = set()
    rows = sql(
        c,
        "SELECT storage_key,size_bytes,sha256 FROM uploaded_files WHERE storage_state='ready'",
    )
    for line in rows.splitlines():
        key, length, checksum = line.split("|")
        require(re.fullmatch("[a-f0-9]{32}", key), "Unexpected stored filename")
        path = Path(env(c)["PRIVATE_STORE"]) / "ready" / key
        with open_checked(path, owner_only=False) as stream:
            info = os.fstat(stream.fileno())
            require(info.st_size == int(length), "Unexpected upload length")
            reader = HashingReader(stream)
            if archive is not None:
                member = tarfile.TarInfo(key)
                member.size = info.st_size
                member.mode = 0o600
                archive.addfile(member, reader)
            else:
                while reader.read(1024 * 1024):
                    pass
            require(
                reader.hash.hexdigest() == checksum and not stream.read(1),
                "Missing or inconsistent ready upload",
            )
        result.add(key)
    return result


def backup(c):
    stop(c)
    private(HOME / "backups")
    name = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3) + ".tar.age"
    dest = HOME / "backups" / name
    print(
        "Choose a backup passphrase and keep it separately. You will verify it before completion."
    )
    with tempfile.TemporaryDirectory(dir=HOME) as folder:
        work = Path(folder)
        db(c)
        try:
            with (work / "db.dump").open("xb") as output:
                compose(
                    c,
                    "exec",
                    "-T",
                    "db",
                    "pg_dump",
                    "-Fc",
                    "--no-owner",
                    "--no-privileges",
                    "-U",
                    "3dps",
                    "3dps_development",
                    stdout=output,
                )
            save(
                work / "identity",
                [
                    c["ids"].split(",")[0],
                    c["token"].split(":")[0],
                    sql(c, "SELECT version_num FROM alembic_version"),
                ],
            )
            with tarfile.open(work / "data.tar", "w") as archive:
                for filename in ("identity", "db.dump"):
                    archive.add(work / filename, arcname=filename)
                ready_files(c, archive)
        finally:
            compose(c, "stop", "db")
        run(["age", "-p", "-o", work / name, work / "data.tar"], show=True)
        run(["age", "-d", "-o", work / "check", work / name], show=True)
        require(
            digest(work / "check") == digest(work / "data.tar"),
            "Backup verification failed",
        )
        os.link(work / name, dest)
    print("Verified encrypted simulation backup:", dest)


def unpack(source, directory):
    seen = set()
    with tarfile.open(source, "r:") as archive:
        for member in archive:
            key = member.name
            require(
                member.isfile()
                and key not in seen
                and (
                    key in {"db.dump", "identity"} or re.fullmatch("[0-9a-f]{32}", key)
                ),
                "Unsafe or duplicate backup entry",
            )
            seen.add(key)
            stream = archive.extractfile(member)
            fd = os.open(directory / key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with stream, os.fdopen(fd, "wb") as out:
                shutil.copyfileobj(stream, out)
    require({"db.dump", "identity"} <= seen, "Incomplete backup")
    return seen - {"identity", "db.dump"}


def restore(c):
    choices = sorted((HOME / "backups").glob("*.tar.age"), reverse=True)
    require(choices, "No simulation backups found")
    snapshots = [path.lstat() for path in choices]
    for number, path in enumerate(choices, 1):
        print(number, path.name)
    index = int(input("Backup number: "))
    require(1 <= index <= len(choices), "No such backup")
    source = choices[index - 1]
    with open_checked(source) as encrypted:
        selected = snapshots[index - 1]
        info = os.fstat(encrypted.fileno())
        require(
            os.path.samestat(selected, info)
            and selected.st_ctime_ns == info.st_ctime_ns,
            "Backup changed during selection",
        )
        restore_selected(c, encrypted)


def restore_selected(c, encrypted):
    require(
        agree(
            "Stop the simulation and restore this trusted backup into a separate project?"
        ),
        "Cancelled",
    )
    new = dict(
        c,
        project="sim" + secrets.token_hex(8),
        secret=secrets.token_hex(32),
        password=secrets.token_hex(32),
        host="localhost",
        registration="invite-only",
    )
    folder = HOME / new["project"]
    folder.mkdir(mode=0o700)
    private(folder / "uploads")
    private(folder / "jobs")
    ready = folder / "uploads/ready"
    private(ready)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        work = Path(tmp)
        run(["age", "-d", "-o", work / "data.tar"], stdin=encrypted, show=True)
        files = unpack(work / "data.tar", work)
        owner, bot, revision = read(work / "identity")
        require(
            owner == c["ids"].split(",")[0] and bot == c["token"].split(":")[0],
            "Backup belongs to a different simulation",
        )
        for key in files:
            (work / key).rename(ready / key)
        stop(c)
        compose(new, "build", "db", show=True)
        db(new)
        try:
            with (work / "db.dump").open("rb") as stream:
                compose(
                    new,
                    "exec",
                    "-T",
                    "db",
                    "pg_restore",
                    "--exit-on-error",
                    "--single-transaction",
                    "--no-owner",
                    "--no-privileges",
                    "-U",
                    "3dps",
                    "-d",
                    "3dps_development",
                    stdin=stream,
                )
            sql(new, "UPDATE sessions SET revoked_at=now() WHERE revoked_at IS NULL")
            require(
                sql(new, "SELECT version_num FROM alembic_version") == revision
                and set(ready_files(new)) == files,
                "Restore verification failed",
            )
        finally:
            compose(new, "stop", "db")
    save(folder / "recovered.json", new)
    if agree(
        "Verified isolated copy. Select it for the next setup? Review pending notifications before tunnel use."
    ):
        save(HOME / c["project"] / "previous.json", c)
        save(CONFIG, new)
        print(
            "Original retained. Run setup to build and start the recovered simulation privately."
        )


def registration(c, mode):
    require((HOME / c["project"] / "initialized").is_file(), "Run ./3dps funnel first.")
    host = c["host"]
    if mode == "public":
        require(
            funnel_domain(host) and node_host() == host,
            "Start your existing ./3dps funnel first.",
        )
        require(
            agree(
                "Allow any verified Telegram account to register as a simulation customer on this Funnel?"
            ),
            "Cancelled",
        )
        # Build only the shared API/bot image. Keep the existing app online if the build fails.
        compose(c, "build", "api", show=True)
    else:
        require(
            agree("Limit access to the saved owner and invitation list?"), "Cancelled"
        )
        stop(c)
    updated = dict(c, registration=mode)
    if mode == "invite-only":
        save(CONFIG, updated)
    # start checks the images before switching, persists the new mode and
    # verifies the Telegram menu. On failure never leave a public boot setting.
    try:
        start(updated, funnel=host if funnel_domain(host) else None)
    except BaseException:
        if mode == "public" and c.get("registration") != "public":
            save(CONFIG, c)
        raise
    print("Customer registration:", mode)


def dispatch(action):
    if action == "doctor":
        return doctor()
    if action in ("setup", "funnel"):
        doctor(install=True)
    if action == "telegram":
        return configure(validate(read(CONFIG)) if CONFIG.exists() else None)
    if not CONFIG.exists():
        require(action in ("setup", "funnel"), "Run ./3dps setup first")
        c = configure(None)
    else:
        c = validate(read(CONFIG))
    if action == "setup":
        setup(c)
    elif action in ("public", "invite-only"):
        registration(c, action)
    elif action == "funnel":
        host = prepare_funnel()
        if not (HOME / c["project"] / "initialized").exists():
            setup(c, funnel=host)
        else:
            start(c, funnel=host)
    elif action == "status":
        print("Customer registration:", c.get("registration", "invite-only"))
        print(
            "Funnel startup:",
            run(["systemctl", "--user", "is-enabled", boot_path(c).name], check=False)
            or "off",
        )
        compose(
            c,
            "ps",
            "-a",
            "--format",
            "table {{.Service}}\t{{.State}}\t{{.Health}}",
            show=True,
        )
        print(
            "Controller:",
            run(["systemctl", "--user", "is-active", unit(c)], check=False)
            or "unavailable",
        )
        if "gateway" in running(c):
            print("API and UI:", "ready" if healthy(c) else "not ready")
            if (
                "tunnel" in running(c)
                or run(
                    ["systemctl", "--user", "is-active", funnel_unit(c)], check=False
                )
                == "active"
            ):
                print("Telegram URL: https://" + c["host"] + "/app")
    elif action == "logs":
        output = compose(
            c, "logs", "--no-color", "--tail", "50", "api", "gateway", "bot", "db"
        )
        for secret in (c["token"], c["password"], c["secret"]):
            output = output.replace(secret, "[redacted]")
        print("".join(ch for ch in output if ch.isprintable() or ch == "\n"))
    elif action == "security":
        security(c)
        scan_tunnel(c)
    elif action == "stop":
        stop(c)
    elif action in ("start", "restart", "tunnel"):
        doctor()
        start(c, public=action == "tunnel")
    elif action == "backup":
        backup(c)
    elif action == "restore":
        restore(c)
    elif action == "update":
        require(
            not run(["git", "status", "--porcelain"])
            and run(["git", "branch", "--show-current"]) == "MiniApp",
            "Update requires a clean MiniApp checkout.",
        )
        require(
            run(["git", "remote", "get-url", "origin"]).removesuffix(".git")
            in {
                "https://github.com/DaemionBladee/3DPS-MiniApp",
                "git@github.com:DaemionBladee/3DPS-MiniApp",
            },
            "Check the repository origin before updating",
        )
        run(["git", "fetch", "origin", "MiniApp"], show=True)
        target = run(["git", "rev-parse", "FETCH_HEAD"])
        if target == run(["git", "rev-parse", "HEAD"]):
            print("Already up to date.")
            return
        run(["git", "merge-base", "--is-ancestor", "HEAD", target])
        require(
            agree(f"Back up, fast-forward to {target} and rebuild privately?"),
            "Cancelled",
        )
        backup(c)
        run(["git", "merge", "--ff-only", target], show=True)
        os.execv(ROOT / "3dps", ["3dps", "setup"])


def main():
    os.umask(0o077)
    require(sys.version_info >= (3, 11), "Use Python 3.11 or newer.")
    if len(sys.argv) == 6 and sys.argv[1] == "_relay":
        asyncio.run(relay(*sys.argv[2:]))
        return
    if len(sys.argv) == 3 and sys.argv[1] == "_controller":
        c = validate(read(CONFIG))
        require(c["project"] == sys.argv[2], "Installation changed")
        controller(c)
        return
    parser = argparse.ArgumentParser(description="3DPS • Telegram simulation")
    parser.add_argument("action", choices=COMMANDS, nargs="?")
    startup = len(sys.argv) == 4 and sys.argv[1] == "_boot"
    args = parser.parse_args([] if startup else None)
    if not startup and not args.action:
        print("3DPS  |  SIMULATION ONLY")
        for i, label in enumerate(COMMANDS.values(), 1):
            print(f"{i:2}. {label}")
        choice = input(" 0. Exit\nSelect: ").strip()
        if choice == "0":
            return
        require(
            choice.isdecimal() and 1 <= int(choice) <= len(COMMANDS),
            "Unknown selection",
        )
        args.action = list(COMMANDS)[int(choice) - 1]
    if args.action == "doctor":
        return doctor()
    local = HOME.parent
    local.mkdir(exist_ok=True)
    require(
        not local.is_symlink()
        and local.stat().st_uid == os.getuid()
        and not local.stat().st_mode & 0o022,
        "Unsafe .local directory",
    )
    private(HOME)
    with open_checked(HOME / "lock", lock=True) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if startup:
            return boot(*sys.argv[2:])
        dispatch(args.action)


if __name__ == "__main__":
    try:
        main()
    except Problem as error:
        sys.exit(str(error))
    except (KeyboardInterrupt, EOFError):
        sys.exit("Cancelled.")
    except BlockingIOError:
        sys.exit("Another console operation is active.")
    except (OSError, KeyError, ValueError, TypeError, tarfile.TarError):
        sys.exit(
            "Check private settings, backup integrity, host dependencies and free space."
        )
