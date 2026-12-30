#!/bin/bash
# Only the explicit development mode may restart an initialized cluster.
set -euo pipefail
umask 077
refuse() {
    printf '%s\n' 'Refusing unexpected PostgreSQL storage or configuration. See docs/operations/DEV_DATABASE.md.' >&2
    exit 1
}

[[ $EUID == 70 && ${PGDATA:-} == /var/lib/postgresql/data &&
   -x $PGDATA && -w $PGDATA && ! -L $PGDATA ]] || refuse
marker="$PGDATA/.3dps-dev-alpine16"
development=false
if [[ ${1:-} == development && $# == 1 ]]; then
    [[ ${POSTGRES_USER:-} == 3dps && ${POSTGRES_DB:-} == 3dps_development ]] || refuse
    development=true
    set -- postgres
elif [[ ${1:-} != postgres || ${POSTGRES_USER:-} != 3dps_test ||
        ! ${POSTGRES_DB:-} =~ ^3dps_test_[a-z0-9_]+$ ]]; then
    refuse
fi
: "${POSTGRES_PASSWORD:?Missing database password}"
[[ $POSTGRES_PASSWORD != *$'\n'* && $POSTGRES_PASSWORD != *$'\r'* ]] || refuse

# Never start an existing Debian cluster under musl, change its ownership,
# or retry incomplete initialization. Only initdb on an empty directory.
shopt -s dotglob nullglob
entries=("$PGDATA"/*)
if (( ${#entries[@]} )); then
    [[ $development == true && -f $marker && ! -L $marker &&
       $(<"$marker") == 3dps-alpine16-v1 && -f $PGDATA/PG_VERSION &&
       $(<"$PGDATA/PG_VERSION") == 16 ]] || refuse
    unset POSTGRES_PASSWORD
    exec postgres -c 'listen_addresses=*'
fi

# The password never goes in argv. Only local sockets are available during setup.
initdb -D "$PGDATA" -U "$POSTGRES_USER" --encoding=UTF8 --locale=C \
    --auth-host=scram-sha-256 --auth-local=trust --pwfile=<(printf '%s\n' "$POSTGRES_PASSWORD")
unset POSTGRES_PASSWORD
printf '%s\n' 'host all all all scram-sha-256' >> "$PGDATA/pg_hba.conf"
pg_ctl -D "$PGDATA" -o "-c listen_addresses=''" -w start
createdb -U "$POSTGRES_USER" "$POSTGRES_DB"
pg_ctl -D "$PGDATA" -m fast -w stop
if [[ $development == true ]]; then
    printf '%s\n' 3dps-alpine16-v1 > "$marker"
fi
exec "$@" -c 'listen_addresses=*'
