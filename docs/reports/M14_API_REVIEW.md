# M14 API and graphical worker review

**Historical test record.** This review used the Debian 2.9.2 graphical worker before integration with GitHub. The integrated branch retains the [headless 2.9.4 worker](M14_HEADLESS.md), its strict cgroup verification and its `M14_SYNTHETIC_FIXTURES` test setting. The older worker results, fixture flags and image IDs below apply only to the reviewed archives. Rescan the combined build and run the [release checks](../operations/STAGING_AUDIT.md) before staging.

**Decision — hold staging.** The rebuilt API archive cleared the high and critical scan gate. The worker still fails it, and the Cloud host cannot enforce aggregate job limits. M15 has not started. No public service, binding quote, live payment, printer control or physical assignment was enabled.

## Follow-up image scan and skipped tests

Trivy 0.77.0 scanned the complete Linux amd64 archives on 2026-12-20 using the newly downloaded Docker Hub advisory database. The scan retained unfixed findings. Counts are package/advisory pairs. They do not measure reachability or account for flaws outside scanner coverage.

| Candidate and image ID prefix | Critical | High | Medium | Low | Unknown |
|---|---:|---:|---:|---:|---:|
| API `05a46897f1f6` | 0 | 0 | 18 | 10 | 10 |
| Worker `f2ae2baec852` | 3 | 75 | 172 | 129 | 14 |

The previous API count was 2 critical and 95 high. The worker previously had 8 critical and 187 high. The remaining 78 high and critical worker rows cover 60 distinct advisories in 26 packages. Trivy supplied no fixed Debian version for any of those rows. The signed Debian 13 package indexes checked here offered no newer PrusaSlicer, libsoup or libxml2 package.

| Priority | Package | Open advisories |
|---|---|---|
| Critical | `libsoup-3.0-0` 3.6.5-3 | CVE-2026-102560 and CVE-2026-2369, newly reported with this worker's GUI dependencies |
| Critical | `libxml2` 2.12.7+dfsg+really2.9.14-2.1+deb13u3 | CVE-2026-6653, also present in the earlier scan |
| High | `prusa-slicer` 2.9.2+dfsg-1 | Debian deferred fixes for CVE-2020-28594, CVE-2020-28595, CVE-2020-28596 and CVE-2020-28598 |
| High | Other worker dependencies | 71 affected package rows, including libsoup, SQLite, libxml2, Expat, util-linux libraries, GStreamer and WebKit |

The network-disabled worker passes normalized STL to the native CLI. These controls limit exposure. They do not resolve the advisories. Keep the CI gate for all high and critical findings. Evaluate a supported headless PrusaSlicer build to remove the GUI and WebKit dependency chain, then verify remaining library and engine fixes. A source build here exceeded the storage budget at dependency planning alone. Debian estimated 2,615 MB installed plus 549 MB of downloads.

### Build changes and evidence

- Both Dockerfiles use a digest-pinned Debian 13 Python build stage with distribution updates. [The runtime builder](../../scripts/runtime_root.py) copies the interpreter, required tools, libraries and package records to scratch images, omitting the shell, package managers and unused native modules. Trivy identified 13 Debian packages and the Python dependencies in the API, and 170 Debian packages in the worker. The API sets the CA path explicitly. CI checks default TLS trust, parser sandbox support and non-root ownership.
- PrusaSlicer changed from 2.5.0 to 2.9.2. The worker compares an STL export of the imported mesh with its normalized input before slicing. The synthetic 20 mm cube returned 3.70 g and 1,160 seconds. The transaction fixture records that real Docker test run. Existing profiles and history stay intact. A future approved build needs a fresh simulation profile revision. No schema migration was added.
- Only 188 MB of writable storage was initially available. The Docker daemon built the application layers. The runtime was assembled separately from the pinned Python distribution, signed Debian packages and hash-locked API wheels. Each archive combines the corresponding application layers and runtime. Trivy read both archives via `image --input`. Checks covered the config and layer digests, uncompressed layer hashes, image IDs, ownership and package records. The full multi-stage builds and a subsequent `docker load` still require a larger host.
- Docker tests used the application layers with the same runtime mounted read-only at `/usr`. An isolated copy of the controller added just that mount. The test worker ID in the cube fixture identifies that application layer image. The final archive has a different ID. Use neither test ID for a staging approval.
- The disposable test environment enabled `M14_TEST_RLIMITS_ONLY=1`. Docker reported no cgroup driver. The strict check rejected jobs before input, and the test run verified per-process limits, including CPU termination with exit 137. Positive enforcement of whole-job budgets remains unverified.

