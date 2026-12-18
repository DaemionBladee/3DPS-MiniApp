#!/usr/bin/env bash
# Blocking preflight for three locally built images. Run on the intended worker host.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/backend:$PWD"
export PATH="$PWD/backend/.venv/bin:$PATH"
: "${M06_TEST_WORKER_IMAGE:?Set the immutable worker image ID}"
: "${M14_API_IMAGE:?Set the immutable API image ID}"
: "${M14_DB_IMAGE:?Set the immutable staging DB image ID}"
if [[ -n "${M14_SYNTHETIC_FIXTURES:-}" ]]; then
  echo "BLOCKED: unset M14_SYNTHETIC_FIXTURES before release checks." >&2
  exit 1
fi
command -v trivy >/dev/null
for image in "$M14_API_IMAGE" "$M14_DB_IMAGE" "$M06_TEST_WORKER_IMAGE"; do
  [[ "$image" =~ ^sha256:[a-f0-9]{64}$ ]] && [[ "$(docker image inspect --format '{{.Id}}' "$image")" == "$image" ]] || exit 2
done
# Block scanner failures, critical image findings and high worker findings.
status=0
trivy fs --scanners vuln --include-dev-deps --severity HIGH,CRITICAL --exit-code 1 \
    --skip-dirs .venv --skip-dirs node_modules --skip-dirs .local --skip-dirs .git \
    --db-repository ghcr.io/aquasecurity/trivy-db:2 . || status=1
for image in "$M14_API_IMAGE" "$M14_DB_IMAGE" "$M06_TEST_WORKER_IMAGE"; do
  echo "Checking $image"
  severity=CRITICAL
  if [[ "$image" == "$M06_TEST_WORKER_IMAGE" ]]; then severity=HIGH,CRITICAL; fi
  trivy image --image-src docker --scanners vuln --severity "$severity" --exit-code 1 \
      --db-repository ghcr.io/aquasecurity/trivy-db:2 "$image" || status=1
done
python backend/scripts/check_worker_limits.py "$M06_TEST_WORKER_IMAGE" || status=1
exit "$status"
