# Backend

FastAPI and the Telegram bot use one Python 3.12 environment and one Docker image. The HTTP entry point is `app.main:create_app`. The bot runs as `python -m telegram_bot` from this directory. Both use the services in `app/services/`. The trusted task controller runs separately from the API and the [isolated worker](../docs/operations/WORKER_OPERATIONS.md).

## Local checks

Run from the repository root with uv installed.

```sh
cd backend
uv sync --frozen
uv run --frozen ruff check app alembic tests scripts telegram_bot ../worker ../scripts/runtime_root.py
uv run --frozen mypy app scripts telegram_bot ../worker ../scripts/runtime_root.py
uv run --frozen pytest -q tests/test_bot_launch.py tests/test_release_gate.py
```

For database tests use [the disposable PostgreSQL setup](../docs/operations/CODEX_CLOUD_M07.md). Never point tests at a development or customer database. Native sandbox tests require the exact local worker image ID in `M06_TEST_WORKER_IMAGE`. See [staging checks](../docs/operations/STAGING_AUDIT.md) for the full rehearsal.

## Regenerate the API contract

Run from the repository root after changing request or response schemas.

```sh
(cd backend && PYTHONPATH=. uv run --frozen python scripts/export_openapi.py)
npm --prefix scripts/api-types ci
npm --prefix miniapp run generate:api
git diff -- backend/openapi.json miniapp/src/lib/api/schema.d.ts
```

Review both generated files with the API change. The exporter uses synthetic configuration and does not connect to Telegram or a database.