### Follow-up verification

| Check | Result |
|---|---|
| Combined security suite | 220 passed with no skips in 158.81 seconds. Includes the 33 Docker cases below, authentication and rate limits, receipt processing, input validation, transaction tests and the encrypted PostgreSQL restore drill. |
| Previously skipped Docker tests | All 33 passed. Coverage includes worker isolation, malformed archives, geometry, pricing, reservation races, payment references and production transitions. |
| HTTPS browser integration with the worker | All 28 flows passed using synthetic Telegram proofs, the production frontend, FastAPI and PostgreSQL. |
| API Docker smoke checks | UID and private upload ownership 10001, 148 trusted CAs, libseccomp loaded, receipt re-encoding and OBJ intake passed. |
| Python and repository checks | Ruff, mypy and Git whitespace checks passed. |

The original runs below are historical evidence. Before M15, rebuild the checked-in Dockerfiles on a host with sufficient disk and delegated cgroup v2, rescan both resulting images, resolve the worker findings and repeat the suite with the test relaxation unset.

## Threats and controls

| Boundary | Failure or abuse | Control and verification |
|---|---|---|
| Telegram to API | Forged or replayed identity, opaque origin, CSRF, another customer's IDs | Verify signed launch data server-side, deny proof replay, require current session, origin evidence and CSRF. Recheck current ownership and role on replays. Negative API and HTTPS tests cover cross-account files, owner actions, payments, revocation and login. |
| Gateway and request bodies | Slow writes, size ambiguity, overload | Reject duplicate, conflicting and malformed length headers. Enforce a 15-second JSON read deadline, byte counts and route-specific caps. Leave model streams under their reservation and upload deadlines. The loopback Caddy config limits headers to 16 KB and API bodies to 25 MiB. Uvicorn caps concurrency at 64 and idle keep-alive at five seconds. |
| Parser children | Host file reads, network calls, child creation, unbounded output | Initialize trusted codecs, open the intended model read-only and install default-deny seccomp before decoding. The API gives the child a clean environment, closes inherited descriptors, sets process limits and bounds stdout while reading. Startup failure rejects the input. Parser metadata, MIME, dimensions, 3MF units and error codes are allowlisted. The child still shares the host kernel and namespaces. |
| Browser and messages | Stored markup, unsafe names, malicious embedding | React text nodes, encoded attachment names, private binary responses, no sniffing, no caching, restrictive API CSP and production script policy. The loopback HTTPS gateway adds the document framing policy for specific Telegram Web origins. Physical client compatibility is pending. |
| Trusted controller to slicer | Malformed input, excessive aggregate resources, forged or stale result | Read-only job input, non-root UID, capabilities removed, no worker network, fixed profile provenance, bounded temporary storage, leases and result validation. Normal execution and image approval require effective cgroup v2 CPU, memory, swap and PID limits. The Cloud probe reported false. |
| Order, payment and production | Duplicate acceptance, reused transfer, double allocation, unapproved work | Separate design and print payment obligations, exact-version checks, idempotency keys, unique credits, locked allocations and immutable history. PostgreSQL races and customer/owner flows covered both winners and losers. |
| Recovery | Mismatched model and database, tampering, resurrected credentials | Restore a quiescent pair of GnuPG-encrypted backup files to a separate new database and private root. Reject tampering, revoke restored sessions before serving, preserve proof replay protection and recheck customer, other-customer and owner access. |

