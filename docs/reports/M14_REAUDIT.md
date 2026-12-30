# M14 worker remediation and staging re-audit

Branch `MiniApp` · Previous audit at `947044f` · [Runbook](../operations/STAGING_AUDIT.md) · [Original findings](M14_IMPLEMENTATION_REPORT.md)

## Decision

Keep M15 on hold. Simulation only. The scanner no longer reports any critical finding on the three staging images. The Cloud Docker daemon still lacks delegated resource controllers. Verify the intended host before deploying. The owner deferred real Telegram bot integration, private delivery and device testing until final polish. These remain untested. No business profile, live gate, payment method, printer setting or deployment was changed.

## Worker changes

- Replaced the old Debian 12 worker with a digest-pinned Ubuntu 26.04 base and the distribution's PrusaSlicer package `2.9.4+dfsg-4`. Applied available OS updates and removed the unused Pebble executable. The build uses the distribution Python 3 runtime and copies the standalone validators and worker code. No host credentials or model files are part of the build.
- Verified the actual native version string `2.9.4+UNKNOWN` during approval and execution. PrusaSlicer 2.9 handles repair during import and no longer accepts the old repair option. The worker exports its imported mesh and checks triangle count and a winding-preserving geometry signature against the normalized source before proceeding. Configuration hooks remain empty.
- Previous estimates, profiles and orders retain their recorded identities. The controller rejects a superseded engine revision for new work. Require a fresh, reviewed revision and compare estimates before enabling any non-fixture profile. Earlier test databases retained the 2.5 registry between runs. Disposable test cleanup now resets the virtual model registry as well. Business database cleanup was unchanged.
- Added private cgroup namespace enforcement, kernel quota checks before the manifest is read, a second check before publication, and per-run evidence in the existing private JSON field. The controller checks both actual CLI identity and cgroup evidence when approving a profile. Historical records require no rewrite. There are no new migrations, endpoints, roles or public contract changes.
- The explicit synthetic path is confined to test settings and a loopback test database. Synthetic evidence cannot pass the release check or normal dispatch. The manual GitHub Actions preflight now also rehearses the browser workflows on the verified worker.

## Package review

Trivy 0.77.0, vulnerability database updated 2026-12-17 at 13:12 UTC. These are package findings for the exact local image IDs below. The development database image remains outside the staging image set.

| Image | Critical | High | Medium | Low | Unknown |
|---|---:|---:|---:|---:|---:|
| Prior slicer, rescanned as a comparison | 8 | 175 | 343 | 278 | 62 |
| Replacement slicer | 0 | 2 | 250 | 19 | 0 |
| API | 0 | 49 | 65 | 69 | 21 |
| Disposable PostgreSQL 16 | 0 | 0 | 3 | 0 | 0 |

None of the eight earlier critical IDs appeared in the replacement scan. FreeImage and OpenEXR are absent. Distribution packages, vendor classifications and coverage differ across the two OS versions. The scan establishes the reported advisory set for this build only. No advisory was suppressed. No remaining high finding had a listed fixed version in the scanned distributions.

