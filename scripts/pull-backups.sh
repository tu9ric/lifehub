#!/usr/bin/env bash
set -euo pipefail
: "${ORBIT_SSH_SOURCE:?Example: orbit@example.com:/srv/orbit/backups/}"
: "${ORBIT_LOCAL_BACKUPS:=$HOME/Documents/orbit-backups}"
mkdir -p "$ORBIT_LOCAL_BACKUPS"
rsync -av --ignore-existing --include='*.orbit' --exclude='*' "$ORBIT_SSH_SOURCE" "$ORBIT_LOCAL_BACKUPS/"
