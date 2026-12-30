# M14 security and reliability audit

Branch `MiniApp` · Base `2cc30e1` · [Threat model, rehearsal and incident procedures](../operations/STAGING_AUDIT.md)

**Historical baseline.** The [M14 re-audit](M14_REAUDIT.md) supersedes the worker version, image findings and isolation evidence in this initial report.

## Original decision

**Hold staging release.** The simulator can be reviewed with synthetic data. The worker image still has eight critical package findings, this Docker host cannot attest aggregate resource limits and physical Telegram clients have not been exercised. No deployment, real message, binding quotation, live payment or printer action was performed. No real bank verification or Stars integration was added.

| Gate | Evidence | Decision |
|---|---|---|
| Authorization and abuse controls | API inventory, authentication, CSRF, cross-customer reads, owner decisions, stale sessions, upload bounds and rate races | Passed locally |
| Business consistency | Concurrent PostgreSQL writers, stage separation, immutable credit, schedule, QC and recovery tests | Passed locally |
| Recovery | Encrypted synthetic PostgreSQL and ready-file snapshot restored to a new database and directory. Authorized HTTP reads, old-cookie denial and payment replay verified | Passed locally. Off-site retention and business-scale RTO remain unverified |
| Application dependency review | Both npm lockfiles, uv lockfile and Python runtime requirements reviewed | No reported vulnerabilities in the audited locks |
| Image review | API and disposable PostgreSQL have zero critical findings. PrusaSlicer runtime has eight | Blocked |
| Worker isolation | Kernel and process checks exercised in Docker. Rootless daemon reports cgroup driver `none` | Blocked pending target host verification |
| Telegram clients | Chromium, synthetic signed launches, opaque origin, shared WebView and account change tests | Physical devices and actual private Telegram delivery outstanding |

## Changes

- Generalized the ASGI request boundary to cover every command by default. Added a bounded read deadline and correlation-aware response logging, including oversized bodies. Kept a distinct screenshot budget and streaming upload path.
- Applied XML depth and node budgets during 3MF parsing. Rejected archive name normalization and disallowed compression even for directory entries. Verified the opened ready directory and blob with no-follow flags, nonblocking reads, single-link and regular-file checks.
- Removed user and file identifiers from login, logout and deferred cleanup logs. Added read-only aggregate diagnostics for access denials, throttling, server errors, worker failures, expired leases, stopped delivery, payment reviews, storage and backup age.
- Added a disposable Compose rehearsal, separately triggered release preflight, automated dependency checks and restore regression in GitHub Actions. A scanner failure or missing cgroup evidence blocks the preflight. The repository workflow performs checks only. GitHub branch protection, hosting and external alert routing remain operator configuration.
- Updated two transitive development packages, the API base and selected Debian runtime packages. Kept PrusaSlicer at the approved simulation engine version. Only worker Python source is copied from the worker directory. A new built image needs separate profile approval before any non-fixture use.
- No API path, stored schema, previous migration, payment identity, role, feature flag or public service was added. Head is still `0013_communications`.

## Validation record

Runs overlap. The broad run started on the branch baseline. Later runs covered hardening, migration cases, the changed containers and new tests. Test totals should be read separately.

