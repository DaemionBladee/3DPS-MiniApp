# 3DPS Mini App

A Telegram workspace for custom design and 3D printing. Customers submit files and track requests. The owner manages quotes, inventory, scheduling and delivery. The app defaults to Burmese and also supports English.

**Simulation only.** Use a dedicated test bot and synthetic files. Live payments, binding quotes and physical printing are disabled.

## Run on your Linux server

From the project root, choose one launch mode.

| Goal | Command |
| --- | --- |
| Check prerequisites | `./3dps doctor` |
| Set up a private simulation | `./3dps setup` |
| Publish via Tailscale Funnel and configure Telegram | `./3dps funnel` |
| Check services and the current URL | `./3dps status` |
| Stop services and retain storage | `./3dps stop` |

Read the [launcher guide](docs/operations/TERMINAL_SETUP.md) for prerequisites, first launch, access control and backups. New installations start in invitation-only mode. See [public registration](docs/guides/PUBLIC_REGISTRATION.md) before inviting other testers.

**Existing installations** should keep the same project directory, `.local/` and Docker volumes. Back up before replacing files. The [layout upgrade notes](docs/operations/TERMINAL_SETUP.md#updating-the-project-layout) cover ZIP downloads. Older Debian development clusters require a [logical restore](docs/operations/DEV_DATABASE.md) before switching to Alpine.

## Repository layout

| Directory | Responsibility |
| --- | --- |
| [backend/](backend/) | FastAPI, shared business services, Telegram bot, Alembic migrations and Python tests |
| [miniapp/](miniapp/) | React UI, language resources, static assets and browser tests |
| [worker/](worker/) | Isolated model analysis, native slicer build and pinned sources |
| [deploy/](deploy/) | Gateway, PostgreSQL image, Caddy configuration and disposable staging checks |
| [scripts/](scripts/) | Launcher, image checks, development setup and API type generation |
| [docs/](docs/README.md) | Product contracts, operations, workflow guides, design decisions and review history |

The root `compose.yaml` defines the development stack. The launcher uses `compose.console.yaml` with a separate project and private storage. Disposable tests use [deploy/staging/compose.yaml](deploy/staging/compose.yaml).

## Preview the UI

Use the Node version in [miniapp/.node-version](miniapp/.node-version) and npm 11.9 or later in the 11.x series.

```sh
cd miniapp
npm ci
VITE_TELEGRAM_MOCK=true npm run dev
```

Open [Customer studio](http://127.0.0.1:5173/app) or [Owner workshop](http://127.0.0.1:5173/owner). This preview grants no API access. Keep secrets out of `VITE_*` variables. Production builds exclude the mock.

## Development checks

Run from the repository root after installing the frontend dependencies.

```sh
python3 -m unittest discover -s scripts -p test_console.py
npm --prefix miniapp run check
cd miniapp
npx playwright install chromium
npm run test:e2e
```

See [backend development](backend/README.md) for Python checks, disposable databases and OpenAPI generation. Consult the [security and recovery runbook](docs/operations/STAGING_AUDIT.md) and [runtime verification](docs/operations/M14_RUNTIME.md) before staging.
