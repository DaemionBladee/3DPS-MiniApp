# M14 runtime verification

Use the latest successful [authentication workflow](../.github/workflows/authentication.yml) for full image inventories and the manually dispatched [staging workflow](../.github/workflows/staging.yml) for release evidence. Run both on the same commit. Passing a hosted check does not authorize production deployment. Repeat the [release checks](STAGING_AUDIT.md) on the target host. Existing development clusters require the [logical restore procedure](DEV_DATABASE.md).

## Runtime changes

- The API and headless worker use musl. Neither ships Ubuntu glibc. The worker also replaces the systemd-linked environment utility with a launcher that passes an explicit environment to isolated Python.
- The worker builds PrusaSlicer and its source dependencies against patched GCC 15.2.0 headers and ships a rebuilt libstdc++. [gcc.lock](../worker/gcc.lock) pins the source, Alpine locale patch and upstream fixes for CVE-2026-114690, CVE-2026-114691, CVE-2026-115455, CVE-2026-115456 and CVE-2026-125709. The APK inventory identifies the base package. Trivy cannot verify local backports or code already compiled into other distribution packages. Review [build-cxx.sh](../worker/build-cxx.sh) and the locked inputs when updating GCC.
- To verify the library in an exported worker filesystem, run `sha256sum -c ../share/doc/prusa-slicer/gcc/library.sha256` from its `usr/lib` directory. Compare the adjacent `gcc.lock` with the reviewed commit. The image contains no shell.
- Greenlet builds from the locked source distribution against the system C++ runtime. Assembly rejects a bundled libstdc++ in the Python tree. The build requires the POSIX allocation configuration, which [GCC identifies as unaffected by CVE-2026-95619](https://github.com/gcc-mirror/gcc/commit/59d235ffa5a69231eb42e5290d52dc8c90d28b7a). The build also rejects inclusion of the [affected binary heap template](https://github.com/gcc-mirror/gcc/commit/aaa8351f4d2e636f9680a1f0a8ebc2f0a60611e6) when compiling Greenlet. These checks constrain the build and do not patch the compiler itself.

## Pillow and CVE-2026-137940

Pillow 13.0.0 has no patched stable release at review time. The API build and
managed installs remove both ImageMath and the native extension. The final
image checks both imports as UID 10001. JPEG and PNG handling remains enabled.
For a manual install run these commands from the repository root after each
dependency reinstall.

```sh
(cd backend && uv sync --frozen)
backend/.venv/bin/python -IB backend/scripts/restrict_pillow.py
backend/.venv/bin/python -IB backend/scripts/restrict_pillow.py --check
```

Version scans of the original wheel can still report [the advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).
The Python audit permits this one ID only after checking the pin and the
installed files. Docker scans remain unfiltered for this finding. When a
fixed stable wheel ships, update both locks, retire the removal and audit
exception together, then rerun the receipt, reference and container tests.

## Version checks

- **Z3, CVE-2020-19725.** Upstream [fix 9c9ce0b](https://github.com/Z3Prover/z3/commit/9c9ce0b920e42e8e8ac97fe190e457afbb19a39b) is [an ancestor of 5.4.1](https://github.com/Z3Prover/z3/compare/9c9ce0b920e42e8e8ac97fe190e457afbb19a39b...z3-5.4.1). The Alpine worker inventory at review time included libz3 5.4.1-r0.
- **OpenSSL, CVE-2026-95690.** The [published record](https://www.cve.org/CVERecord?id=CVE-2026-95690) ends the affected 3.5 range below 3.5.10. The [upstream correction](https://github.com/openssl/openssl/commit/efa1372d949a1ceb61063aa4cd9fb89caeca1257) actually follows the [3.5.10 tag](https://github.com/openssl/openssl/compare/openssl-3.5.10...efa1372d949a1ceb61063aa4cd9fb89caeca1257). The Alpine 3.25 [package recipe](https://github.com/alpinelinux/aports/blob/3.25-stable/main/openssl/APKBUILD) at review time listed no corresponding backport in 3.5.10-r0. Do not clear this finding on the version string alone. The API uses TLS and does not expose a DTLS service. Recheck the distribution patch record on upgrade.

## Preflight

The independent check uses the worker's Python interpreter in isolated mode without site imports to read the kernel CPU, memory, PID and swap files. The release gate requires matching evidence from the normal worker process. Both checks run with the same resource limits and no model input. The recovery rehearsal creates a unique project and uses synthetic data only.
