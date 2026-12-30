# M14 headless slicer audit

Branch `MiniApp` · [Previous assessment](M14_REAUDIT.md) · [Staging runbook](../operations/STAGING_AUDIT.md) · [Profile approval](../operations/WORKER_OPERATIONS.md)

## Decision

The headless worker closes both high package findings from the previous audit. M15 stays on hold. The Cloud host failed strict resource verification. Repeat the release check on the intended host and review the separate API and database findings. The owner deferred Telegram bot integration, private delivery and device testing until final polish. No deployment, production data, payment, business profile or printer was involved.

## What changed

- `worker/Dockerfile` verifies SHA-256 for the Ubuntu `slic3r-prusa` 2.9.4+dfsg-4 upstream and packaging archives before extraction. It applies the distribution patch series without fuzz. The offline build in `worker/build-cli.sh` disables the graphical application, STEP import and upstream tests. The MiniApp accepts STL, OBJ and restricted 3MF. Explicit NanoSVG linkage supplies the dependency normally linked via the GUI.
- The runtime copies the stripped CLI and license notices. The build checks the help banner, dynamic linkage and package inventory for unresolved libraries and forbidden GUI dependencies. It excludes the compiler and build tree. Runtime package versions can change on rebuild. Retain the exact source archives, patches, build instructions and corresponding license notices for redistribution.
- The controller and worker separate the upstream banner from the profile identity `2.9.4+UNKNOWN.headless`. A previous profile cannot authorize new jobs. Approve a fresh revision against the exact image and executable after target-host verification. Leave past estimates and issued offers intact. There are no schema migrations or public API changes.
- CI builds with two compilation jobs. The manual preflight allows 120 minutes for the source build and tests. The release check now fails on high worker findings as well as critical findings on any image. No ignore file or advisory exception was added.

## Dependency audit

Trivy 0.77.0, database updated 2026-12-18 at 01:19 UTC. Counts are package findings, so one advisory can affect multiple rows. The worker scans used the same database. The application dependency scan, both npm audits and the Python requirements audit reported no known vulnerabilities.

| Image | Critical | High | Medium | Low | Unknown |
|---|---:|---:|---:|---:|---:|
| Prior graphical worker | 0 | 2 | 252 | 19 | 0 |
| Headless worker | 0 | 0 | 69 | 6 | 0 |
| API | 0 | 49 | 71 | 69 | 15 |
| Disposable PostgreSQL 16 | 0 | 3 | 6 | 3 | 0 |

