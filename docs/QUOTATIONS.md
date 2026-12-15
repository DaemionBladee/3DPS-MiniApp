# M08 · Simulation quotations

One submitted stage request owns a quotation thread. Open **Quotes** from either authenticated workspace or use **Open quotation review** on the pricing panel. The owner sees the desk at `/owner/quotations` and customers see their own inbox at `/app/quotations`. Each path accepts a request UUID as its last segment. Telegram opens the same protected page. The signed-in role controls navigation, and the API independently checks each read and write.

## Using the workflow

1. Submit a printing request or a design brief. Existing submitted requests are visible without a data backfill. New submissions queue a private owner alert.
2. The owner can ask a question or decline with a reason before pricing. A reply resumes the review. These messages clarify the existing specification. A different file, quantity or specification requires a new intake. M04–M06 freeze submissions and their worker provenance in PostgreSQL.
3. Open the request to inspect private files and analysis or agree a design scope. Use the M07 pricing panel for a current estimate. See [pricing configuration](PRICING_POLICIES.md). Missing inputs, an unagreed scope, stale pricing, incomplete costs or an error block preparation. Every M08 offer needs owner review, including a Level 2 candidate.
4. **Approve & draft** starts the next version. The initial customer line covers the agreed design service or the entire printing batch. A separately measurable delivery fee is split out where applicable. Review quantities and details alongside the document. Edit descriptions, units, customer notes, private notes and validity. Saving recalculates the total on the server. A manual change to the total requires an internal explanation. Confirm publication of the saved version.
5. The customer can accept, decline with an optional reason, or ask a question. The confirmation shows the exact version and amount. Asking a question retires the offer immediately. The owner can answer in the replacement document or ask for more information. An accepted decision is final for this request.
6. The desk orders work by priority, with filters for stage, status, customer or request text and number. The expiring filter covers the next 15 minutes. Status counts apply to the search and stage across pages. Paste a request reference such as `#A1B2C3D4` or an offer number such as `Q-1234ABCD` to find its thread. Customers can find previously issued versions. Private drafts are excluded from customer searches. A withdrawn price remains in version history and disappears from the inbox total.
7. Refresh to pick up changes made in another session. If a change arrives while a confirmation or draft is open, submission is blocked. Copy any unsaved notes before closing the form, review the latest details and start the action again.

## State and persistence

The submitted specification, stage revision, frozen file lineage, M05 workflow and M06 task status remain authoritative in their existing tables. M07 includes the request version in its source checksum. A separate quotation review sequence prevents a message or a save from invalidating the estimate. This is a stage-specific projection of the review workflow. A reply appends a new review position and grants no approval. Changes to submitted specifications are outside M08.

| Review before command | Actor and command | Review after command | Document effect |
|---|---|---|---|
| Submitted with no journal | Backend | pending_review | None |
| pending_review, changes_requested or expired | Owner clarify | clarification_requested | Required message |
| clarification_requested | Customer reply | pending_review | Required message |
| pending_review, changes_requested or expired | Owner reject | rejected | Required reason, terminal |
| pending_review, changes_requested or expired | Owner approve | draft | Create next version from current M07 estimate |
| draft | Owner save | draft | Recalculate editable lines and record new sequence |
| draft | Owner publish | issued | Approve exact terms and set test_issued |
| issued | Owner revise | draft | Set previous version to test_superseded and start fresh draft |
| issued | Customer request_change | changes_requested | Required message, set test_superseded |
| issued | Customer accept | accepted | Set test_accepted once, terminal |
| issued | Customer decline | rejected | Set test_declined, terminal |
| issued | Database clock reaches deadline | expired | Set test_expired, preserve history |

The application always creates simulation offers. PostgreSQL migration `0007_quotations` follows `0006_pricing_eligibility`. It adds two tables.

- **quotations** stores a UUID per numbered request version, simulation mode, document status, approval, validity, timestamps, customer and internal notes, balanced JSONB sales lines and a NUMERIC(28,8) total. The composite estimate/request/customer foreign key pins the immutable M07 estimate, including specification revision and hash, stage, payment category, source hash, policy version and snapshot. This keeps a single authoritative copy of the model/profile and private cost basis. A partial unique index allows at most one draft, issued or accepted version per request. M03 already enforces one request per project stage.
- **quotation_reviews** is an append-only journal keyed by request and sequence. It references the same request’s document and its immutable audit row. Customer-visible questions and reasons are stored on the audit row. Private notes stay on the document. Approval, creation, updates, publication, reissue, supersession, expiry and responses are audited. Customer views omit draft activity and never serialize private cost records.

