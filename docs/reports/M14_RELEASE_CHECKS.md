# M14 follow-up on high and critical findings

Historical snapshot. See the [current runtime verification](../operations/M14_RUNTIME.md) for subsequent changes.

See the [latest package review and test limitations](M14_REMAINING.md) for the subsequent runtime changes.

**Hold staging.** The checks below found zero high or critical advisories in the tested API and PostgreSQL archives, worker OS packages and application lockfiles. The final images and cgroup enforcement still need verification on a host with sufficient disk and delegated resource controls. Development now shares the database build. See the [migration instructions](../operations/DEV_DATABASE.md) before switching any existing installation.

## Changes

- PostgreSQL 16.16 on Alpine 3.25 shipped BusyBox 1.38.0-r9. CVE-2026-124747 affected `busybox`, `busybox-binsh` and `ssl_client`. The [previous staging review](M14_HEADLESS.md) counted three high findings. The hardened image removes all three packages, their commands and the unused privilege-switching helper. The original Alpine image still shipped the helper, which is why scanning that unmodified upstream image reports additional Go findings.
- [The database build](../../deploy/postgres/Dockerfile) creates one local package containing only a symlink from `/bin/sh` to the installed Bash. The package manager replaces the shell provider with both the network and repositories disabled. No downloaded unsigned package is installed. Alpine retains records for 43 packages. The [entrypoint](../../deploy/postgres/postgres-init.sh) requires UID 70 and a password. Test mode requires a fresh directory and test database name. Only explicit development mode can reopen a marked PostgreSQL 16 development cluster. It initializes over a private local socket and requires SCRAM authentication for TCP. The staging rehearsal, CI and disposable test scripts use this image. Keep test storage separate from development volumes.
- The [previous CI job](https://github.com/DaemionBladee/3DPS-MiniApp/actions/runs/50720878366/job/156512596461) passed 664 backend tests and two HTTPS runs, then failed on the non-root cleanup command before the image scan. The API now gives UID 10001 directory traversal and read access to both maintenance scripts. CI checks that they remain unwritable.
- The [release check](../../deploy/staging/release-check.sh) and [regular CI workflow](../../.github/workflows/authentication.yml) reject high and critical findings on the API, database and worker. The release check still requires an immutable image ID for each, a successful scanner run and effective cgroup limits. No advisory exceptions were added.

## Development database verification

The former Debian image had 4 critical and 138 high package findings, including 1 critical and 30 high findings in gosu. Trivy reported zero critical and zero high findings on the replacement archive assembled from the original pinned Alpine layers and the Docker-built hardening and startup layers. The API archive and the previous worker OS package inventory were also rescanned. The host lacked space for full Compose builds and had no Docker cgroup driver.

The follow-up suite passed 217 checks and skipped eight native worker cases. A [smoke test](../../scripts/test-dev-postgres.sh) checks TCP authentication, restart, dump and restore, and rejection of an unrecognized cluster. A separate synthetic Debian 16 to Alpine 16 restore preserved Unicode rows and identity sequence state. No existing development volume was present on this host.

## Local evidence

Trivy 0.77.0 used its database updated on 2026-12-21 at 01:14 UTC. Counts refer to package and advisory pairs. Unknown severity remains visible.

| Scope | Critical | High | Medium | Low | Unknown |
|---|---:|---:|---:|---:|---:|
| API test archive, 13 Debian packages and 40 Python packages | 0 | 0 | 18 | 10 | 10 |
| Disposable database test archive, 43 Alpine packages | 0 | 0 | 0 | 0 | 1 |
| Headless worker runtime, 125 Ubuntu packages | 0 | 0 | 69 | 6 | 0 |
| Python requirements, uv lock and both npm locks | 0 | 0 | 0 | 0 | 0 |

The remaining Alpine advisory is CVE-2026-155441 in `krb5-libs`, with a listed fix at 1.22.5-r0. The advisory describes the Kerberos administration daemon. Trivy assigned unknown severity. Recheck the Alpine package update on the next build.

Only 127 MB of disk was initially available. Docker built the changed layers, including the offline package removal and script permissions. Tests mounted the larger runtime directories read-only. The API reused the [previously reviewed Python runtime](M14_API_REVIEW.md). Trivy scanned combined archives containing the Docker layers and runtime files. The worker review used the pinned Ubuntu base plus 26 updates and 38 additional packages from signed indexes. It did not rebuild the headless executable or verify statically linked code. The [earlier headless build](M14_HEADLESS.md) records native regression evidence.

The focused Docker database run passed 211 tests, including encrypted recovery, transaction races, parser isolation, authorization and staging controls. Eight tests requiring the native slicer were skipped locally. All 22 production-mode HTTPS container flows passed. The non-root API ran the cleanup command successfully afterward. Invalid TCP credentials were rejected. Alembic reported no drift. Six additional release-decision tests passed with simulated scanner and host outcomes. These exercises used disposable data and synthetic Telegram signatures.

Repeat the [release preflight](../operations/STAGING_AUDIT.md#release-check) on the intended host. Use the exact images for the full native suite, inspect upstream advisories for the compiled slicer and complete device checks before release. No schema migration, live transaction, public service or printer operation was introduced.
