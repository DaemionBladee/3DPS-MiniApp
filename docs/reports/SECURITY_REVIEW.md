# 3DPS Mini App security review

This review covers the simulation workspace through M13. It focuses on HTTP commands, private uploads, payment evidence and browser output. All findings below have code changes and regression coverage. Severity describes the exposure before the changes.

See the [API review](M14_API_REVIEW.md) and [headless worker audit](M14_HEADLESS.md) for the separate test runs. Staging remains on hold pending verification of the combined build.

## Findings

| Priority | Finding | Change |
|---|---|---|
| High | The JSON body limit depended on a list of route prefixes. Support, notifications and quotation commands could reach the framework's body parser without that limit, including before route authentication. | [Command middleware](../../backend/app/main.py) counts incoming bytes by default. Only the two streaming upload routes bypass JSON buffering. Checkout retains a separate receipt allowance. |
| Medium | Duplicate fields and nonstandard numbers could be interpreted differently by clients and the API. Some required descriptions accepted padding, and directional control characters could disguise text. | [Input validation](../../backend/app/core/inputs.py) rejects ambiguous JSON and unsafe text before schema validation. The API also checks repeated parameters and command headers, signed Telegram names and trimmed description lengths. |
| Medium | A small 3MF assembly could cause repeated traversal of shared subtrees. Counting unique references also lost the number of copies. | [Structural validation](../../backend/app/intake/validation.py) caches depth and instance counts, rejects ambiguous archive names and limits expanded mesh instances across the build. |
| Medium | Receipt decoding ran in the API process. A decoder failure or excessive resource use could affect unrelated requests. | [Receipt processing](../../backend/app/intake/receipt.py) limits CPU, memory, time, input and output. The API stores a freshly encoded JPEG containing only the image pixels. |
| Medium | The browser accepted arbitrary successful response types for private file blobs and used suggested filenames without a local check. | [API client](../../miniapp/src/lib/api/client.ts) checks exact media types, filenames and path syntax. [Upload handling](../../backend/app/services/uploads.py) rejects ambiguous names before reserving storage. |

## Output encoding and browser controls

React already rendered user text through escaped text nodes. The review found no direct HTML insertion in these views. The tests verify that markup remains literal and international filenames are encoded exactly once in attachment headers. JSON retains the original characters so React can display them correctly.

[Communication links](../../miniapp/src/features/communications/desk.ts) are restricted to known routes for the current role. The production [content security policy](../../miniapp/vite.config.ts) blocks inline scripts and permits the required Telegram SDK. API responses restrict framing, sniffing and cross-origin resource use. These controls supplement server authorization.

## Dependencies and verification

The Mini App lint dependencies pulled vulnerable versions of `cross-spawn` and `minimatch`. Updating ESLint and typescript-eslint resolved them to 7.1.2 and 11.0.19 respectively. Both npm projects reported zero known vulnerabilities after the update. The OSV endpoint was unavailable, so pip-audit checked the locked Python packages against PyPI and reported no known vulnerabilities.

The focused checks cover [HTTP boundaries](../../backend/tests/test_input_security.py), [3MF validation](../../backend/tests/test_model_validation.py), [receipt processing](../../backend/tests/test_receipt_security.py), [client transport](../../miniapp/src/lib/api/client.test.ts), [support rendering](../../miniapp/src/features/communications/Communications.test.tsx) and [Chromium script policy](../../miniapp/e2e/foundation.spec.ts).

### Local test results

These runs overlap. The full backend and first HTTPS runs started before the final receipt and parser changes. Focused reruns checked the updated code.

| Check | Result |
|---|---|
| Full backend suite with disposable PostgreSQL and the existing Docker slicer | 579 passed. The owner retry test returned two HTTP 409 responses instead of 200. It passed separately with both worker images. The exact cause remains unconfirmed. |
| Focused backend checks after the final changes | 146 passed, including private receipt handling, text validation and 3MF parsing |
| Updated worker | 3 passed, covering owner retry, 3MF processing and archive rejection. The test image used the existing local slicer with the updated structural validator. |
| Ruff, mypy, Alembic metadata and OpenAPI comparison | Passed |
| Mini App checks | 178 tests passed along with formatting, lint, type checks, production build and mock exclusion |
| Chromium | 12 Playwright tests passed, including script policy enforcement |
| HTTPS simulation | 28 workflows passed with the existing worker. A follow-up run without the worker passed 22 workflows with the new receipt decoder. |

## Release considerations

- Rebuild the API and worker from the reviewed sources. Use the new immutable worker image identity when registering simulation profiles. These changes add no database migration.
- The receipt and intake subprocesses share host filesystem and network namespaces. Verify isolation and resource limits on the target host before public intake.
- Confirm the CSP and Telegram launch flow on physical clients, and configure framing and traffic limits at the HTTPS gateway. The browser tests used synthetic Telegram launches.
- The review does not certify the deployment, operating system packages or native slicer. Live quotations, payments and printer control remain gated.
