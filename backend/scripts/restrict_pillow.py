"""Remove unused ImageMath from project installs until CVE-2026-137940 is fixed."""

import argparse
import sys
import sysconfig
from importlib import invalidate_caches
from importlib.metadata import distributions
from importlib.util import find_spec
from pathlib import Path


def restrict(site: Path, *, check: bool) -> None:
    versions = [d.version for d in distributions(path=[str(site)], name="pillow")]
    if versions != ["13.0.0"]:
        raise RuntimeError(f"Reassess the ImageMath restriction for Pillow {versions}")
    package = site / "PIL"
    if package.is_symlink() or not (package / "Image.py").is_file():
        raise RuntimeError("Expected a local Pillow installation")
    for folder in (package, package / "__pycache__"):
        if folder.is_symlink():
            raise RuntimeError("Unexpected Pillow symlink")
        for pattern in ("ImageMath.*", "_imagingmath.*"):
            for path in folder.glob(pattern):
                if check:
                    raise RuntimeError(f"Unexpected ImageMath file {path.name}")
                path.unlink()
    invalidate_caches()
    sys.path.insert(0, str(site))
    for name in ("PIL.ImageMath", "PIL._imagingmath"):
        if find_spec(name) is not None:
            raise RuntimeError(f"{name} remains importable")
    print("Pillow 13.0.0 verified without ImageMath and _imagingmath (CVE-2026-137940)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--image", action="store_true", help="Target the Docker build root")
    args = parser.parse_args()
    if args.image:
        site = Path("/runtime/usr/local/lib/python3.12/site-packages")
    elif sys.prefix == sys.base_prefix:
        raise RuntimeError("Run inside the backend virtual environment")
    else:
        site = Path(sysconfig.get_path("platlib"))
    restrict(site, check=args.check)
