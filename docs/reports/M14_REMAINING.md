# M14 remaining security findings

Historical snapshot. See the [current runtime verification](../operations/M14_RUNTIME.md) for subsequent changes.

**Hold release.** The 21 December 2026 Trivy database produced the following package findings. The checks covered separate artifacts. They do not establish the state of a deployed stack.

| Examined artifact | Critical | High | Medium | Low | Unknown |
|---|---:|---:|---:|---:|---:|
| API archive with updated validator | 0 | 0 | 18 | 10 | 7 |
| Worker library inventory without the headless executable | 0 | 0 | 34 | 3 | 0 |
| PostgreSQL archive before the required Kerberos upgrade | 0 | 0 | 0 | 0 | 1 |
| Python requirements and locks, both npm locks | 0 | 0 | 0 | 0 | 0 |

The comparison dropped from 114 to 73 package findings and from 53 to 40 distinct IDs. No exclusions were added to Trivy. The earlier worker scan covered the entire Ubuntu runtime. The new check assembled all declared slicer runtime libraries and Python dependencies from signed Ubuntu packages. The final image resolves dependencies from the compiled executable. Its actual inventory can differ. The API archive used Docker-built application layers and the previously reviewed Python runtime with the unused system LZMA extension and library removed. Pillow retains its own bundled library.

## Higher ratings from other sources

The 19 IDs below had high or critical ratings from at least one source. Trivy used the distribution severity for the installed packages. No fixed versions were listed for those 19 IDs in these scans. Removal from an inventory and reduced exposure have different meanings.

| IDs | Assessment and action |
|---|---|
| CVE-2026-145577, CVE-2026-35190, CVE-2026-84785, CVE-2026-88822 | Absent from the reduced inventory. The offline worker excludes SQLite and OpenSSL and fails assembly if those packages return. |
| CVE-2026-95690 | Removed from worker inventory. The API still needs OpenSSL for TLS. The advisory concerns DTLS. |
| CVE-2026-0864, CVE-2026-11940, CVE-2026-19445, CVE-2026-19553 | Worker package records remain. The runtime omits configparser, tarfile and SSL modules. |
| CVE-2026-7210 | 3MF input now has a pre-parser limit of 64 KiB and 64 equals signs per span from one opening angle bracket to the next. This can reject large metadata. The limit reduces parser exposure. A Python and Expat fix is still needed. |
| CVE-2026-12345 | Python temporary-directory cleanup remains flagged. The worker has private temporary filesystems and read-only input. |
| CVE-2020-19725 | The solver library remains in the worker inventory. Check the distribution patch status and actual native linkage. |
| CVE-2026-146838, CVE-2018-20796, CVE-2019-1010022, CVE-2019-1010023, CVE-2019-9192 | glibc remains required. The images use UTF-8 and do not ship ldd in the reduced runtimes. Track distribution updates. |
| CVE-2026-102010, CVE-2026-95619 | Native API extensions still require the C++ runtime. Check patched packages on rebuild. |

## Verification limits

- The database build requires signed Alpine krb5-libs 1.22.5-r0 or later for CVE-2026-155441. The package index returned HTTP 403. The build rejected 1.22.4-r0. The pre-upgrade archive passed synthetic authentication, restart, restore and storage guard checks. No existing volume was mounted or migrated. Follow the [database guide](../operations/DEV_DATABASE.md) for existing installations.
- The focused run passed 219 tests and skipped eight worker checks. A separate run of those eight used copies of the test files with a read-only runtime mount added and assertions unchanged. Seven passed, including the check that jobs are refused without verified resource limits. The base check failed during slicer startup. The retained engine is 2.9.2 with GUI support and cannot validate the required headless 2.9.4 build. The reduced Ubuntu runtime separately passed worker imports, SHA-256 and refusal without verified limits.
- The host started with 112 MB free and no Docker cgroup driver. Run the full [CI workflow](../../.github/workflows/authentication.yml) and [release preflight](../operations/STAGING_AUDIT.md#release-check) on a host with Alpine repository access, adequate storage and delegated cgroups. Verify the final immutable images, including the compiled engine, before approving staging.
