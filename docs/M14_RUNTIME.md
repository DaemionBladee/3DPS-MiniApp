# M14 runtime verification

Use the latest successful [authentication workflow](../.github/workflows/authentication.yml) for full image inventories and the manually dispatched [staging workflow](../.github/workflows/staging.yml) for release evidence. Run both on the same commit. Passing a hosted check does not authorize production deployment. Repeat the [release checks](STAGING_AUDIT.md) on the target host. Existing development clusters require the [logical restore procedure](DEV_DATABASE.md).

## Seven priority advisories

- The API runs on musl. It no longer ships glibc. This removes the API dependency behind CVE-2018-20796, CVE-2019-9192, CVE-2019-1010022, CVE-2019-1010023 and CVE-2026-146838. The headless worker still requires Ubuntu glibc. Its runtime includes the C.UTF-8 locale only. Assembly rejects gconv modules, locale archives, yi_US and ldd. This limits exposure to [CVE-2026-146838](https://www.cve.org/CVERecord?id=CVE-2026-146838) by excluding the affected code pages. Keep tracking the worker package until a distribution fix ships.
- Greenlet builds from the locked source distribution against the system C++ runtime. Assembly rejects a bundled libstdc++ in the Python tree. The build requires the POSIX allocation configuration, which [GCC identifies as unaffected by CVE-2026-95619](https://github.com/gcc-mirror/gcc/commit/59d235ffa5a69231eb42e5290d52dc8c90d28b7a). The build also rejects inclusion of the [affected binary heap template](https://github.com/gcc-mirror/gcc/commit/aaa8351f4d2e636f9680a1f0a8ebc2f0a60611e6) when compiling Greenlet. These checks constrain the build and do not patch the compiler itself.

## Version checks

- **Z3, CVE-2020-19725.** Upstream [fix 9c9ce0b](https://github.com/Z3Prover/z3/commit/9c9ce0b920e42e8e8ac97fe190e457afbb19a39b) is [an ancestor of 4.13.3](https://github.com/Z3Prover/z3/compare/9c9ce0b920e42e8e8ac97fe190e457afbb19a39b...z3-4.13.3). The worker checks the actual runtime package against the published minimum 4.8.8. Retain the Ubuntu scanner record.
- **OpenSSL, CVE-2026-95690.** The [published record](https://www.cve.org/CVERecord?id=CVE-2026-95690) ends the affected 3.5 range below 3.5.10. The [upstream correction](https://github.com/openssl/openssl/commit/efa1372d949a1ceb61063aa4cd9fb89caeca1257) actually follows the [3.5.10 tag](https://github.com/openssl/openssl/compare/openssl-3.5.10...efa1372d949a1ceb61063aa4cd9fb89caeca1257). The Alpine 3.25 [package recipe](https://github.com/alpinelinux/aports/blob/3.25-stable/main/openssl/APKBUILD) at review time listed no corresponding backport in 3.5.10-r0. Do not clear this finding on the version string alone. The API uses TLS and does not expose a DTLS service. Recheck the distribution patch record on upgrade.

## Preflight

The independent check uses the worker's Python interpreter in isolated mode without site imports to read the kernel CPU, memory, PID and swap files. The release gate requires matching evidence from the normal worker process. Both checks run with the same resource limits and no model input. The recovery rehearsal creates a unique project and uses synthetic data only.
