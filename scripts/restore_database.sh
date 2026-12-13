#!/usr/bin/env bash
set -Eeuo pipefail
: "${DATABASE_URL:?DATABASE_URL is required}"
backup="${1:?Usage: restore_database.sh path/to/backup.dump}"
echo "This will restore $backup into the configured database. Type RESTORE to continue:"
read -r confirmation
[[ "$confirmation" == "RESTORE" ]] || { echo "Cancelled"; exit 1; }
sha256sum --check "$backup.sha256"
pg_restore --clean --if-exists --no-owner --no-acl --dbname="$DATABASE_URL" "$backup"
echo "Restore completed. Run backend/manage.py migrate and application smoke tests."
