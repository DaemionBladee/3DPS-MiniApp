# Security requirements and verification plan

## M14 release status

Read the [trust boundaries and recovery runbook](operations/STAGING_AUDIT.md) and
[observed results](reports/M14_RELEASE_CHECKS.md). The release check blocks
promotion for high or critical findings on any image or missing cgroup evidence.
The simulation environment never opts into real transactions or device control.

## Input validation and output encoding

The API checks the [wire format](API_CONTRACTS.md#command-validation) before
Pydantic validates the command. Owner reasons, design deliverables and release
notes must meet their minimum lengths after trimming. Telegram profile names
must be single-line. Text validation blocks explicit bidirectional overrides and
isolates while preserving normal multilingual text and emoji.

React renders message bodies, names and proof text as text nodes. Store the
original text and let the renderer escape each output context. Support messages
use automatic text direction and names are isolated from adjacent labels.
Notification and support links accept only known destinations for the current
role. Backend authorization still applies on every resource. The production
build restricts script execution to the same origin and the Telegram SDK.
The [loopback Caddy gateway](../deploy/caddy/Caddyfile) restricts framing to the
same origin and named Telegram Web origins. Verify this policy on supported
clients before hosting. The API disallows all framing.

Private downloads use an encoded UTF-8 attachment name and a fixed ASCII
fallback. API responses disable MIME sniffing, caching and cross-origin resource
use. The client verifies media types before creating a blob URL. Only validated
file extensions are eligible for browser downloads.

Receipt decoding runs in a separate process with cleared environment, closed
inherited descriptors and CPU, memory and wall-time limits. Only a bounded JPEG
re-encoded from the image pixels is stored. The subprocess shares the API host's
filesystem and network namespaces. A default-deny Linux seccomp filter prevents
opening additional files, making sockets, starting children or executing programs
before any untrusted bytes are decoded. Failure to load the filter stops parsing.
A target-host isolation review is still required.

## M05 design file and approval boundary

Design attachments reuse M04 reservations, quotas, quarantine, checksums, recovery
and CSRF/Origin/current-session authorization. Raster images require bounded
Pillow verification/full decoding; plain UTF-8 TXT is the only document type.
SVG/PDF/Office/active-content uploads are unsupported. Published review previews
are distinct from unreleased manufacturing files. Customer approval/scope rights
never grant a manufacturing download or paid-work authority. Derived print files
also remain private to Owner. Scope/version/review commands are exact-version,
idempotent and audited; simulation fixtures never become financial evidence.
See [ADR 0005](adr/0005-design-intake-and-lineage.md). OS sandbox, public intake
hardening and actual Telegram device gates remain outstanding.


Implemented security includes M02 verified Telegram sessions, M03 resource
permissions and M04 private uploads. See [AUTHENTICATION.md](guides/AUTHENTICATION.md),
[PRINTING_INTAKE.md](guides/PRINTING_INTAKE.md) and ADRs 0002–0004. Uploads are not
public/static assets. Structural validation runs with cleared environment,
closed inherited descriptors, resource limits and the same syscall restrictions
as receipt parsing. The API validates the child response against the requested
format family, exact MIME, fixed diagnostics and bounded metadata. See the
[M14 audit](reports/M14_IMPLEMENTATION_REPORT.md) for release blockers and test coverage.

## Primary risks
- Forged Telegram identity; stolen Telegram session; owner impersonation.
- IDOR: customer reads/edits another customer's order/file/payment.
- Unsafe uploads (malformed STL/OBJ/3MF, compressed 3MF bombs, archive traversal) and crashes/RCE in parsers/slicers.
- Forged payment receipts, duplicate payment confirmations/refunds, **reused bank transaction credit across different orders**, unauthorized price changes.
- Inventory reservation race conditions and unauthorized printer control.
- Secret exposure, database/Redis exposure, inadequate backups and retention.

## Authentication
- Receive **raw** `Telegram.WebApp.initData` from React; verify on FastAPI using the **official Telegram HMAC flow** with the bot token held only on server. Reject duplicates, missing fields, invalid hash, future/expired `auth_date`, wrong bot context, malformed user ID.
- Check Telegram documentation for signed initData format (be careful: HMAC validation data-check-string differs from third-party Ed25519 mode). Prefer well-tested validation library with maintained upstream; pin and test known vectors.
- On success, provision normal customers by verified `telegram_id`; only operator-authorized configuration may grant `owner`. Owner ID must be explicitly configured/seeded via restricted out-of-band step. Never grant owner to "first user".
- Establish random opaque session ID; store only hash server-side, expire/revoke sessions, protect cookie with `Secure`, `HttpOnly`, `SameSite` and appropriate `__Host-` prefix on the HTTPS apex path.
- For cookie-authenticated mutations, implement CSRF protection (synchronizer token or a correctly bound double-submit pattern) **plus Origin/Referer validation as defense in depth**; also validate Origin for the login endpoint that creates the session. Disable cross-origin credential access by default; keep Mini App and API same-origin.
- Don't store bot token or session identifier in localStorage; avoid secret logs, query strings and analytics payloads.
- Owner account: protect Telegram login with 2-step verification and device lock; step-up confirmation on high-impact operations if feasible.

## Authorization
- Backend policy per action: customer can manage only owned drafts/quotes/orders/files; owner can manage all resources, with audit. Validate both role and relationship at DB query/service layer.
- Deny by default; tests must cover guessed entity IDs, user switching, expired sessions, owner-only mutations, and file download paths.
- Never rely on React route guards, button visibility, URL path, `role` JSON field or Telegram `start_param` as proof of authorization.
- All owner approvals and payment verifications record actor, reason, timestamp and relevant versions.

## File handling and slicers
- Allowlisted formats by actual content: STL, 3MF, OBJ, limited reference image types. Validate size, count, archive entries, decompressed size and ratios; reject nested/unsafe 3MF entries, symlinks/path traversal and suspicious resources. Establish upload quotas per user.
- Store raw files in private quarantine with generated storage keys; never serve user-uploaded names directly as paths. Clean and sanitize display names.
- Workers operate with non-root identity, read-only root filesystem where possible, dropped Linux capabilities, restrictive seccomp/AppArmor where available, resource limits, bounded timeout, bounded logs, no shell injection, and no network egress or secrets (especially bot token, DB credentials and printer API credentials).
- For increased risk and external uploads, isolate parsing/slicing in a separate VM or strong sandbox; Docker alone is not a complete isolation guarantee.
- Material geometry/scale warnings -> manual review. Do not allow customer-controlled G-code/config to be executed as trusted printer commands.
- Private downloads require current authenticated user and per-file owner/owner-role check. Any signed URL must be short-lived and scoped.

## Finance and business integrity
- A screenshot is evidence, **not payment confirmation**. Owner checks actual bank/payment record; backend records verification and transaction reference with audit.
- Full stage payment before work; payment status and order status independent. Separate `simulation` and `live` records; a test offer, receipt or payment cannot be promoted to live on feature-toggle changes. Duplicates blocked using idempotency keys, provider charge IDs and unique constraints.
- Pricing engine versioned, deterministic with Decimal/NUMERIC; all binding quotes (even manual) require `BINDING_QUOTES_ENABLED` and relevant category gate; automatic final quotes additionally require `AUTO_QUOTE_ENABLED`, model validation and calibration. Unknown -> owner review.
- Admin pricing changes, refunds and reservation adjustments audited. Use immutable `payment_credits` with unique normalized provider/account/transaction keys; check bank reference uniqueness against the actual payment method, and reject double credit across concurrent attempts. Prevent competing owner approval requests from both committing. For **printing-stage checkout**, verify valid **real spool and capacity** holds before charging; M09 simulated adapter can never authorize a live payment before M10/M11 and record safe, auditable hold/refund resolution if payment succeeds but stock/assignment fails. **Design-only stages do not depend on printing stock or printer assignment.** Digital-only design purchases inside Telegram require Telegram Stars (`XTR`); physical-print payment methods are separately reviewed. See `docs/PAYMENTS_COMPLIANCE.md`.
- Sensitive ownership changes/payment destination updates require explicit owner confirmation and audit.

## Runtime and deployment
- Public: Caddy HTTPS gateway only; allow SSH from restricted sources and only when necessary. No public Postgres 5432, Redis 6379, FastAPI 8000, slicer worker or printer control interfaces.
- TLS certificates automatically renewed, HTTPS redirect, HSTS after validation, relevant CSP/security headers, cookie defenses, upload size and API rate limiting.
- Run pinned supported images, non-root users, minimal packages, no exposed Docker socket to app containers; use CI vulnerability scanning and routine dependency updates.
- Separate dev, staging, production credentials, data and feature flags. Never connect staging to real printer or production payment provider.
- Backups: encrypted off-site DB + object/file storage; defined RPO/RTO; regular restore test in staging; rotate keys; documented incident playbook.
- Logs: correlation ID, event codes and sanitized metadata; do not log full models, passwords, signed Telegram initData, session cookies, payment receipts or secrets.
- Alerts: auth anomalies, repeated 403/401, worker crashes, low disk, failed backups, API unavailable, repeated payment verification failures.

## Minimum pre-release security test matrix
| Attack/failure | Expected behavior |
|---|---|
| Tampered Telegram initData | 401; no session |
| Expired/replayed initData outside allowed window | 401 |
| Customer GET `/owner/*` API | 403 |
| Customer changes `order_id` to another customer | 404/403; no data leak |
| Customer guesses private model file ID | 404/403 |
| Upload malformed STL / oversized 3MF archive | Reject or quarantine; no worker escape |
| User tries to submit role=owner | Ignored/forbidden |
| Payment receipt uploaded | Remains unverified |
| Customer tries `/payments/:id/verify` | 403 |
| Duplicate quote acceptance | One order only |
| Concurrent reservations for last filament | One succeeds; no negative balance |
| Concurrent capacity holds for last eligible printer window | One succeeds or owner hold; no time oversell |
| Two owner assignments target an overlapping physical printer time slot | Only one approved slot; second rejected or rescheduled |
| Same verified bank transfer referenced by two different orders | Second credit rejected; no double-paid obligations |
| Two accepted quote versions for one stage | Only one active payable order |
| Design service without any STL items | Valid design quote/order; secured digital delivery after paid/approved |
| Duplicate design-to-print conversion | Exactly one derived print request tied to approved design version |
| Mixed partial QC/reprints | Fulfillment requires ordered quantity QC-passed, no double-consumption |
| Printing checkout started with missing/expired stock hold | Reject before charging; require refreshed reservation |
| Payment settles but stock/capacity becomes unavailable | Owner hold, no production; audited reschedule/substitution/refund path |
| Design-only paid stage without a printer | Allowed after stage-specific verified payment and scope approval; no filament reservation |
| Stale approval after requirements edit | 409 / new review required |
| Slicer timeout/uncertainty | Manual review; no binding quote |
| Mock auth in production | Startup failure or explicit rejection |
| Simulation offer/payment after switching live flags | Still simulation-only; no real debit, real job or live order |
| Owner tries manual binding quote with `BINDING_QUOTES_ENABLED=false` | API refuses; only test estimate/simulation offer permitted |
| Owner tries live checkout before category-specific approval | API refuses; no payment obligation becomes payable |
| Digital design attempts MMK bank checkout in Telegram | API rejects by category; UI does not offer it |
| Telegram Stars callback is duplicated/tampered | Reject spoofed event; charge credited at most once |
| Production requests with no actual printer/calibration | Rejected; simulation-only |
| Database backup restored in staging | Complete and consistent restore |

## References
- Telegram Mini Apps: https://core.telegram.org/bots/webapps
- OWASP ASVS: https://owasp.org/www-project-application-security-verification-standard/
- OWASP File Upload Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
- OWASP CSRF Prevention Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html

## M06 execution implementation and verification limit

Model geometry and native slicing execute only in the dedicated sandbox image;
the trusted orchestrator alone accesses PostgreSQL/private storage/Docker. API
containers do not receive Docker access. Worker input is checksum-verified and
minimal; environment clearing prevents inherited proxy/server secrets. Runtime
requires network-none, nonroot, read-only root/input, no capabilities,
no-new-privileges and seccomp. Bounded tmpfs, hard POSIX budgets, timeouts and
bounded output prevent unbounded native execution. Profiles are numeric and
allowlisted; raw 3MF settings/hooks never reach the slicer. The backend validates
strict output, image/executable/config/file/spec/revision provenance and current
leases; immutable SQL triggers and atomic audit/outbox publication provide defense
in depth. Current authorization also guards idempotency replays.

Cloud verifies actual network/credential/filesystem isolation and hard process
limits but **does not establish aggregate cgroup CPU/RAM/PID enforcement** on its
rootless daemon. Target-host verification and a dedicated VM/microVM assessment
remain public-worker release prerequisites. See [WORKER_OPERATIONS.md](operations/WORKER_OPERATIONS.md).
M02 sessions/CSRF/Owner provisioning and all disabled live gates are preserved.

## M07 implementation boundary

M07 estimate evaluation requires current session/resource authorization, CSRF/Origin and idempotency. Owner configuration and private cost projections are server-authorized. Immutable SQL simulation/test_estimate constraints prevent promotion; no acceptance/payment action exists. Customer DTOs omit internal rates/margins. See [PRICING_POLICIES.md](guides/PRICING_POLICIES.md).

## Telegram iOS opaque-Origin compatibility

Origin `null` is not identity or same-origin evidence. The login-only pre-session
path requires JSON plus fresh HMAC-verified, single-use Telegram initData and the
existing shared rate limiter. Other opaque-origin mutations require the real
session and session-bound CSRF before route execution. Present Fetch Metadata and
Referer must corroborate same-origin use; hostile/ambiguous evidence overrides
valid credentials and is rejected. When embedded clients omit those headers,
cryptographic proof/CSRF plus browser same-origin/preflight protections remain the
independent controls. Missing Origin on writes is still rejected, and no CORS
permission is granted to null or foreign origins. Cookie, role, replay and live
feature gates are unchanged. See [the complete policy](reports/IOS_AUTH_ORIGIN_FIX.md).
