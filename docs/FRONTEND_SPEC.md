# React + TypeScript Telegram Mini App — frontend specification

## M13 notifications, support and reporting

The bell opens the current role's notifications with All, Unread and Settings. Owners also get Delivery issues with confirmation before requeue. The routes `/app/support/:requestId?` and `/owner/support/:requestId?` open a queue or an authorized request conversation. Order and quotation links preserve context. Only the owner workspace exposes `/owner/reports`. Reports separate modes and currencies, show the date range and label waste as part of consumption. See [workflow and examples](guides/COMMUNICATIONS.md).

## Mini App language and navigation

Burmese is the default. Choose **မြန်မာ** or **English** in the header on the sign-in screen or in either workspace. Switching changes labels in place without submitting forms, changing the service or clearing draft text. The only preference stored by the UI is `3dps.language` (`my` or `en`) on this origin in this WebView. If storage is blocked, the selection lasts until reload.

Use `useCopy()` with the English UI label and add its Burmese translation to `miniapp/src/i18n/my.ts`. Keep option values, request bodies, IDs, customer notes, filenames, bank details and merchant-entered content unchanged. Unknown server labels fall back to the original text. The selector applies to the Mini App, not messages sent by the Telegram bot.

The print and design forms show the path from a private draft to review. The first screen creates a draft only. Open **How it works** for expandable guidance and the connection check in either workspace. Signed-in users can also open support there.

For browser coverage run `npm run test:e2e` from `miniapp`. Before live use, verify terms with a Burmese-speaking print operator, test Burmese and English keyboard entry in Telegram on iOS and Android, and confirm that changing language leaves an in-progress order unchanged.

## Workspace design

The Studio theme uses the light and dark palettes in `miniapp/src/tokens.css`. Use the locally bundled Hedvig Letters Serif for English display headings, Geist for interface text and Noto Sans Myanmar for Burmese at its natural spacing. Reserve the dotted paper and print guides for the artwork. Separate list rows with fine rules and use orange for primary actions and the active tab indicator. Give actions a minimum 44 px tap target and preserve keyboard focus indicators.

The customer banner shows the original print samples and headline. It sits above a single service list on phones and alongside that list on wide screens. Each row links directly to its form. On phones the workshop places any low-stock alert above the operations list. On wide screens the alert stays under the workshop artwork, with operations in a second column.

Keep environment status out of navigation, headings, forms, dialogs and guides in both languages. Keep operational states, test offer terms, payment safety instructions and virtual printer confirmations visible. Reports distinguish actual figures from test data without changing the underlying mode filter.

Check both languages on the 320 × 568 and 390 × 844 layouts, including populated results, tap targets and access to the last row. Let forms and enlarged content scroll inside the pane.

## Current studio navigation

The bot opens one Mini App. After sign-in, the server's verified role selects
one set of routes and navigation. Owners land at `/owner` and customers at
`/app`. Links to the other workspace return the user to their own home without
mounting the requested page. Neither workspace offers a role switcher or sign-out button. To change accounts,
switch in Telegram and reopen the Mini App. The server verifies the new launch
and the app clears cached private data when it rechecks the session.

- At `/app`, tap **3D printing**, **Custom design** or **Design and Print** to open the form directly. Printing starts at `/app/requests/new`. Design starts at `/app/requests/design`, with `?service=combined` preselecting design and print. Customers can still change the service before saving.
- **My projects** opens a separate tab at `/app#projects`. Choose Project drafts or Your design projects to retrieve that list in a sheet. Expand **Quick draft** for a short note, or use **Edit notes** on a saved draft. Cancellation requires a separate action and a reason.
- **Production & delivery** opens `/owner/work` and `/owner/work/:orderId`. Customers see [progress, pickup or shipping instructions and authorized files](guides/PRODUCTION.md) in their own order details.
- **Print schedule** opens the owner queue at `/owner/production`. Use `?view=calendar` for reserved time, `/owner/printers` for shifts and `/owner/jobs/:orderId` for review and history. Customers see only their own scheduling progress and planned time in Orders. See [scheduling](guides/SCHEDULING.md).
- At `/owner`, **Queues** opens a separate tab at `/owner#projects` with individual sheets for submitted prints, design reviews, processing, customer drafts and simulation pricing. **How it works** gives role-specific guidance. Future operational modules stay off the dashboard until available.
- **Stock** opens [owner inventory](guides/INVENTORY.md) with low-stock filters, reviewed receipts, counts, reservations and usage. The customer shell has no inventory route.
- **Orders** opens the [stage workflow](guides/STAGE_PAYMENTS.md) at `/app/orders` or `/owner/orders`. Each detail page links back to its exact quotation. Only customers initiate checkout. Only owners verify or refund.
- The header moves navigation to a bottom bar on narrow screens. Each primary tab starts at the top of its own view. Quotes, Orders and Stock request smaller pages on short screens and keep Previous and Next beside the results. In the mobile layout (up to 880 CSS pixels), quote statuses and counts scroll horizontally. Telegram Desktop, macOS and Web retain the previous styles even in narrow windows. On short screens the same choices appear in a native dropdown. Both controls retain the selected status when the viewport changes. Long forms, records and oversized content can still scroll within the available space. Closing a project sheet preserves unsaved input in memory while the dashboard is mounted. Printing and design forms keep save status and the next action above it. Design review links jump to scope, proofs and the linked print stage when applicable.
- Telegram on Android and iOS (up to 880 CSS pixels) uses bottom sheets for service and print choices. Telegram Back closes the sheet first, then steps back through the form when saved. The action bar sits above navigation and the keyboard can hide navigation while typing. Reduced motion disables transitions and selection haptics. Verify keyboard clearance and haptics on real devices before release.
- In development preview, the service links and first-step forms are available without a session. Saving, private data and owner tools require authentication. The production browser gate still requires Telegram or a verified session.
- Studio artwork, Hedvig Letters Serif, Geist, Manrope and Noto Sans Myanmar are served locally from `miniapp/public/studio` with font licenses.

