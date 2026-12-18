#!/usr/bin/env bash

set -Eeuo pipefail

APP_DIR="/opt/opengym"
BACKUP_DIR="/opt/backups/opengym"
TIMESTAMP="$(date +%Y-%m-%d_%H-%M-%S)"
BACKUP_FILE="$BACKUP_DIR/opengym-data-$TIMESTAMP.tar.gz"

echo "==> Checking openGym data"

if [ ! -d "$APP_DIR/data" ]; then
        echo "ERROR: $APP_DIR/data does not exist."
            exit 1
fi

mkdir -p "$BACKUP_DIR"

echo "==> Creating backup"
echo "    $BACKUP_FILE"

cd "$APP_DIR"

sudo tar -czf "$BACKUP_FILE" data/

echo "==> Verifying backup"

if sudo tar -tzf "$BACKUP_FILE" >/dev/null; then
        echo "    Backup verified successfully."
    else
            echo "ERROR: Backup verification failed."
                rm -f "$BACKUP_FILE"
                    exit 1
fi

echo
echo "==> Backup complete"
ls -lh "$BACKUP_FILE"
