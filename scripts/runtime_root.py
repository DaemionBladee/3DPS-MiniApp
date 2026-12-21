"""Build a shell-free Debian runtime with its full installed package inventory.

Run only on trusted build inputs. Read the ELF dynamic sections without running
the applications. Every copied system library must map to a Debian package.
"""

import argparse
import re
import shutil
import subprocess
import sysconfig
from pathlib import Path


def assemble(source: Path, target: Path, worker: bool) -> None:
    arch = sysconfig.get_config_var("MULTIARCH")
    lib = Path("usr/lib") / arch
    python = Path("usr/local")
    version = "python3.14" if worker else "python3.12"
    stdlib = python / "lib" / version
    if not (source / stdlib / "os.py").is_file():
        raise ValueError("Missing Python standard library")
    system: set[Path] = set()

    def copy(path: Path, *, deb: bool = True) -> None:
        dest = target / path
        if dest.exists():
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / path, dest)
        if deb:
            system.add(path)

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
        copy(relative, deb=False)
    copy(python / "bin" / version, deb=False)
    (target / python / "bin/python3").symlink_to(version)
    if not worker:
        (target / python / "bin/python").symlink_to(version)
    # Official Python images install the interpreter outside dpkg.
    # Keep its license, version and executable in the final filesystem.
    (target / lib).mkdir(parents=True, exist_ok=True)
    shared = f"lib{version}.so.1.0"
    shutil.copy2(source / python / "lib" / shared, target / lib / shared)

    for link in ("lib", "lib64", "bin"):
        if (source / link).exists():
            (target / link).symlink_to("usr/" + link)
    for loader in (source / lib).glob("ld-linux*.so.*"):
        copy(loader.relative_to(source))
        (target / "usr/lib64").mkdir(exist_ok=True)
        (target / "usr/lib64" / loader.name).symlink_to(Path("../lib") / arch / loader.name)
        (target / "usr/lib" / loader.name).symlink_to(Path(arch) / loader.name)
    if worker:
        # Locally built CLI, with license and source information supplied by the builder.
        copy(Path("usr/bin/prusa-slicer"), deb=False)
        for notice in ("LICENSE", "copyright"):
            copy(Path("usr/share/doc/prusa-slicer") / notice, deb=False)
        # The worker launches Boost with LANG=C.UTF-8. glibc loads these
        # tables by path, independently of the ELF dependency graph.
        locale = source / "usr/lib/locale/C.utf8"
        if not locale.is_dir():
            raise ValueError("Missing worker UTF-8 locale")
        for table in locale.rglob("*"):
            if table.is_file():
                copy(table.relative_to(source))
        # Dynamic loading by TBB does not produce an ELF NEEDED record.
        copy(lib / "libtbbmalloc.so.2")
        copy(Path("usr/bin/env"))
        (target / "usr/share/PrusaSlicer").mkdir(parents=True, exist_ok=True)
        (target / "work").mkdir()
    else:
        # ctypes loads libseccomp by name. Include it even though ELF does not.
        copy(lib / "libseccomp.so.2")
        copy(Path("etc/ssl/certs/ca-certificates.crt"), deb=False)
    (target / "tmp").mkdir(mode=0o1777)
    (target / "tmp").chmod(0o1777)
    (target / "etc").mkdir(exist_ok=True)
    (target / "etc/passwd").write_text("app:x:10001:10001:app:/nonexistent:/bin/false\n")
    (target / "etc/group").write_text("app:x:10001:\n")
    (target / "etc/nsswitch.conf").write_text("hosts: files dns\n")
    copy(Path("usr/lib/os-release"))
    (target / "etc/os-release").symlink_to("../usr/lib/os-release")
    copy(Path("etc/debian_version"))

    # Treat wheel-bundled libraries as part of their signed wheel. Preserve
    # wheel metadata, paths and RPATHs. Resolve system SONAMEs recursively.
    pending = [
        p
        for p in target.rglob("*")
        if p.is_file() and not p.is_symlink() and (".so" in p.name or "bin" in p.parts)
    ]
    present = {p.name for p in pending}
    while pending:
        path = pending.pop()
        with path.open("rb") as handle:
            if handle.read(4) != b"\x7fELF":
                continue
        dynamic = subprocess.check_output(["readelf", "-d", str(path)], text=True)
        for name in re.findall(r"\(NEEDED\).*?\[([^]]+)\]", dynamic):
            if name in present:
                continue
            if Path(name).name != name:
                raise ValueError("Unexpected library path")
            copy(lib / name)
            present.add(name)
            pending.append(target / lib / name)

    database = Path("var/lib/dpkg")
    packages = {"base-files"}
    if not worker:
        packages.add("ca-certificates")
    for listing in (source / database / "info").glob("*.list"):
        owned = set()
        for line in listing.read_text().splitlines():
            path = Path(line.lstrip("/"))
            if path in system:
                owned.add(path)
        if not owned:
            continue
        packages.add(listing.stem.split(":")[0])
        system -= owned
        out = target / database / "info" / listing.name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(f"/{p}\n" for p in sorted(owned)))
    if system:
        raise ValueError(f"Untracked runtime files: {system}")
    if worker:
        forbidden = {"libsqlite3-0", "libssl3t64", "openssl-provider-legacy"}
        if packages & forbidden:
            raise ValueError(f"Unexpected offline dependencies: {packages & forbidden}")
    status = database / "status"
    records = []
    for record in (source / status).read_text().strip().split("\n\n"):
        name = record.splitlines()[0].removeprefix("Package: ")
        if name in packages:
            records.append(record)
            packages.remove(name)
            copyright_file = Path("usr/share/doc") / name / "copyright"
            if (source / copyright_file).is_file():
                copy(copyright_file, deb=False)
    if packages:
        raise ValueError(f"Missing package metadata: {packages}")
    (target / status).write_text("\n\n".join(records) + "\n")
    print(f"Runtime includes {len(records)} Debian packages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["worker", "api"])
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source", type=Path, default=Path("/"))
    args = parser.parse_args()
    assemble(args.source, args.destination, args.kind == "worker")