## Implemented M05 design workflow

Customer `/app/requests/design` creates a design-only or combined draft;
`/app/design-projects/:id` autosaves briefs, uploads private references and submits
without print items. Scope agreement and proof reviews name exact versions.
Owner `/owner/designs/:id` proposes scope, verifies the simulation payment,
publishes immutable previews and converts an approved manufacturing version once.
The derived draft reuses M04 specs/submission, with source downloads denied and
independent progress. Proof viewer renders only authenticated images or escaped
plain text. No localStorage data, digital release or live action is introduced.
See [DESIGN_INTAKE.md](guides/DESIGN_INTAKE.md).


## Implemented M04 printing workflow

`/app/requests/new` creates a private printing draft; `/app/requests/:requestId`
resumes its Models, Specifications, Fulfillment and Review steps. Per-item settings
and preferences autosave through versioned backend APIs. Uploads report actual
transfer progress, structural-validation errors and retry/cancel controls. A
reload retrieves committed drafts from PostgreSQL; file bytes and draft data are
never written to localStorage. Interrupted in-memory transfers require reselection.
`/owner/requests/:requestId` is read-only inspection with private downloads and
pending-analysis status. Owner authorization is enforced by FastAPI. Development
catalog choices are visibly labeled; no pricing/checkout actions exist. See
[PRINTING_INTAKE.md](guides/PRINTING_INTAKE.md) for test/run instructions.

## Structure
One React SPA, two workspaces (`customer`, `owner`). Do not implement an operator role or separate operator dashboard for MVP. Owner handles production and admin functions. Use route guards for navigation, but authorize every API call on FastAPI.

Tech: React, TypeScript strict, Vite, Tailwind CSS, accessible components (shadcn/ui optional), React Router, TanStack Query, React Hook Form + Zod for complex forms, OpenAPI-generated TypeScript types, Telegram Mini Apps SDK. Optional Three.js viewer after core order processing works; never block ordering because browser cannot display a model.

## Routes
### Customer
| Path | Screen |
|---|---|
| `/app` | Home and current order summary |
| `/app/requests/new` | Start a printing draft |
| `/app/requests/print` | Alternate entry to the same printing draft form |
| `/app/requests/design` | Start a design or combined design and printing draft |
| `/app/requests/:id` | Draft/resume, request status and analysis |
| `/app/quotations` | My quotations |
| `/app/quotations/:id` | Quote details, expiry, accept/change/decline |
| `/app/orders` | My orders |
| `/app/orders/:id` | Stage-specific status and timeline; never show print queue for design-stage order |
| `/app/design-projects/:id` | Design proof approval, scope, revisions and authorized digital deliverables |
| `/app/orders/:id/payment` | Stage-specific permitted checkout or simulated payment; never MMK bank-transfer checkout for digital-only in-Telegram services |
| `/app/profile` | Profile / contact / address |
| `/app/support` | Support thread |

### Owner
| Path | Screen |
|---|---|
| `/owner` | Queue summary: reviews, payments, assignments, failures, low stock |
| `/owner/reviews` and `/:id` | Special order review, clarification, revise, reject |
| `/owner/quotations` | Auto/manual quotation history and pricing details |
| `/owner/orders` and `/:id` | Orders and snapshots |
| `/owner/payments` and `/:id` | Verify payment evidence against actual funds |
| `/owner/designs` and `/:id` | Design briefs/versions/customer approvals/digital delivery |
| `/owner/production` | Work queue and owner-as-operator controls |
| `/owner/jobs/:id` | Job details, start/pause/complete, failures, QC |
| `/owner/printers` | Virtual profiles / future physical assets |
| `/owner/inventory` | Materials, spools, reservations and movements |
| `/owner/reports` | Summary and material-cost metrics |
| `/owner/settings` | Pricing policy and owner-only feature gate state |

