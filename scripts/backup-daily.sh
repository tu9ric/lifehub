#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ORBIT_BACKUP_KEY:?Set ORBIT_BACKUP_KEY to the absolute key path}"
.venv/bin/python manage.py backup --key-file "$ORBIT_BACKUP_KEY"
.venv/bin/python manage.py prune
if [[ -n "${ORBIT_RCLONE_REMOTE:-}" ]]; then
    rclone copy backups/ "$ORBIT_RCLONE_REMOTE" --include '*.orbit'
fi