| Command or exercise | Local result |
|---|---|
| `python -m pytest -q --tb=short` with PostgreSQL and immutable worker image | 556 passed |
| Focused pytest across worker isolation, parser, auth, iOS origin, rate limiting, intake, communications, real analysis and failure handling | 203 passed |
| `pytest -q -s tests/test_staging_controls.py tests/test_staging_invariants.py tests/test_migrations.py::test_m12_journal_upgrade_and_populated_recovery_guard` | 20 passed including the final staging gate and timeout tests |
| `deploy/staging/rehearse.sh` and extended Compose recovery run | Successful empty migration and Alembic metadata check. The extended run restored and reverified synthetic data in 2.96 seconds |
| `ruff check app alembic tests scripts telegram_bot ../worker` and `mypy app scripts telegram_bot ../worker` | Passed, 115 typed sources |
| Mini App `npm ci`, `npm run check` and `npx playwright test` | Clean lock install, production build, lint, type checks, mock exclusion, 163 unit tests and 11 browser tests passed |
| `node scripts/test-auth-integration.mjs` with production frontend, local HTTPS, PostgreSQL, FastAPI and isolated PrusaSlicer | 28 workflows passed, including the linked design and print pipeline, at 320, 375, 412, 768 and 1366 px |
| Packaged production-mode API with a read-only root, dropped capabilities, no new privileges, private tmpfs and synthetic credentials | 22 workflows passed, including the patched image. Native worker stages run separately. The final API log check counted 289 requests and found none of the tested credential, cookie, receipt or identity markers |
| `npm audit` in miniapp and scripts/api-types, `pip-audit` on frozen runtime requirements, Trivy filesystem scan including dev dependencies | Clean after remediation |
| `actionlint`, `bash -n`, Compose startup and cleanup, `git diff --check` | Passed locally. Hosted GitHub Actions were not run |
| `deploy/staging/release-check.sh` | **Failed as required** on critical worker findings and missing aggregate budget evidence |

The final rebuilt worker passed 24 sandbox and analysis tests covering real workloads, archive revalidation, failure handling, deadlines and partial output. The final `deploy/staging/rehearse.sh --browser` run passed 12 checks and all 28 HTTPS workflows against the isolated database with this worker. A fresh run of `deploy/staging/rehearse.sh` with the additional timeout and seven configuration cases passed all 20 checks. It restored and reverified the fixture in 1.59 seconds. OpenAPI export and TypeScript regeneration preserved both file hashes.

### Access, load and audit coverage

The protected route inventory covered 94 operations. Every operation denied anonymous access, all 43 protected write operations denied missing CSRF and all 24 owner-only reads including readiness denied a customer. Further tests used actual foreign identifiers and business payloads. Signed launch data, malformed origins, cookie revocation, changed users, private receipt preview and scope-specific digital downloads were exercised separately.

Twelve concurrent writes with one key and a four-command test budget produced four successful responses for the same request and eight 429 responses. Exactly one request, audit, outbox and command record committed. The application-level burst sent 96 authenticated reads at concurrency 12. The extended Compose run completed in 1.90 seconds with p95 336.4 ms. This is an in-process ASGI rehearsal against a small fixture. No sustained production capacity or public-network service level is inferred.

A diagnostic exercise deliberately supplied access denials, a missing backup marker and a small private volume. The operator check emitted three matching alert names and exited 1 without raw events. Public availability and TLS checks still need an external monitor.

### Business and recovery invariants

- Competing quotation versions produced a single accepted order and obligation. A concurrent reused bank reference produced one credit. Replays, partial amounts, delayed proofs, stale versions, missing evidence and unauthorized owner decisions were covered.
- The last-spool and last-capacity tests used separate PostgreSQL transactions. Exclusion and stale-proposal checks protected assignment windows. The scheduling property test compared 625 small shared-calendar scenarios with exact counts and nonoverlap assertions.
- Print and combined requests exercised failure, owner reprint approval, partial output, repeated inspection, refund, pickup, shipping and closure. Small-domain checks reconciled passed and missing units across replacements. Design-only delivery checked paid-stage release, exact version and file rights. A paid design never settled the linked print stage.
- Timeout, expired leases, duplicate completion and failed publication tests preserved the previous authoritative state. All seven staging overrides for live operations, automatic quotation, payment policy, simulation and mock identity failed closed.
- A seeded M12 upgrade retained pending quotation delivery and suppressed historical design prompts. Downgrade refused to discard read history. Other migration tests covered empty upgrades, prior data and guard constraints.
- The restore drill rejected a truncated archive and a wrong key, restored a private model, a test receipt and payment records, revoked prior cookies, denied another customer, permitted fresh authorized access, replayed verification without duplicate credit and denied a corrupted restored model. No backup material or test key is tracked.

## Supply chain and residual risks

The initial Mini App npm result counted eleven critical and three moderate dependency entries, including inherited reports from the same underlying packages. The affected Windows process-launch and glob-matching dependencies are used by development tooling. Overrides now resolve `cross-spawn` 7.1.2 and `minimatch` 11.0.13. The separate API types lock also passed.

