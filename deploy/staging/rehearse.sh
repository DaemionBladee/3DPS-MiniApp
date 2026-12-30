#!/usr/bin/env bash
# Synthetic, loopback-only staging. Never reuse DATABASE_URL, existing volumes or a bot.
set -euo pipefail
umask 077
if [[ $# -gt 1 || ( $# -eq 1 && "$1" != --browser ) ]]; then
  echo "Usage: deploy/staging/rehearse.sh [--browser]" >&2
  exit 2
fi
cd "$(dirname "$0")/../.."
project="audit-$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
export M14_TEST_PASSWORD=ci-disposable-test-only
export M14_TEST_DATABASE=3dps_test_staging
export M14_TEST_PORT=''
compose=(docker compose --env-file /dev/null -p "$project" -f deploy/staging/compose.yaml)
export PYTHONPATH="$PWD/backend:$PWD"
export PATH="$PWD/backend/.venv/bin:$PATH"
command -v gpg >/dev/null
test -x backend/.venv/bin/python
cleanup() {
  "${compose[@]}" down --volumes
}
trap cleanup EXIT
"${compose[@]}" up -d --build --wait --wait-timeout 90
M14_DATABASE_CONTAINER=$("${compose[@]}" ps -q postgres)
endpoint=$("${compose[@]}" port postgres 5432)
[[ "$endpoint" =~ ^127\.0\.0\.1:[0-9]+$ ]]
export M14_DATABASE_CONTAINER
export TEST_DATABASE_URL="postgresql+asyncpg://3dps_test:$M14_TEST_PASSWORD@$endpoint/$M14_TEST_DATABASE"
export DATABASE_URL="$TEST_DATABASE_URL"
(
  cd backend
  python -m alembic upgrade head
  python -m alembic check
  python -m pytest -q -s --tb=short tests/recovery_drill.py tests/test_staging_controls.py tests/test_staging_invariants.py
)
if [[ ${1:-} == --browser ]]; then
  : "${M06_TEST_WORKER_IMAGE:?Supply the immutable ID of a locally built test slicer}"
  [[ "$M06_TEST_WORKER_IMAGE" =~ ^sha256:[0-9a-f]{64}$ ]]
  docker exec "$M14_DATABASE_CONTAINER" createdb -U 3dps_test 3dps_test_browser_staging
  export TEST_BROWSER_DATABASE_URL="${TEST_DATABASE_URL%/*}/3dps_test_browser_staging"
  (cd backend && DATABASE_URL="$TEST_BROWSER_DATABASE_URL" python -m alembic upgrade head)
  (cd miniapp && npm run test:auth-integration)
fi