## UX
- Use Telegram theme variables, light/dark modes, safe-area insets, resize handling and native back navigation where available.
- Mobile-first cards and sticky primary actions; tablet/desktop responsive tables and sidebars.
- State-specific handling: loading, empty, permission denied, offline/retry, expired session, invalid/stale quote, failed upload and manual-review messages.
- Use inline validation and concise labels; customers can choose `Not sure` for technical settings, triggering owner review.
- Multi-file upload progress, cancel/retry, private thumbnail/preview if safe. Confirm inferred model units/dimensions before quoting.
- Persist order drafts in PostgreSQL using debounced API saves; do not persist customer models or auth data in localStorage.
- Do not present fabricated progress %. Real status milestones can be shown even when printer has no telemetry.
- Explicitly label `test_estimate`, `simulation_offer`, and `binding_offer` differently. Simulated offers can be accepted only into mock orders for testing; never show a real pay button for them. Owner manual quote screens must also respect backend `BINDING_QUOTES_ENABLED` (not just `AUTO_QUOTE_ENABLED`). Separate payment instructions for physical vs digital categories and currency; owner-approved payment policy controls available options. For **printing-stage checkout**, display the server-returned hold/availability state, block payment if reservation is missing/expired, and explain any post-payment owner hold/refund. **Do not show printer/inventory prerequisites for design-only payment.** Backend enforces all gates. Show explicit `on_hold`/refund states and the real capacity-hold expiry separately from owner-approved printer assignment. Design quote and delivery screens must work with **zero print items**.

## Shared components and feature ownership

- [App.tsx](../miniapp/src/app/App.tsx) defines the customer and owner routes. [AppShell](../miniapp/src/components/layout/AppShell.tsx) keeps navigation available while the current screen loads.
- [NewRequest](../miniapp/src/features/requests/NewRequest.tsx) creates printing, design and combined drafts. Retries reuse the original key and payload. Switching between printing and design starts a fresh form.
- After creation, [printing](../miniapp/src/features/printing/) and [design](../miniapp/src/features/design/) own their editors, autosave queues and tests. Save only valid changes and pause autosave during recovery.
- Keep shared controls in [components/ui](../miniapp/src/components/ui/) and both languages in [i18n](../miniapp/src/i18n/). Keep workflow-specific controls and tests with their [features](../miniapp/src/features/).
- Use React state for local edits and TanStack Query for server data. Generate types from FastAPI OpenAPI. Use the [API client](../miniapp/src/lib/api/client.ts) for credentials and error handling.

## Telegram-specific integration
- Bot menu button and Main Mini App open the same HTTPS app. Owner notifications link to review/payment/job paths through appropriate Telegram launch URL. Treat route IDs as untrusted navigation hints.
- Obtain raw `initData` from SDK and send to backend auth endpoint; never use `initDataUnsafe` for authorization.
- Production should not ship browser mock auth. Local component/E2E testing can use an explicit dev-only mock adapter on a local-only backend. Codex Cloud may run mock browser tests, but real Telegram phone integration must be recorded as pending unless actually demonstrated.
- Normal browser must show helpful "Open in Telegram" guidance unless development mock mode is deliberately enabled.
- Show a local bilingual loading screen while the Telegram SDK loads. After ten seconds, offer a reload and continue listening for a late load. Wait for the SDK before checking a session.
- After a successful Telegram login, verify the HttpOnly cookie with a launch-bound `/auth/me` read before showing the workspace. Retry that read once after 500 ms only for `401 authentication_required`. Never repeat the login proof to recover a missing cookie.
- Test with actual Telegram Android, iOS and Desktop, especially cookie persistence, keyboard behavior, safe areas and file uploads.

## F01 acceptance
- Build renders two responsive workspaces, selected by mock test context only.
- CI: TypeScript, ESLint, Vitest/RTL, Vite build pass.
- No real business actions, no production auth bypass, no physical printer remote controls.

## F02 acceptance
- Telegram signed raw initialization data verified in FastAPI; server session created and revoked; current user loaded; owner API rejects customer.
- Deep links resolve to authorized pages; no secrets in frontend bundles.

## Implemented M06 interfaces

Submitted printing details display waiting, processing, completed, clarification,
manual review or failure from real authenticated APIs. Current results show
calculated/customer-confirmed dimensions, volume/topology, virtual profile/version,
per-model grams/duration, quantity and warnings, always labeled
“Test estimate only. Final pricing may change.” Owner processing queue and bounded
retry review use the existing API client, sessions and generated TypeScript types.
No quote acceptance, checkout, payment, G-code or printer control is exposed.

## M07 implementation boundary

Implemented M07 detail panels show backend-calculated test estimates, independent MMK/XTR stages, review/missing-input states and Owner-only cost/provenance details. The Owner dashboard has explicit versioned simulation configuration. React does not compute authoritative prices or persist sensitive pricing data in localStorage.

## M08 · Quotation workspaces

The Quotes tab opens `/owner/quotations` or `/app/quotations` under the authenticated route tree. The request UUID opens a review. Only the owner receives draft and cost information. Customer confirmations show the simulation amount and exact version. See the [M08 implementation contract](guides/QUOTATIONS.md).
