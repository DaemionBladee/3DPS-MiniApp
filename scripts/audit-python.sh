#!/bin/sh
# The published Pillow wheel still contains ImageMath. Only accept its
# version-based finding after verifying removal in the tested install.
set -eu
backend/.venv/bin/python -IB backend/scripts/restrict_pillow.py --check
grep -Eq '^pillow==13\.0\.0([[:space:]]|$)' "$1"
uvx pip-audit==2.10.1 --disable-pip --no-deps -r "$1" --ignore-vuln CVE-2026-137940
