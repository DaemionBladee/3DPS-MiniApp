# M14 security, recovery and release checks

**Decision — simulation review only.** A successful rehearsal is necessary for staging. Promotion also requires a clean [release check](#release-check), target-host evidence and actual Telegram client results. See the [runtime verification](M14_RUNTIME.md). No staging site, real bot, payment provider or printer is needed for the local exercise.

## Threat model

One customer controls every browser field, URL, body, file and retry. The server establishes the two roles. The single owner can approve simulated business actions. The trusted controller can start a local container and access private source data. The untrusted worker receives one verified model and a bounded manifest. A database, backup or host administrator is inside the trust boundary and must be separately restricted.

| Boundary and risk | Controls and verification | Residual action |
|---|---|---|
| Telegram to API, forged or reused identity | Raw signed proof, age and replay checks, explicit owner IDs, opaque secure cookies, revocation, narrow opaque-Origin rules and concurrent rate limits. See auth, request security and iOS tests | Enable owner two-step verification and device lock. Test real WebViews |
| Browser to API, cross-account reads and unauthorized decisions | Direct API tests enumerate protected routes, require a session and CSRF, deny customer owner reads and exercise foreign IDs. Commands lock the current principal and apply per-resource permissions, versions and idempotency | Repeat negative tests after adding any route. Never grant access from a link |
| Browser to intake, resource exhaustion | Writes have a 15-second body deadline and a 32 KiB default budget. The exact checkout route allows 710,000 bytes for encoded test proof. Model and design upload routes use their own stream, quota, checksum and deadline checks. XML complexity is checked during parsing | Enforce upstream header, body and connection limits at the HTTPS gateway. Verify the receipt and model subprocess filters on the intended host |
| Private files and receipts | Only validated objects are readable. Private storage checks the ready directory and descriptor, link count, type, size and SHA-256. Receipt previews require the current authorized order. Design release checks the exact version and contract | Use dedicated private storage with restricted parent directories and no public mounts |
| Controller to slicer | Approved image, executable and configuration hashes. No network, credentials, host socket or full model store. Non-root UID, read-only root and inputs, seccomp, no capabilities, no new privileges, tmpfs, resource limits and timeout probes | Native dependencies and host aggregate limits are release gates. Keep untrusted processing away from the trusted controller and assess a dedicated VM |
| Payment, quotation and fulfillment | Tests race quote versions, competing reservations, repeated references, owner approval and reprints. Credits are immutable. Screenshots remain evidence. Only explicit owner verification settles a simulated obligation. The report segregates currencies and modes | Keep every live gate disabled. Reconcile any uncertain external transfer manually |
| Telegram and logs | Private links are reauthorized. The outbox uses immutable event identity, bounded attempts and redacted errors. Security logs use server-defined event names, status, duration and correlation IDs | A lost acknowledgement can repeat a Telegram alert. Freeze the dispatcher during recovery |
| Data loss or replay after restore | One quiesced snapshot, authenticated encryption, restore to a new database and storage root, revoked sessions, verified checksums, financial replay and isolation tests | Ticket the restore, review pending alerts and leases, rotate exposed credentials and reconcile newer ledger entries before cutover |

## Disposable rehearsal

Use a Linux machine with Docker and Compose v2, GnuPG, Python 3.12, uv and the project Node version. Start in a clean shell without live credentials. The scripts set their own database target. Normal tests reject non-loopback database targets. Use a trusted local Docker daemon only.

```sh
(cd backend && uv sync --frozen)
deploy/staging/rehearse.sh
```

The rehearsal and CI share [one Compose file](../../deploy/staging/compose.yaml). CI sets `M14_TEST_PORT=55467`. The rehearsal creates a unique Compose project, a PostgreSQL 16 service running as UID 70 on a random loopback port and a tmpfs database. It checks migrations, recovery, authorization, rate limits, bounded load and small-domain invariants. It cleans up its project on exit. Staging uses the empty-fixture mode of the shared PostgreSQL image. Never mount an existing Debian database volume into the Alpine image.

For the real slicer, both roles and the complete linked design-to-print flow, install Chromium and run the extended rehearsal. Use a free loopback port 18002 for FastAPI and 18443 for the synthetic HTTPS gateway. An installed system Chromium can be selected with `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`.

```sh
(cd miniapp && npm ci && npx playwright install chromium)
docker build -f worker/Dockerfile -t audit-slicer .
export M06_TEST_WORKER_IMAGE="$(docker image inspect -f '{{.Id}}' audit-slicer)"
deploy/staging/rehearse.sh --browser
```

The browser uses generated signing fixtures, verified HTTPS sessions, a production frontend build and a second disposable database. Do not activate a test worker image against a business profile. A changed image requires an explicitly approved profile revision. See [worker operations](WORKER_OPERATIONS.md).

### Cloud hosts without cgroup delegation

The normal rehearsal uses the same worker invocation as staging. When the Docker
driver is `none`, a local synthetic regression can instead be run with
`M14_SYNTHETIC_FIXTURES=1 deploy/staging/rehearse.sh --browser`. Use the same per-command
prefix for pytest on disposable fixtures only. The trusted CLI additionally
requires `APP_ENV=test`, a loopback host, no URL query options and a database
name starting with `3dps_test`. The flag never comes from an API field. The
worker still uses the normal Docker restrictions, POSIX hard limits, read-only
input and native parser. Its result carries null cgroup evidence. The release
script rejects the opt-in and normal dispatch rejects those results. A successful
fixture run cannot certify a host. Never export the flag in service settings.

## Recovery drill and incident response

The opt-in test `backend/tests/recovery_drill.py` is a small synthetic rehearsal. It keeps the archive in memory until GnuPG encrypts it with AES-256 and a random one-use passphrase delivered through a private descriptor. It tests truncation and wrong-key rejection before restoring. It creates and removes only its own fresh destination database. The test key is intentionally not retained. This is unsuitable for recurring operational backups.

For a real recovery use the following procedure.

1. Record the incident, last successful verified backup, database revision, image digests and expected loss window. Stop API writers, uploads, cleanup, bot dispatch, expiry and worker dispatch. Block external access. Preserve the original installation and all evidence.
2. At a consistent point capture a custom-format PostgreSQL dump and a snapshot of the private store including every referenced ready file. Inventory hashes, leases and pending transfers. Encrypt before transfer using a separately managed recovery key. Store immutable copies off-host with access logging. Verify retrieval and integrity before writing the backup-success marker.
3. Restore to a new private database and storage path using matching PostgreSQL, extension, schema and application versions. Verify authenticated decryption before loading. Use a single transaction with immediate abort on errors. Reject unexpected object keys, links, missing objects or size/hash mismatches. Never expose quarantine or bind over an existing store.
4. Revoke restored sessions. Disable outbound notifications and all external side effects. Check migration head, row counts, foreign keys, immutable credit uniqueness, per-currency balances, pending transfers, reservations, elapsed leases, approved versions and production quantities. Test fresh logins for the owner, original customer and a different customer. Compare against independently retained records newer than the snapshot.
5. If checks fail, isolate the destination, retain diagnostics without customer content and try an earlier verified copy. Require owner sign-off for any cutover. Rotate compromised credentials, reconcile pending alerts without blind replay, then monitor the service before resuming writes.

Proposed simulation objectives are a recovery point within 24 hours and service restoration within 60 minutes. Verify backups daily, exercise restore monthly and after storage or schema changes. These are proposed targets. The fixture runtime cannot establish off-site recovery time or a business recovery commitment.

## Monitoring

Run the check in the trusted API environment every five minutes with a bounded log window. Its input is application event logs. The output contains aggregate counts and alert names only. The backup supervisor owns the success marker and updates it only after verifying the remote backup.

```sh
set -o pipefail
docker logs --since 5m "$API_CONTAINER" 2>&1 | docker exec -i "$API_CONTAINER" \
  python scripts/check_operations.py --backup-success /run/backup/verified
```

Exit 0 means no threshold fired. Exit 1 requires review. Exit 2 indicates a failed check. Route failures to a private operator channel. Also monitor the HTTPS health endpoint independently and alert on failed requests, invalid TLS or a missing monitor heartbeat. Use owner-only readiness to check the schema. Never forward raw request logs or customer content. No external alert destination is configured by this milestone.

| Signal | Initial review threshold per check |
|---|---|
| 401 or 403 responses | 10 |
| 429 responses | 5 |
| Failed verification requests or rejected proofs | 3 per counter |
| 5xx response, failed task, expired lease or stopped notification | 1 |
| Available private disk | Below 10% or 1 GiB |
| Backup success marker | Missing, in the future or older than 24 hours |

Review correlation IDs and immutable history before acting. Pause affected writes on unexplained settlement, repeated parser failures or storage corruption. Revoke credentials if compromise is suspected. Restrict access to the affected component and repeat the recovery and authorization tests before reopening it.

## Release check

Use a current Trivy database and the actual immutable image IDs. The manual GitHub Actions job verifies the scanner checksum. Repeat on the intended worker host with cgroup v2. CI runner success does not establish deployment-host limits.

```sh
docker build -f backend/Dockerfile -t audit-api .
docker build -t audit-db deploy/postgres
export M14_API_IMAGE="$(docker image inspect -f '{{.Id}}' audit-api)"
export M14_DB_IMAGE="$(docker image inspect -f '{{.Id}}' audit-db)"
export M06_TEST_WORKER_IMAGE="$(docker image inspect -f '{{.Id}}' audit-slicer)"
(cd backend && .venv/bin/python -m pytest -q tests/test_worker_sandbox.py)
deploy/staging/release-check.sh
```

Reject scanner failures, high or critical application dependencies, high or critical findings on any of the three images or unverified cgroup limits. The preflight reads `cpu.max`, `memory.max`, `pids.max` and `memory.swap.max` inside a private cgroup namespace. It requires at most one CPU, 768 MiB, 32 PIDs and no additional swap. A second container must return matching values and the approved native CLI version. The manual workflow also exercises both workspaces on the verified image. Per-process POSIX budgets complement the aggregate checks. Review noncritical findings and patch availability after every rebuild. Never silently exclude unfixed findings.

## Telegram checks deferred to final polish

The owner deferred live bot integration and device testing. Keep these checks pending until that stage. Synthetic launch tests provide simulator evidence only.

Use a dedicated staging bot and HTTPS origin only after the release checks pass. Test Telegram iOS, Android, Desktop and Web with two customer accounts and the single owner. Record client versions, UTC time, build SHA and redacted correlation IDs. Check cold start, opaque-Origin sign-in, account switching, logout, expired sessions, denied cross-role links, file picker, interrupted upload, proof enlargement, manual verification, private alerts, muted categories, support replies and back navigation. Verify an interrupted confirmation can be retried without duplicating a credit. An actual private-chat delivery and a blocked-recipient recovery must be witnessed before sign-off.
