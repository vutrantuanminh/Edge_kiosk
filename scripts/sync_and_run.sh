#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
ROOT_DIR="$( cd "$SCRIPT_DIR/.." && pwd )"
cd "$ROOT_DIR"

REMOTE_HOST="jetson"
REMOTE_DIR="~/datn_project"
COMMAND=${1:-""}

echo "[Sync] Dang dong bo ma nguon sang Jetson Nano..."
ssh $REMOTE_HOST "mkdir -p $REMOTE_DIR"

rsync -az --delete \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.git' \
    --exclude='iot_core/' \
    --exclude='data/' \
    --exclude='iot/build/' \
    --exclude='iot/bin/' \
    ./kiosk/ $REMOTE_HOST:$REMOTE_DIR/kiosk/

rsync -az \
    --include='.env.example' --exclude='.env*' \
    --exclude='*.tsbuildinfo' \
    --exclude='node_modules/' \
    --exclude='dist/' \
    --exclude='.git' \
    ./backend/ $REMOTE_HOST:$REMOTE_DIR/backend/

rsync -az ./scripts/ $REMOTE_HOST:$REMOTE_DIR/scripts/
rsync -az ./web_admin/ $REMOTE_HOST:$REMOTE_DIR/web_admin/
rsync -az ./tools/ $REMOTE_HOST:$REMOTE_DIR/tools/

if [ -n "$COMMAND" ]; then
    ssh -t $REMOTE_HOST "cd $REMOTE_DIR && $COMMAND"
else
    echo "[Sync] Hoan tat."
fi
