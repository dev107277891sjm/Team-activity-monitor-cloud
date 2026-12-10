#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/opt/team-activity-monitor-cloud/deployment"
BACKUP_DIR="/var/backups/team-activity-monitor"
STAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
TARGET="$BACKUP_DIR/activity-$STAMP.dump"
TEMP="$TARGET.tmp"

cd "$PROJECT_DIR"
docker compose up -d postgres
install -d -m 700 "$BACKUP_DIR"
docker compose exec -T postgres pg_dump -U activity -d activity -Fc > "$TEMP"
chmod 600 "$TEMP"
mv "$TEMP" "$TARGET"
find "$BACKUP_DIR" -type f -name 'activity-*.dump' -mtime +30 -delete
echo "Database backup written: $TARGET"