Triggers check the initial state, legal transitions, exact draft publication, immutable issued terms, terminal responses, line balances and presence of a matching transactional audit event. SQLAlchemy writers use the M03 session and idempotency locks, M07 configuration lock and request row lock in that order. Approval checks use the estimate and stage under lock. Customers cannot supply financial fields. The service accepts plain decimal strings using M07's eight-place limit. Server Decimal arithmetic applies the stage rounding increment to permitted totals. Design uses whole XTR, printing uses MMK. No conversion, cross-stage sums, discounts or negative lines are supported.

Publication and acceptance recheck M07 freshness, including the current source, availability, scope, profile, policy and estimate. A later policy never rewrites history. A stale offer cannot be accepted. Refresh pricing and issue a new version. Validity defaults to 30 minutes and is configurable from 1 to 1,440 minutes. Publication caps it at estimate expiry and the next UTC midnight because the evaluation day is part of M07 provenance. Review and list reads derive expiry from the PostgreSQL clock. A background sweep records expiry and sends a customer alert. Reissue can record a due expiry in its own transaction before the sweep. A clock-based rejection works with the bot stopped.

## HTTP contracts

Use the existing same-origin client, secure session and generated OpenAPI types. The base paths are `/api/v1/owner/quotations` and `/api/v1/quotations`.

| Method | Suffix | Contract |
|---|---|---|
| GET | Base | Queue with counts, items and more. Optional search, stage, status, sort (priority, recent or expiry), limit (1–100) and offset (0–10,000). |
| GET | /{request_id} | Role-specific thread, current sequence, item, history and newest-first documents. Owner includes current private M07 projection. |
| POST | /{request_id} | Role-specific discriminated command and committed receipt. The client reloads the thread after success. |

Send the current sequence and item version, an action from the table, an Idempotency-Key header and X-CSRF-Token. Before version one, send version zero. Approve, revise and save include estimate_id. Save includes public lines, validity_minutes, notes and internal_notes. Clarify, reply, request_change and reject require a trimmed message of 1–500 characters. Decline may omit it. Reuse the same key for a retry with the same payload. A mismatched key payload, stale state or invalid transition returns 409. Invalid fields return 422. Role denial is 403 and another customer’s thread returns 404. Existing origin, rate, session rotation and revocation checks apply.

## Running and operating

Apply `alembic upgrade head` against a reviewed simulation database before starting the current backend and bot. The downgrade to 0006 restores the M03 outbox and M06 audit constraints on an unused installation. The downgrade refuses to erase M08 history or alerts. Retain a backup before migrating business data.

The existing Aiogram process runs the expiry sweep and M03 outbox consumer alongside polling. The Compose bot profile now joins the internal database network. Only quotation event types are selected. Customer recipients must match the request owner and remain active. A null recipient is reserved for a quotation owner alert. Delivery resolves the first active configured owner by Telegram ID, excluding the customer. The intended deployment has one operator. Both parties need to have started the bot privately.

| Recipient | Events |
|---|---|
| Owner | review, reply, request_change, accepted, declined |
| Customer | clarify, reject, published, reissued, superseded, expired |

Only a generic event message and authorized Mini App link go to a positive private chat ID. Outbox payloads contain request ID and optionally version. The consumer locks one due row with SKIP LOCKED, bounds the provider call, marks sent on success and backs off failed sends up to an hour. Provider failure cannot roll back the committed business command. Telegram does not support exactly-once send acknowledgements. A crash or lost acknowledgement after provider acceptance can repeat an alert. Opening a link never performs a decision. There is no pre-expiry Telegram reminder, preference management or dead-letter dashboard in M08.

## Handoff to M09

M08 stops at a committed test acceptance. M09 must revalidate the exact accepted snapshot, project, customer, stage, mode, currency, category and eligibility under locks, then create one order and one stage obligation atomically and idempotently. Payment, capacity holds, inventory, production and live gates remain outside this milestone. The pre-existing M05 simulation fixture remains separate.
