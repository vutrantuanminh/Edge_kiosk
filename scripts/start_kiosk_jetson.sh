#!/bin/bash
# ==============================================================================
# SCRIPT KHOI CHAY HE THONG KIOSK TREN JETSON NANO
# ==============================================================================

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
DIR="$( cd "$SCRIPT_DIR/.." && pwd )"
cd "$DIR"
config_file="${XDG_CONFIG_HOME:-$HOME/.config}/edge-kiosk/runtime.env"
if [ -r "$config_file" ]; then
    set -a
    source "$config_file"
    set +a
fi

make -C "$DIR/kiosk/iot"

# Cap quyen I2C neu can
if [ -e /dev/i2c-1 ] && [ ! -w /dev/i2c-1 ]; then
    sudo chmod 666 /dev/i2c-1 2>/dev/null || true
fi

# Dam bao PostgreSQL chay
if command -v systemctl &>/dev/null && ! systemctl is-active --quiet postgresql 2>/dev/null; then
    sudo systemctl start postgresql 2>/dev/null || true
fi

# Khoi dong Backend neu co san node_modules tren may cuc bo
if [ -d "$DIR/backend/node_modules" ]; then
    BACKEND_PID=$(pgrep -f "nest start" || true)
    if [ -z "$BACKEND_PID" ]; then
        cd "$DIR/backend"
        NODE_OPTIONS="--max-old-space-size=512" npm run start:dev > "$DIR/backend.log" 2>&1 &
        sleep 3
        cd "$DIR"
    fi
fi

# Don dep cac tien trinh RFID va Kiosk cu tranh xung dot I2C
pkill -9 -f rfid_reader_c 2>/dev/null || true
pkill -9 -f "kiosk/main.py|kiosk_app.py" 2>/dev/null || true
sleep 0.5

export DISPLAY=:0
export XAUTHORITY=/home/oc/.Xauthority
export PYTHONUNBUFFERED=1
export KIOSK_HALL_CODE="${KIOSK_HALL_CODE:-D9}"

echo "🚀 [Kiosk] Khởi chạy Kiosk cho tòa nhà: [$KIOSK_HALL_CODE]"
exec python3 "$DIR/kiosk/main.py"
