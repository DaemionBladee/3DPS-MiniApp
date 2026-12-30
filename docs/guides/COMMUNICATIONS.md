# Notifications, support and reports

M13 uses one Telegram bot and the existing transactional outbox. Orders, bank transfers, production and inventory remain simulations. A notification cannot authorize a payment, reprint, handover or file download.

## Test both workspaces

1. As a customer, open an order and choose **Order support**, or open **Help** and find support. Choose **New** to select a submitted request without a conversation. Send a question. Keep credentials, bank data and proof images out of messages. Use the private payment screen for proofs.
2. As the owner, open the bell and find **Customer needs support**. The alert hides the message text. Open it, check the linked request or order and reply. **Support → Your turn** collects conversations waiting for you. **Open** includes both sides of the queue.
3. Return to the customer inbox. Open the reply, then choose **Resolve** and confirm. Either side may reopen the conversation by sending a new message. Older messages are available in pages of 30. Support has its own version and leaves the order and approval histories unchanged.
4. In **Notifications → Settings**, mute a Telegram category and save. The next eligible update still appears in the Mini App. Opening a notification marks it read. Use **Unread** to filter. Screens refresh every 30 seconds while active and have a manual refresh button.
5. As the owner, open **Reports**. Live opens first and currently has no money or production to report. Choose **Simulation** to reconcile the test ledger. Select 7, 30 or 90 days, or all time.

## Delivery and recovery

- Each eligible business transaction records its audit and outbox events atomically. The single allowlist in `backend/app/services/alerts.py` determines audience, title, category, priority and destination. Other journal events stay outside the inbox and delivery worker.
- The worker resolves the request from the audit record and checks event type, request ID, audience, active identity and configured owner list at delivery. Owner alerts use the first active configured owner ordered by Telegram ID, excluding the customer. This is a single-owner workspace with one owner read state. Both parties must have started the bot privately.
- Private Telegram messages show a simulation label, a fixed title and an authenticated Mini App link. No chat text, names, payment references, proofs, prices, file links or workshop notes are interpolated. The server checks access again on opening the destination.
- Preferences default to enabled. The four categories cover quotes and scope, payments and refunds, production including stock and delivery, and support. A muted send becomes suppressed. Re-enabling does not replay it. Reading an alert and delivery are independent.
- New priority items are selected first. Examples include proof verification, exhausted stock at reservation, production failure, inspection, support replies and pickup. The worker locks one due row with `FOR UPDATE SKIP LOCKED` and bounds the Telegram call to ten seconds. Temporary failures wait 30, 60, 120, 240 and 480 seconds, or Telegram's longer retry interval. Six consecutive failures stop delivery. Telegram forbidden and bad-request errors stop it immediately.
- In **Notifications → Delivery issues**, check the safe error code, attempt count, next retry and trace ID. For an unavailable recipient, check the configured owner identity and active account. For a rejected send, check private bot access and the configured HTTPS origin. After fixing the cause, choose **Review retry** and confirm once. Retry resets the failure budget, retains lifetime attempts and records the owner action. It never replays the business command.
- Telegram delivery is at least once. A crash or timeout after provider acceptance can produce a duplicate alert. The original event stays unique in the inbox. An outage leaves committed business state intact.
- Use the response `X-Correlation-ID` to find the request's audit records. Delivery warnings and failure details use the originating audit correlation. Worker-only events get server-generated identifiers. Delivery history contains results, safe codes and references. Restrict database access because support messages themselves are private.

## Reading a report

The report uses one read-only, repeatable-read snapshot. Each period starts inclusively and ends exclusively at the server timestamp. Days are rolling 24-hour windows. The UI displays local time. Every query selects exactly one mode.

| Measure | Reconciliation |
|---|---|
| Payment attempts | Proof submissions by submission time, including resubmissions |
| Verified credits | Immutable credits by recording time, counted once per obligation |
| Refunds | Processed refunds by processing time, linked to their credit and currency |
| Net receipts | Verified credits less processed refunds within each currency. A refund for an earlier sale can make a period negative |
| Awaiting review now | Current count of obligations under review, independent of the selected period |
| Material usage | Recorded part grams plus waste, including failed jobs, reprints and standalone waste. Excludes reservations and inventory counts |
| Material cost | Job usage cost snapshots, otherwise receipt cost prorated by weight and rounded to three decimal places in MMK |

Amounts are decimal strings. There is no conversion, cross-currency total or profit calculation. Material cost is a separate operating measure. Quoted amounts and unverified transfers contribute no revenue.

## Rollout

Back up the simulation database and stop old writers and the bot. Run `alembic upgrade head` and `alembic check` from `backend` with the reviewed environment. Revision `0013_communications` keeps pending quotation sends. Existing journal-only design scope and proof events stay visible in-app with Telegram delivery suppressed. Deploy the matching API, frontend and existing bot process (`python -m telegram_bot` from the repository root with `backend` on PYTHONPATH, or the Compose bot service). No second queue is required.

Confirm owner readiness and exercise the two workspaces before enabling delivery in a staging chat. Downgrade refuses to discard support, preference, delivery or read history or unsupported owner events. For a populated installation use a reviewed forward fix or a tested backup recovery plan.

See [API contracts](../API_CONTRACTS.md) and [validation evidence](../reports/M13_IMPLEMENTATION_REPORT.md).
