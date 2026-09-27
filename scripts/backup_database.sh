#!/usr/bin/env bash
set -Eeuo pipefail
: "${DATABASE_URL:?DATABASE_URL is required}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
DJANGO_MANAGE="${DJANGO_MANAGE:-python backend/manage.py}"
mkdir -p "$BACKUP_DIR"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output="$BACKUP_DIR/hga-school-$timestamp.dump"
register_failure() {
  $DJANGO_MANAGE register_backup --status failed --type "${BACKUP_TYPE:-automatic}" --location "$output" --failure-reason "pg_dump or checksum failed" >/dev/null 2>&1 || true
}
trap register_failure ERR
pg_dump --format=custom --no-owner --no-acl "$DATABASE_URL" > "$output"
sha256sum "$output" > "$output.sha256"
chmod 600 "$output" "$output.sha256"
size="$(wc -c < "$output" | tr -d ' ')"
checksum="$(cut -d' ' -f1 "$output.sha256")"
trap - ERR
$DJANGO_MANAGE register_backup --status successful --type "${BACKUP_TYPE:-automatic}" --location "$output" --size "$size" --checksum "$checksum"
echo "Backup successful: $output"
echo "Copy this encrypted-at-rest to off-site object storage according to the retention policy."
