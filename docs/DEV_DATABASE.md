# Development PostgreSQL 16

**Before upgrading an existing installation**, keep the old Debian cluster and its private uploads together. The development service now uses Alpine, UID 70 and UTF-8 with the C locale. Its startup script refuses an unrecognized nonempty directory. Never change ownership, add a marker manually, delete a volume or use `down -v` to bypass this check.

For a fresh installation, configure the usual development environment and run `docker compose up --build -d --wait db`. Use a long random URL-safe password. Changing the environment variable after initialization does not rotate the stored password.

## Move an existing single-owner development database

1. Using the **previous Compose file** and existing project name, stop the API, bot and any other writers. Record the original volume name, image digest and database version. Keep the original database running only for the backup. Take a matching protected snapshot of the private upload store. Check for other databases, roles, grants, extensions and locale dependencies. The example covers only the default single-owner application database. Preserve additional objects separately and verify extension availability before proceeding.
2. In a private directory outside the repository, capture a logical backup from the original server. Set `BACKUP_DIR` to that directory. Protect the dump as private data and encrypt it for retention. Proceed only if all commands succeed.

```bash
set -eu
umask 077
backup=$(mktemp "${BACKUP_DIR:?}/3dps.XXXXXXXX")
docker compose exec -T db pg_dump -U 3dps -d 3dps_development -Fc --no-owner --no-privileges > "$backup"
docker compose exec -T db pg_restore --list < "$backup" > "$backup.toc"
docker compose stop db
```

3. With the new code, save this override as `compose.alpine.yaml` outside the repository. Choose a previously unused volume name. Keep the project name unchanged to retain the private upload volume.

```yaml
volumes:
  development_db:
    name: 3dps-development_alpine16
```

4. Restore into the **new** empty database while writers remain stopped. Run these commands from the repository in the same shell with the development environment loaded.

```bash
development_compose() {
    docker compose -f compose.yaml -f "$BACKUP_DIR/compose.alpine.yaml" "$@"
}
development_compose up --build -d --wait db
development_compose exec -T db pg_restore -U 3dps -d 3dps_development \
    --single-transaction --exit-on-error --no-owner --no-privileges < "$backup"
```

5. Compare schema revisions, row counts, sequences, Unicode ordering, unique indexes and file references with the original. Verify application reads and restart the new database to check persistence before allowing writes. Keep using the same override for every Compose command. Retain the old volume and protected backups.

For rollback before writes resume, stop the new services and start the original image with the original Compose file and original volume. If writes have resumed, reconcile new database records and uploads before reverting.
