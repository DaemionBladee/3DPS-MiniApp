#!/bin/sh
# Scan the local release candidates offline from the Docker socket. Scanner
# receives read-only image tarballs and fetches its own advisory database.
set -eu
scanner=aquasec/trivy@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
directory=$(mktemp -d)
trap 'rm -rf "$directory"' EXIT
status=0
[ "$#" -ge 2 ] || { echo "Usage: $0 API_IMAGE WORKER_IMAGE [DB_IMAGE]" >&2; exit 2; }
for image in "$@"; do
    if ! docker image save --output "$directory/candidate.tar" "$image"; then
        status=1
        continue
    fi
    # The private mktemp directory remains 0700. The capability-free scanner
    # receives only this read-only file, which Docker saves with mode 0600.
    chmod 0444 "$directory/candidate.tar"
    echo "Checking $image"
    docker run --rm --cap-drop=ALL --security-opt=no-new-privileges \
        --mount "type=bind,src=$directory/candidate.tar,dst=/candidate.tar,readonly" \
        "$scanner" image --input /candidate.tar --no-progress --scanners vuln \
        --format json > "$directory/report.json" || { status=1; continue; }
    python3 - "$directory/report.json" <<'PYTHON' || status=1
import collections, json, sys
with open(sys.argv[1]) as report:
    results = json.load(report)["Results"]
findings = [item for result in results for item in result.get("Vulnerabilities", [])]
print(collections.Counter(item["Severity"] for item in findings))
for item in findings:
    print(item["VulnerabilityID"], item["PkgName"], item["InstalledVersion"],
          item["Severity"], item.get("FixedVersion", "no listed fix"), item.get("VendorSeverity", {}))
sys.exit(any(item["Severity"] in {"HIGH", "CRITICAL"} for item in findings))
PYTHON
    rm -f "$directory/candidate.tar"
done
exit "$status"
