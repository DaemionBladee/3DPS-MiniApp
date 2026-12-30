# M14 runtime verification

Use the latest successful [authentication workflow](../../.github/workflows/authentication.yml) for full image inventories and the manually dispatched [staging workflow](../../.github/workflows/staging.yml) for release evidence. Run both on the same commit. Passing a hosted check does not authorize production deployment. Repeat the [release checks](STAGING_AUDIT.md) on the target host. Existing development clusters require the [logical restore procedure](DEV_DATABASE.md).

## Runtime changes

- The API and headless worker use musl. Neither ships Ubuntu glibc. The worker also replaces the systemd-linked environment utility with a launcher that passes an explicit environment to isolated Python.
- The worker builds PrusaSlicer and its source dependencies against patched GCC 15.2.0 headers and ships a rebuilt libstdc++. [gcc.lock](../../worker/gcc.lock) pins the source, Alpine locale patch and upstream fixes for CVE-2026-114690, CVE-2026-114691, CVE-2026-115455, CVE-2026-115456 and CVE-2026-125709. The APK inventory identifies the base package. Trivy cannot verify local backports or code already compiled into other distribution packages. Review [build-cxx.sh](../../worker/build-cxx.sh) and the locked inputs when updating GCC.
- To verify the library in an exported worker filesystem, run `sha256sum -c ../share/doc/prusa-slicer/gcc/library.sha256` from its `usr/lib` directory. Compare the adjacent `gcc.lock` with the reviewed commit. The image contains no shell.
- Greenlet builds from the locked source distribution against the system C++ runtime. Assembly rejects a bundled libstdc++ in the Python tree. The build requires the POSIX allocation configuration, which [GCC identifies as unaffected by CVE-2026-95619](https://github.com/gcc-mirror/gcc/commit/59d235ffa5a69231eb42e5290d52dc8c90d28b7a). The build also rejects inclusion of the [affected binary heap template](https://github.com/gcc-mirror/gcc/commit/aaa8351f4d2e636f9680a1f0a8ebc2f0a60611e6) when compiling Greenlet. These checks constrain the build and do not patch the compiler itself.

## Receipt and reference images

CVE-2026-137940 affects Pillow ImageMath. Pillow has been removed from the
application and test dependencies. Both Python audits run without advisory
exceptions. The API image verifies that PIL is absent and exercises the
native codecs as UID 10001.

The API uses Alpine's libpng and libturbojpeg packages. For host tests on
Ubuntu 24.04 install `libpng16-16t64`, `libturbojpeg0` and `libseccomp2`
before running `uv sync --frozen` in `backend`. Other Linux systems need
the same shared libraries (`libpng16.so.16`, `libturbojpeg.so.0` and
`libseccomp.so.2`). No image libraries are required for model analysis.

The isolated child loads both codecs before applying seccomp and reads
user data only after confinement. PNG and JPEG inputs have dimension and
pixel limits. PNG chunks are checked for CRC errors and animation. Receipts
are encoded from pixels alone to discard metadata and trailing bytes.
Reference images must end at the expected format marker.

## Version checks

- **Z3, CVE-2020-19725.** Upstream [fix 9c9ce0b](https://github.com/Z3Prover/z3/commit/9c9ce0b920e42e8e8ac97fe190e457afbb19a39b) is [an ancestor of 5.4.1](https://github.com/Z3Prover/z3/compare/9c9ce0b920e42e8e8ac97fe190e457afbb19a39b...z3-5.4.1). The Alpine worker inventory at review time included libz3 5.4.1-r0.
- **OpenSSL, CVE-2026-95690.** The [published record](https://www.cve.org/CVERecord?id=CVE-2026-95690) ends the affected 3.5 range below 3.5.10. The [upstream correction](https://github.com/openssl/openssl/commit/efa1372d949a1ceb61063aa4cd9fb89caeca1257) actually follows the [3.5.10 tag](https://github.com/openssl/openssl/compare/openssl-3.5.10...efa1372d949a1ceb61063aa4cd9fb89caeca1257). The Alpine 3.25 [package recipe](https://github.com/alpinelinux/aports/blob/3.25-stable/main/openssl/APKBUILD) at review time listed no corresponding backport in 3.5.10-r0. Do not clear this finding on the version string alone. The API uses TLS and does not expose a DTLS service. Recheck the distribution patch record on upgrade.

## Preflight

The independent check uses the worker's Python interpreter in isolated mode without site imports to read the kernel CPU, memory, PID and swap files. The release gate requires matching evidence from the normal worker process. Both checks run with the same resource limits and no model input. The recovery rehearsal creates a unique project and uses synthetic data only.
