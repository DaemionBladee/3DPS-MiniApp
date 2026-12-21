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
    docker image save --output "$directory/candidate.tar" "$image"
    echo "Checking $image"
    docker run --rm --cap-drop=ALL --security-opt=no-new-privileges \
        --mount "type=bind,src=$directory/candidate.tar,dst=/candidate.tar,readonly" \
        "$scanner" image --input /candidate.tar --no-progress --scanners vuln \
        --severity HIGH,CRITICAL --exit-code 1 || status=1
    rm -f "$directory/candidate.tar"
done
exit "$status"
