#!/usr/bin/env bash
# Exercise both boot paths without exposing a port or attaching a host database.
set -euo pipefail
docker run --rm -i --network none --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /var/lib/postgresql/data:uid=70,gid=70,mode=0700,size=256m \
    --tmpfs /run/postgresql:uid=70,gid=70,mode=0700,size=8m \
    -e POSTGRES_USER=3dps -e POSTGRES_DB=3dps_development \
    -e POSTGRES_PASSWORD=disposable-smoke-only \
    --entrypoint /bin/bash "${1:?Supply the built PostgreSQL image ID}" -seu <<'CHECK'
set -o pipefail
export PGUSER=$POSTGRES_USER PGDATABASE=$POSTGRES_DB PGHOST=127.0.0.1 PGPASSWORD=$POSTGRES_PASSWORD
boot() {
    # Bootstrap uses the private socket. Only probe TCP once the server takes over.
    PGHOST=/run/postgresql /bin/bash /usr/local/bin/postgres-init.sh development &
    pid=$!
    deadline=$((SECONDS + 30))
    until pg_isready -q; do
        kill -0 "$pid"
        (( SECONDS < deadline )) || exit 1
    done
}
stop_db() {
    kill -TERM "$pid"
    wait "$pid"
}
boot
if PGPASSWORD=wrong psql -Xw -c 'SELECT 1'; then exit 1; fi
psql -Xw -v ON_ERROR_STOP=1 -c "CREATE TABLE preservation (value text); INSERT INTO preservation VALUES ('café');"
pg_dump -Fc > /run/postgresql/fixture.dump
stop_db
boot
[[ $(psql -XwAtc 'TABLE preservation') == café ]]
createdb restored
pg_restore --single-transaction --exit-on-error --no-owner --no-privileges -d restored /run/postgresql/fixture.dump
[[ $(psql -XwAt -d restored -c 'TABLE preservation') == café ]]
stop_db
# Simulate an unrecognized existing cluster in this disposable tmpfs.
printf '%s\n' foreign > "$PGDATA/.3dps-dev-alpine16"
if /bin/bash /usr/local/bin/postgres-init.sh development; then exit 1; fi
[[ $(<"$PGDATA/.3dps-dev-alpine16") == foreign && $(<"$PGDATA/PG_VERSION") == 16 ]]
echo 'Development restart, restore, authentication and storage guard passed.'
CHECK