The old image reproduced [CVE-2026-3909](https://nvd.nist.gov/vuln/detail/CVE-2026-3909) on both `libwebkit2gtk-4.1-0` and `libjavascriptcoregtk-4.1-0`. Neither package ships in the new image. The worker shrank from 1,307,155,413 to 295,163,964 bytes on linux/amd64. Trivy inspected 125 Ubuntu packages. The custom PrusaSlicer executable and statically included code need separate upstream advisory review. OS package results cannot establish the absence of source-level vulnerabilities.

The API scan listed no fixed versions for its high findings. The new database findings concern CVE-2026-124747 in BusyBox, busybox-binsh and ssl_client. The official PostgreSQL 16 Alpine refresh had identical base layers. Both attempts to fetch the signed Alpine update returned HTTP 403. The database remains disposable and loopback-only. Upgrade to 1.38.0-r12 or later and rescan before promotion.

| Input | Local image ID |
|---|---|
| Previous | `sha256:d35bedc235a29f17d0e847b12e064b07775f49fe7e7daf15d884fd15a6ebd5fb` |
| Headless | `sha256:5e1af5507f1d199a707b81d88229598fb8db3e283ec09596ae5fd29f4191f4df` |
| API | `sha256:29bd4b724d44d4fca07ebf45f23f13a6500c1fb0be06db73d159743cce82356d` |
| PostgreSQL | `sha256:550e0a8096f43490afa8767c85573c8daf7113b1c473e76ce11ac415a5977b44` |

## Slicing regression

The same nine generated models/profile combinations were run through both workers with identical numeric configuration and input checksums. For each successful slice the comparison covers geometry, topology, warnings, review reasons, configuration hash, normalization, support availability, grams, seconds, output length and canonical G-code SHA-256. The existing canonicalizer excludes only the generated timestamp header. No tolerance or rounding was introduced to get a match.

| Fixture | Filament (g) | Time (s) | Comparison |
|---|---:|---:|---|
| PLA 0.20 mm, 20 mm STL cube | 3.70 | 1160 | Exact |
| PLA 0.12 mm, same cube | 3.59 | 1799 | Exact |
| PETG 0.20 mm, same cube | 3.79 | 1160 | Exact |
| PETG 0.12 mm, same cube | 3.68 | 1799 | Exact |
| 3MF cube | 3.70 | 1160 | Exact |
| OBJ rectangular part | 1.98 | 651 | Exact |
| OBJ sloped part | 2.92 | 926 | Exact |
| OBJ 32-sided prism | 4.54 | 1381 | Exact |
| Open STL | — | — | Manual review, no estimate |

The native API tests now compare PLA standard and fine estimates and canonical hashes to the previous engine. These checks establish simulation parity on the listed fixtures. Physical accuracy still requires measurements on the intended printer and materials.

## Verification record

The final executable SHA-256 was `58f7d7f581d1a4ccf088167768bd8fa6eb5aece0be95a2dd5b95c4d4a224c743`. The baseline and candidate nine-case JSONL files each hashed to `2ac5045d91408a17fc0aca4e254cfc1a4e9fcf92ee94c5c9ac62a5ad272c4def`.

| Check | Result |
|---|---|
| Python, workflows and contracts | Ruff, mypy (116 files), actionlint and shell syntax passed. Regenerated OpenAPI and TypeScript definitions were byte-identical. |
| Backend | 547 tests passed in the database run. All 33 cases skipped there for lack of an image passed in a separate run against the final worker. This covers 580 backend cases across the two runs. |
| Frontend | All 163 unit tests and the production artifact check passed. All 11 Chromium checks passed at one worker with a 90-second test budget. Initial parallel runs timed out under build and scan load. No product timeouts changed. |
| Staging | `M14_SYNTHETIC_FIXTURES=1 deploy/staging/rehearse.sh --browser` passed 24 controls and 28 HTTPS flows on the production frontend, FastAPI and PostgreSQL. Telegram signatures used synthetic fixtures. No API mocks were used. |
| Recovery | Fresh encrypted restore verified in 10.06 seconds. The drill included incorrect keys, damaged data, stale session rejection, private files, payment replay and customer isolation. Alembic reported no drift. |
| Load | 96 authenticated ASGI reads at concurrency 12 completed in 6.59 seconds, p95 1,394 ms. Simultaneous test workloads shared the Cloud host. These numbers describe the rehearsal only. |
| Routing and business process | Checked private owner/customer workspaces, model uploads, design proofs, estimation, quotation, manual bank-transfer evidence, inventory, schedule, production, reprints, QC, fulfillment, support and reporting. |
| Kernel isolation | On an offline Linux guest running Docker with cgroup v2, a strict job and approval probe reported the expected executable identity. The kernel enforced one CPU, 768 MiB, 32 PIDs and zero swap. Root writes and external networking were denied. Memory, 128 MiB scratch space and process exhaustion probes passed. A changed input was rejected before slicing. |
| Cloud release gate | `deploy/staging/release-check.sh` passed its vulnerability thresholds and rejected the rootless host with cgroup driver `none`. Synthetic fixtures were disabled for that check. |

The first emulated guest boot exceeded Docker’s containerd startup deadline. Starting containerd first resolved it without changing worker timeouts, resource limits or application code. The strict guest job reproduced the PLA standard cube hash, 3.70 g and 1,160 seconds.

Synthetic mode is restricted to the loopback test database. The standalone kernel verification uses the standard worker entrypoint with no fixture flag. Run the [release preflight](../operations/STAGING_AUDIT.md#release-check) on the intended host for every exact image set. Hosted GitHub Actions and the eventual Telegram environment require separate verification.
