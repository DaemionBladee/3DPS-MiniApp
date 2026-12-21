"""Build a shell-free Python runtime with its full installed package inventory.

Both runtimes install system libraries into isolated apk roots.
"""

import argparse
import shutil
from pathlib import Path


def assemble(source: Path, target: Path, worker: bool) -> None:
    lib = Path("usr/local/lib")
    python = Path("usr/local")
    version = "python3.14" if worker else "python3.12"
    stdlib = python / "lib" / version
    if not (source / stdlib / "os.py").is_file():
        raise ValueError("Missing Python standard library")

    def copy(path: Path) -> None:
        dest = target / path
        if dest.exists():
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / path, dest)

    target.mkdir(parents=True, exist_ok=True)
    # The service uses PostgreSQL only. No package manager, compiler, shell,
    # interactive terminal, SQLite driver or GUI bindings are needed.
    excluded = {
        "site-packages",
        "__pycache__",
        "ensurepip",
        "idlelib",
        "tkinter",
        "turtledemo",
        "sqlite3",
        "curses",
        "test",
        "lib2to3",
    }
    if worker:
        # No TLS, database, INI parsing or tar extraction in the offline worker.
        # hashlib uses CPython's built-in SHA-256 implementation.
        excluded.update({"ssl.py", "configparser.py", "tarfile.py", "dist-packages"})
    for path in (source / stdlib).rglob("*"):
        relative = path.relative_to(source)
        if excluded.intersection(relative.parts) or not path.is_file():
            continue
        module = path.name.split(".")[0]
        if worker and module in {"_hashlib", "_ssl"}:
            continue
        if module in {
            "_lzma",
            "_uuid",
            "_sqlite3",
            "_tkinter",
            "_curses",
            "_curses_panel",
            "readline",
            "_gdbm",
            "_dbm",
        }:
            continue
        copy(relative)
    copy(python / "bin" / version)
    (target / python / "bin/python3").symlink_to(version)
    if not worker:
        (target / python / "bin/python").symlink_to(version)
    # Official Python images install the interpreter outside apk.
    # Keep its license, version and executable in the final filesystem.
    (target / lib).mkdir(parents=True, exist_ok=True)
    shared = f"lib{version}.so.1.0"
    shutil.copy2(source / python / "lib" / shared, target / lib / shared)

    (target / "tmp").mkdir(mode=0o1777, exist_ok=True)
    (target / "tmp").chmod(0o1777)
    (target / "etc").mkdir(exist_ok=True)
    (target / "etc/passwd").write_text("app:x:10001:10001:app:/nonexistent:/bin/false\n")
    (target / "etc/group").write_text("app:x:10001:\n")
    (target / "etc/nsswitch.conf").write_text("hosts: files dns\n")
    database = target / "lib/apk/db/installed"
    packages = {line[2:] for line in database.read_text().splitlines() if line.startswith("P:")}
    if "musl" not in packages:
        raise ValueError("Missing Alpine package inventory")
    if any((target / stdlib).rglob("libstdc++*.so*")):
        raise ValueError("Unexpected bundled C++ runtime")
    if worker:
        forbidden = {"busybox", "libssl3", "libcrypto3", "sqlite-libs", "systemd", "glibc"}
        if packages & forbidden:
            raise ValueError(f"Unexpected worker dependencies: {packages & forbidden}")
    print(f"Runtime includes {len(packages)} Alpine packages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["worker", "api"])
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source", type=Path, default=Path("/"))
    args = parser.parse_args()
    assemble(args.source, args.destination, args.kind == "worker")