The two high worker entries concern [CVE-2026-3909](https://nvd.nist.gov/vuln/detail/CVE-2026-3909) in `libwebkit2gtk-4.1-0` and `libjavascriptcoregtk-4.1-0`, both `2.52.6-0ubuntu0.26.04.2`. PrusaSlicer pulls in GUI dependencies. The service uses the CLI without a browser or network and passes only normalized geometry and server-generated settings. Keep isolation in place and monitor vendor updates. No reachability waiver was applied.

| Artifact | Local SHA-256 |
|---|---|
| API | `de3f382d426006f1aee3513a5fd18c28f3999a5a1cdc9bae344acd7760bdf416` |
| Disposable database | `1b2b56ce4b313b4d4fd26430d7177119b70d749069f455128fe88b8744c41873` |
| Worker | `d35bedc235a29f17d0e847b12e064b07775f49fe7e7daf15d884fd15a6ebd5fb` |

Fresh builds may produce different IDs. Verify the proposed release images and target daemon together before approval.

## Isolation evidence

The two environments have different purposes. The native regression suite uses Cloud for disposable synthetic transactions. A temporary offline Linux guest provided real cgroup v2 enforcement for the same image ID.

| Check | Observed result |
|---|---|
| Cloud rootless Docker, VFS, cgroup driver `none` | All three image scans passed. `deploy/staging/release-check.sh` returned 1 at the cgroup check. Default job execution returned `worker_limits_unverified` with no input mounted. An explicit fixture opt-in also blocked the release script. |
| Temporary QEMU guest | Linux 6.12.122, Docker 29.9.2, cgroup v2 with cgroupfs and overlay2. No external network, live service or credentials. The guest loaded the exported worker by image ID. |
| Kernel limits and separate native approval probe | `cpu.max = 100000 100000`, `memory.max = 805306368`, `pids.max = 32`, `memory.swap.max = 0`. Both containers and the actual job reported identical values. |
| Normal guest workload | Synthetic 20 mm cube, ordinary entrypoint, no fixture argument. The import signature matched and the estimate was 3.70 g and 1,160 seconds. An altered file returned `input_checksum_mismatch` with no retry or estimate. |
| Guest containment | UID/GID 10001, no effective capabilities, seccomp, no new privileges, loopback only, read-only root and input. Filesystem, network and memory probes denied. Scratch writes stopped at 128 MiB. The worker reached 31 children and refused the next process. |

The executable hash was `eff5b73bf070347d7360dbf03e6bcb059a62c92999fbd1a471a75f4c6a843050`. The guest used the repository's container arguments. The independent kernel read, approval probe and job evidence were checked using the application validators. The guest was powered off after verification. Image scans ran in Cloud. The entire release script must still pass on the intended host. Do not transfer an approval from this guest to another daemon.

## Regression and recovery

The initial verification exposed a test fixture that reused an obsolete profile, and one earlier test expected only three quota fields. The corrected tests require the swap limit too. The fresh regression checks were split between a disposable test database and a second database for cases that require a real Docker image. The counts below are separate runs.

| Exercise | Result |
|---|---|
| `python -m pytest -q -rs --tb=short` without an image | 546 passed. 33 cases requiring the worker were selected for the native run. |
| Native pytest selection on a second test database, exact image and explicit synthetic opt-in | All 33 previously skipped cases passed. The two runs cover all 579 backend cases. Includes receipt replay and credit uniqueness, stock and capacity races, prior-version rejection, retry fencing, refunds, repeatable estimates, two reprints, handover, malicious archive rejection, worker crash, timeout and resource probes. |
| `M14_SYNTHETIC_FIXTURES=1 deploy/staging/rehearse.sh --browser` | 23 checks passed, 28 HTTPS workflows passed. Full browser stack used production React, FastAPI, PostgreSQL and native slicing with synthetic signed Telegram data. |
| Encrypted database and ready files | Isolated restore and re-verification completed in 6.67 s. Wrong key and damaged archive rejected. Prior cookies revoked. Owner, customer and unrelated customer access rules and payment replay verified. |
| Application-level load | 96 authenticated reads at concurrency 12 in 2.53 s, p95 354.5 ms. Small simulation fixture under concurrent test load, no production capacity claim. |
| Frontend | `npm run check` passed including 163 unit tests and production mock exclusion. `npx playwright test` passed all 11 cases. |
| Static checks and contracts | Ruff, mypy across 116 files, workflow lint, shell syntax and whitespace checks passed. Regenerated OpenAPI and TypeScript bindings had identical hashes. |
| Application dependencies | Both npm audits, pip-audit on the frozen runtime requirements and Trivy's project scan including development dependencies reported no known vulnerabilities. |

## Remaining release work

1. Keep M15 pending review. Repeat the release check on the intended worker host with the final image IDs. The Cloud rootless daemon is ineligible. Have the owner review any new profile and changed cost assumptions before business use.
2. Run the hosted GitHub Actions preflight on the submitted commit. This local audit exercised the component checks, including a real cgroup-enabled guest. No hosted CI run, off-site backup retention or alert routing was asserted.
3. At final polish, complete the [deferred Telegram checks](../operations/STAGING_AUDIT.md#telegram-checks-deferred-to-final-polish). No physical device, live bot, live checkout, public staging service or printer was used.

## Changed files

- Root — `README.md`
- `.github/workflows` — `staging.yml`
- `backend/app/analysis` — `cgroups.py`, `profile_config.py`, `registry.py`, `sandbox.py`, `tasks.py`
- `backend/app/api` — `analysis_schemas.py`
- `backend/scripts` — `check_worker_limits.py`, `process_tasks.py`
- `backend/tests` — `conftest.py`, `test_staging_controls.py`
- `docs` — `DEVOPS.md`, `M14_IMPLEMENTATION_REPORT.md`, `M14_REAUDIT.md`, `MASTER_ROADMAP.md`, `SECURITY.md`, `SLICER_PROFILES.md`, `STAGING_AUDIT.md`, `WORKER_OPERATIONS.md`
- `staging` — `release-check.sh`
- `worker` — `Dockerfile`, `main.py`
