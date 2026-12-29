#!/bin/bash
# ==============================================================================
# SCRIPT KHOI CHAY HE THONG KIOSK TREN JETSON NANO
# ==============================================================================

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
DIR="$( cd "$SCRIPT_DIR/.." && pwd )"
cd "$DIR"
# Nạp cấu hình lưu trên Jetson trước khi chọn Backend và giảng đường.
config_file="${XDG_CONFIG_HOME:-$HOME/.config}/edge-kiosk/runtime.env"
if [ -r "$config_file" ]; then
    set -a
    source "$config_file"
    set +a
fi

# Biên dịch chương trình đọc RFID trước khi mở giao diện.
make -C "$DIR/kiosk/iot"

# Tránh chạy nhiều kiosk trên cùng máy
mkdir -p "$DIR/kiosk/data"
if command -v flock >/dev/null; then
    exec 9>"$DIR/kiosk/data/kiosk.lock"
    flock -n 9 || { echo "Kiosk đang chạy." >&2; exit 1; }
fi

# Kiểm tra quyền I2C
if [ -e /dev/i2c-1 ] && [ ! -w /dev/i2c-1 ]; then
    echo "Cần cấp quyền nhóm i2c cho tài khoản chạy kiosk." >&2
    exit 1
fi

# Dam bao PostgreSQL chay
if command -v systemctl &>/dev/null && ! systemctl is-active --quiet postgresql 2>/dev/null; then
    sudo systemctl start postgresql 2>/dev/null || true
fi

# Chỉ chạy Backend cục bộ khi chưa cấu hình máy chủ riêng.
if [ -d "$DIR/backend/node_modules" ] && [ -z "${KIOSK_BACKEND_URL:-}" ]; then
    BACKEND_PID=$(pgrep -f "nest start" || true)
    if [ -z "$BACKEND_PID" ]; then
        cd "$DIR/backend"
        NODE_OPTIONS="--max-old-space-size=512" npm run start:dev 9>&- > "$DIR/backend.log" 2>&1 &
        sleep 3
        cd "$DIR"
    fi
fi

export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"
export PYTHONUNBUFFERED=1
export KIOSK_HALL_CODE="${KIOSK_HALL_CODE:-D9}"

echo "🚀 [Kiosk] Khởi chạy Kiosk cho tòa nhà: [$KIOSK_HALL_CODE]"
# Ưu tiên Python của dự án, sau đó dùng Python hệ thống.
if [ -x "$DIR/.venv/bin/python" ]; then
    exec "$DIR/.venv/bin/python" "$DIR/kiosk/main.py"
fi
exec python3 "$DIR/kiosk/main.py"