### Traffic and operational evidence

The additional in-process rate limit uses a burst of 120 requests per transport peer and refills at 10 per second. It holds at most 4,096 peer entries. It ignores client-supplied forwarding headers. A reverse proxy can share one bucket among many users. Keep the PostgreSQL-backed login and business limits. Before hosting, measure shared-proxy behavior and apply per-client limits at the trusted edge. The 144-request test fixes the budget clock and verifies 120 admissions and 24 rejections, including attempts to change the forwarding header. It measures admission behavior, not service capacity.

Count `security.response` events by status. These events carry elapsed milliseconds and a server correlation ID. They exclude raw URLs, request payloads, user IDs and addresses. Investigate sustained 408, 413 or 429 responses, any repeated 5xx or database-unavailable event, failed worker approval, stopped outbox entries and restore failures. The tests check redaction and correlation. No hosted metric collector, pager or sustained load benchmark was configured.

## Original verification before the image rebuild

Runs overlap. The full backend run used the real PostgreSQL 16 server on loopback. A recorded cube from a successful Docker slice supplies fixed inputs to transaction tests in their own disposable database. They check both the model and profile digests and use the actual API, transaction, reservation, lease and publication code. They do not execute the native slicer again.

| Command or test | Result |
|---|---|
| Backend `python -m pytest -q --tb=short -rf` with local PostgreSQL tools | 603 passed, 33 Docker-dependent cases skipped in 388.80 seconds. The encrypted restore and recorded-input transaction tests ran. |
| Focused parser, wire, encoding, printing and design suite | 166 passed. One real-worker test was excluded. |
| Focused M14 tests plus owner retry and design conversion | 44 passed. One real-worker test was excluded. Successful and failed job retries are checked separately. |
| Supplementary tests after collection | 3 passed. Filter startup failure prevented parsing. Two controlled process exits verified CPU probe status interpretation. |
| Docker smoke test | Two tests passed. A missing aggregate limit stopped a strict job before model input. A simulation-only job processed an STL cube under POSIX limits. The retained slicer image used the updated main and limits files mounted read-only for these two checks. |
| Docker suite and worker-enabled HTTPS | Incomplete. VFS exhausted the writable Cloud disk. The last native run reported 25 setup errors and six failures. A CPU test accepted a generic launch failure and was corrected to require exit 137. Its old result is excluded. The follow-up run above passed the corrected CPU test. |
| `alembic upgrade head`, `alembic check` and migration tests | Fresh upgrade succeeded. No new operations detected. Prior-version migration cases are included in pytest. The in-memory OpenAPI export matched the workspace schema. |
| `ruff check app alembic tests scripts telegram_bot ../worker`, `mypy app scripts telegram_bot ../worker`, `git diff --check` | Passed. |
| Mini App `npm run check`, `npx playwright test` | 178 frontend tests and 12 Chromium tests passed. Formatting, lint, type check, build and production mock exclusion passed. |
| `node scripts/test-auth-integration.mjs` without worker | 22 HTTPS flows passed with the production frontend, FastAPI, PostgreSQL and synthetic Telegram proofs. These checks used the test HTTPS proxy. |
| Caddy 2.11.9 and Uvicorn | Validated the Caddyfile and exercised the local TLS gateway. HTML returned 200 with the Telegram framing policy. Private API access returned 401 and an oversized command returned 413, both with framing denied. Compose configuration validated. |
| Dependency audits | `uv export --locked` and `pip-audit` found no known vulnerabilities in the exported lock. `npm audit` reported zero for the Mini App and API type generator. This excludes the OS libraries and tooling shipped by base images. |

