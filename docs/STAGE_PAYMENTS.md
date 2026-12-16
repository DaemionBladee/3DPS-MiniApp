# M09 · Manually verified bank transfers

The Mini App simulates one payment method for new orders. The owner administers
the receiving account and checks every transfer. There is no automated payment
verification, payment bot, live bank connection, invoice or provider callback.

**Use fictional details and screenshots only.** No money should change hands.
Telegram requires Stars for sales of digital goods and services inside Telegram.
With Stars disabled, live digital checkout remains unavailable. The MMK design
exercise is a simulation only. Live physical and combined payments also remain
disabled pending the [launch checks](PAYMENTS_COMPLIANCE.md).

## Set up the receiving account

1. Sign in as the owner. Open **Orders → Bank details**.
2. Enter a test bank name, account holder and a 6–34 digit account number.
   Leading zeroes are preserved. Select **Save bank details**.
3. New checkouts use the saved account. An existing checkout keeps the account
   originally displayed, even if the owner edits the settings. Without an
   account the customer sees a setup message and cannot submit a transfer.

## Submit a screenshot

1. As a customer, accept the [quotation](QUOTATIONS.md) and open **View order**
   or find the order in **Orders**. The design and printing stages have separate
   MMK totals, obligations and approvals.
2. For design, choose **View bank details**. For printing, choose **Reserve
   stock & capacity**. Check the exact amount, bank, account holder and number.
   The copy button copies the account number as displayed.
3. Choose **Upload screenshot** and select a synthetic PNG or JPEG up to 8 MB.
   Check the preview, then choose **Send for review**. The app prepares a
   smaller image locally. The server validates a static image of at most four
   megapixels and 512 KiB and stores a sanitized JPEG privately.
4. The order shows **Under review**. No credit or work authorization exists
   until the owner verifies the transfer. Check back using **Refresh order**.
   If declined, review the reason and submit a corrected screenshot while
   checkout is open. An expired order requires a new request.

## Review the transfer

1. As owner, open **Orders** and select an order under review. View the
   screenshot in **Verify transfer** or download it for inspection.
2. Compare it against the simulated bank statement. Check the destination and
   exact amount. Enter the settled MMK amount, unique bank reference and
   internal verification note. **Confirm payment** records a single immutable
   credit. Matching a screenshot alone is insufficient. References ignore
   spaces, case and hyphens. Repeated screenshots and credits are blocked.
3. Use **Reject screenshot** to request corrected proof or **Place on hold**
   to pause work. The customer sees rejection, hold, cancellation and refund
   request reasons. Internal verification notes and settlement IDs stay private.

## Printing prerequisites

Before estimating, configure a printing policy, run authoritative slicing and
publish a stock and capacity fixture in the owner's simulation pricing workspace.
A new fixture invalidates outstanding estimates. A provisional reservation ends
at the earliest of 15 minutes, fixture expiry, estimate expiry or checkout
deadline. If it lapses before submission, reserve again. If a transfer settles
after the reservation lapses, the credit is retained on hold. **Recheck &
release** revalidates resources without requesting another payment. Design has
no stock or printer requirement.

## Decisions and recovery

| State | Permitted next steps |
| --- | --- |
| Awaiting payment | Customer opens eligible checkout and uploads proof. Owner can pause or cancel. |
| Under review | Owner checks a transfer, rejects the screenshot or pauses review. |
| Confirmed | Design proof work can begin. A print order has mock resources reserved. No printer starts. |
| On hold | Resume the previous review or recheck a paid stage. Only unpaid orders can be cancelled. |
| Refund pending | Work is blocked. Mock resources are released. Owner records a separate refund transaction. |
| Refunded or cancelled | Terminal. Original screenshots, credits, refunds and audit events remain. |

## API and integrity

All paths are under `/api/v1`. Writes require a verified session, same-origin
evidence, CSRF protection, an idempotency key and the displayed version.
Retry an unchanged request with its original key after losing a response.

| Endpoint | Purpose |
| --- | --- |
| GET and POST `/owner/payment-account` | Owner reads or replaces the versioned receiving account |
| GET `/orders`, `/owner/orders` | Role-specific paginated queues |
| GET `/orders/{rid}`, `/owner/orders/{rid}` | Stage, quotation, actions, bank details when applicable and recent history |
| POST `/orders/{rid}/checkout` | Customer checkout and mandatory screenshot submission. The create action is limited to still-valid legacy MMK acceptances. |
| POST `/owner/orders/{rid}/verification` | Owner verification, rejection, hold, resume, cancellation or refund |
| GET `/owner/orders/{rid}/receipt` | Owner-only download of the current screenshot |

Back up retained data before applying `alembic upgrade head` and `alembic check`.
Revision `0009_manual_transfers` adds immutable account revisions and per-order
account links. Historical XTR orders are read-only. No previous price or credit
is converted. Publish a new MMK design policy and issue fresh quotations for
new requests. Existing prototype design markers grant no authority.
