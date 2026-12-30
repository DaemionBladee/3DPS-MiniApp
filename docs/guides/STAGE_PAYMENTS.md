# M09 · Manually verified bank transfers

## Production boundary

See [production and handover](PRODUCTION.md). A paid stage keeps its payment state while work progresses. Once production starts, only a stopped print with an unresolved shortfall can enter the full test refund flow. Requesting a refund blocks further production.

The Mini App simulates one payment method for new orders. The owner administers
the receiving account and checks every transfer. There is no automated payment
verification, payment bot, live bank connection, invoice or provider callback.

**Use fictional details and screenshots only.** No money should change hands.
Telegram requires Stars for sales of digital goods and services inside Telegram.
With Stars disabled, live digital checkout remains unavailable. The MMK design
exercise is a simulation only. Live physical and combined payments also remain
disabled pending the [launch checks](../PAYMENTS_COMPLIANCE.md).

## Read the payment status

The customer order shows **Transfer → Review → Verified**. Sending a screenshot
moves the order to review. Only the owner's decision can record a credit. A
declined screenshot appears under **Previous submission** so the customer can
correct the proof without making another transfer. A hold, cancellation or
refund has its own status and explanation in place of the transfer steps.

The owner can select **Needs review** in **Orders & payments** to show only
orders awaiting a decision. Select it again to clear the filter. Both roles
can filter by status and see the event history under **Order activity**.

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
   Choose **Copy** beside the account number. If clipboard access is blocked,
   press and hold the number to copy it manually.
3. Choose **Upload screenshot** and select a synthetic PNG or JPEG up to 8 MB.
   An enlarged preview opens automatically. Zoom in to check the details,
   then tap **Back to form**. You can replace the image or reopen it with
   **View full size**. The screenshot stays on your device until you choose
   **Send for review**. The app prepares a smaller image locally. The server
   accepts a static image up to four megapixels, 8,000 pixels per side and
   512 KiB. A bounded subprocess removes metadata and returns a JPEG for
   private storage.
4. The order shows **Under review**. Reopen **Payment screenshot** from your
   order at any time, including after confirmation. Only you and the owner
   can view this image. If you replace it, the preview shows the newest submission.
   Check back using **Refresh order**.
   If declined, review the reason and submit a corrected screenshot while
   checkout is open. An expired order requires a new request.

## Review the transfer

1. As owner, open **Orders** and select an order under review. Open **Payment
   screenshot** from the order or inside **Verify transfer**. Use **Zoom in**
   to read details. Closing the viewer preserves your entries. Confirmation
   stays disabled until the screenshot loads. If loading fails, use **Retry
   preview**. If the order changed, close the form and refresh the order.
2. In **Verify transfer**, compare the receiving bank, account number and
   expected amount with the simulated bank statement. Enter the settled MMK
   amount from the statement, the unique bank reference and
   internal verification note. **Confirm payment** records a single immutable
   credit. Matching a screenshot alone is insufficient. References ignore
   spaces, case and hyphens. Repeated screenshots and credits are blocked.
3. Use **Reject screenshot** to request corrected proof or **Place on hold**
   to pause work. The customer sees rejection, hold, cancellation and refund
   request reasons. Internal verification notes and settlement IDs stay private.

## Printing prerequisites

Before estimating, configure a printing policy, run authoritative slicing and
set up a compatible virtual shift in [Print schedule](SCHEDULING.md). Receive
matching filament in [Stock](INVENTORY.md). Checkout reserves both resources.
A provisional reservation ends at the earliest of 15 minutes, estimate expiry or checkout
deadline. If it lapses before submission, reserve again. If a transfer settles
after the reservation lapses, the credit is retained on hold. **Recheck &
release** revalidates resources without requesting another payment. Design has
no stock or printer requirement.

## Decisions and recovery

| State | Permitted next steps |
| --- | --- |
| Awaiting payment | Customer opens eligible checkout and uploads proof. Owner can pause or cancel. |
| Under review | Owner checks a transfer, rejects the screenshot or pauses review. |
| Confirmed | Design proof work can begin. A print order has firm stock and simulated capacity. The owner must review and approve the schedule separately. No printer starts. |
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
| GET `/orders/{rid}/receipt` | Customer preview of the current screenshot for their own order |
| GET `/owner/orders/{rid}/receipt` | Owner preview and download of the current screenshot |

Both endpoints return private JPEGs with `Cache-Control: no-store`. The Mini App
sends the current order `?version=` on each request. A version mismatch returns
HTTP 409 so the user can refresh before reviewing a replacement.

Back up retained data before applying `alembic upgrade head` and `alembic check`.
Revision `0009_manual_transfers` adds immutable account revisions and per-order
account links. Historical XTR orders are read-only. No previous price or credit
is converted. Publish a new MMK design policy and issue fresh quotations for
new requests. Existing prototype design markers grant no authority.