Trivy 0.77.0 used the database updated 2026-12-17 07:10 UTC. Values count package findings across the final images. No high or critical entry had a listed fixed package in these distributions after the Debian updates. This does not establish that the affected code is unreachable or safe.

| Image | Critical | High | Medium | Low | Unknown |
|---|---:|---:|---:|---:|---:|
| API, Debian 13 | 0 | 49 | 65 | 69 | 21 |
| Disposable PostgreSQL 16, Alpine | 0 | 0 | 3 | 0 | 0 |
| PrusaSlicer, Debian 12 | 8 | 173 | 337 | 278 | 62 |

The existing Debian **development** PostgreSQL image was also scanned and had four critical findings. Its data directory and pin were left intact. The isolated staging database uses a different pinned image that always runs as the database user and removes the unnecessary privilege-switching binary. Do not use the development image as a release substitute.

| Worker package | Critical advisories | Scanner status |
|---|---|---|
| libfreeimage3 | CVE-2024-31570 | Affected |
| libglib2.0-0 | CVE-2026-58016 | Fix deferred |
| libopenexr-3-1-30 | CVE-2023-5841, CVE-2026-42216, CVE-2026-42217 | Affected |
| libsqlite3-0 | CVE-2025-7458 | Affected |
| libxml2 | CVE-2026-6653 | Fix deferred |
| zlib1g | CVE-2023-45853 | Distribution reports no planned fix |

The slicer receives a normalized model with fixed configuration. Unknown formats and embedded settings are rejected. Those restrictions reduce exposure but cannot resolve the package findings. Keep the worker isolated from real uploads. Qualify a maintained, patched engine/runtime with a fresh profile revision, compare geometry and cost fixtures and repeat scans before approval. No advisory was hidden or waived.

### Audited image identities

- API `sha256:11332c8509ead9b09c6a5a0efc9db8e9febb51f119d1594727f5193611ce7a95`
- Disposable PostgreSQL `sha256:a41e44afde1333dd30f61fb59e36e0e8b81b18dda875fa138430cf86e54fe366`
- Worker `sha256:197e404bf0a153aa02a14214fabde9229137507192fb872a38d362483d366ab8`

These are local image IDs. Rebuilding against updated distribution repositories can change them. Always verify the exact images used for a proposed release.

## Remaining decisions

1. Clear the worker package findings with a reviewed runtime and rerun the strict scan.
2. On the intended host verify a cgroup v2 quota of at most one CPU, 768 MiB memory and 32 PIDs, then rerun native failure tests. Cloud's Docker driver reports no cgroup controller. Non-root UID, dropped privileges, seccomp, loopback-only networking, read-only root, POSIX limits and tmpfs checks do not establish aggregate cgroup enforcement.
3. Complete physical Telegram app and private delivery testing with redacted evidence. Run hosted CI on the submitted commit. Before accepting business data verify the off-site backup and alert configuration.

M15 covers hosting. Keep it pending until review of the M14 blockers. No hosting change is included.

## Changed files

- Root — `README.md`
- `.github/workflows` — `staging.yml`
- `backend` — `Dockerfile`
- `backend/app` — `main.py`
- `backend/app/api` — `auth.py`
- `backend/app/intake` — `storage.py`, `validation.py`
- `backend/app/services` — `uploads.py`
- `backend/scripts` — `check_operations.py`, `check_worker_limits.py`
- `backend/tests` — `recovery_drill.py`, `test_migrations.py`, `test_staging_controls.py`, `test_staging_invariants.py`
- `docs` — `DEVOPS.md`, `M14_IMPLEMENTATION_REPORT.md`, `MASTER_ROADMAP.md`, `SECURITY.md`, `STAGING_AUDIT.md`, `WORKER_OPERATIONS.md`
- `miniapp` — `package-lock.json`, `package.json`
- `staging` — `Dockerfile.postgres`, `compose.yaml`, `rehearse.sh`, `release-check.sh`
- `worker` — `Dockerfile`