The transaction tests cover the last available spool and capacity slot, concurrent use of one normalized payment reference, repeated order acceptance, alternate assignments, stale versions, expired holds, partial QC, failures, two reprints, refund and shipment handover. The combined flow pays for design, approves the exact proof, attaches the private manufacturing file, submits a linked print stage, rejects reuse of the design transfer, requires separate print payment and owner assignment, and finishes QC and handover. The delivery tests check the approved version and access rights.

## Original image findings before the rebuild

Trivy scanned two local Debian 12.15 images using the Docker Hub advisory database. The rows count package/advisory pairs. A single advisory may affect several packages. Exploitability in this application's paths has not been established.

| Image before Dockerfile updates | Critical | High | Medium | Low | Unknown |
|---|---:|---:|---:|---:|---:|
| Cached API `8c1eaa0f9ec1` | 2 | 95 | 205 | 129 | 11 |
| M14 worker test layer `2f0c9237bc6a` | 8 | 187 | 368 | 280 | 47 |

Both images flagged SQLite CVE-2025-7458 and zlib CVE-2023-45853. The worker also flagged FreeImage CVE-2024-31570, GLib CVE-2026-58016, OpenEXR CVE-2023-5841, CVE-2026-42216 and CVE-2026-42217, and libxml2 CVE-2026-6653. No fixed Debian version was listed for these critical rows. Validate package applicability, including the affected zlib component. The application uses PostgreSQL, and the slicer receives normalized STL. These restrictions reduce exposure but do not close the findings.

The original scan listed fixes for 18 high API and 15 high worker package rows. The follow-up scan above supersedes these counts. Verify the gateway and Telegram sessions on physical clients and test aggregate enforcement under load before staging. Only isolated recovery was exercised. Offsite scheduling, key custody, operational recovery targets and alert delivery still need deployment evidence.

## Reproduction and changed paths

- Run `docker compose -f deploy/staging/compose.yaml up -d --wait` with a fresh disposable `M14_TEST_PASSWORD`. Use a loopback `TEST_DATABASE_URL` for `3dps_test_m14` on port 55467. Set `M14_POSTGRES_CONTAINER` to the Compose postgres container ID, or use matched PostgreSQL tools with `M14_LOCAL_PG_TOOLS=1`. Install GnuPG. The test database is cleared by pytest. Stop this disposable project after the drill. The database uses tmpfs.
- The restore drill uses synthetic data, a random test-only key supplied through a pipe and a fresh target. It exercises `pg_dump -Fc` and `pg_restore --single-transaction --exit-on-error`, verifies missing files fail closed and restores only validated opaque keys. Discard the temporary key after the drill. A real recovery requires a separately protected key and a consistent backup of all ready files.
- Build both images as in `.github/workflows/authentication.yml`. Use `scripts/scan-images.sh API_IMAGE WORKER_IMAGE`. Supply the worker's immutable local image ID as `M06_TEST_WORKER_IMAGE` and run pytest in `backend`. Leave `M14_TEST_RLIMITS_ONLY` unset for release evidence. Run the HTTPS test with a separate, migrated `3dps_test_browser` database. No real bot credentials are needed.
- API changes are in `backend/app/main.py`, `intake/{isolation,validation,receipt}.py`, `analysis/{sandbox,tasks}.py`, `backend/scripts/{process_tasks.py,test-postgres.sh}` and `backend/Dockerfile`.
- Worker and gateway changes are in `worker/{main.py,limits.py,Dockerfile}`, `deploy/caddy/Caddyfile`, `deploy/staging/compose.yaml`, the authentication workflow and the scan script.
- Tests are in `backend/tests/` under `test_m14_*.py`, `m14_recorded_cube.json`, `conftest.py`, `test_analysis.py`, `test_design_intake.py` and `test_worker_sandbox.py`. Security, API, printing intake and worker operations documentation was updated.
- No M14 schema, migration, role or public response model changes. Existing M13 changes are preserved. The next step is an M14 security review and re-verification of the blockers.
