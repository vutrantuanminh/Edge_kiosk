#!/bin/bash
# ==============================================================================
# SCRIPT SETUP TỰ ĐỘNG MÔI TRƯỜNG CHẠY THỬ TRÊN MÁY CÁ NHÂN (LAPTOP / PC)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
ROOT_DIR="$( cd "$SCRIPT_DIR/.." && pwd )"
cd "$ROOT_DIR"

echo "=================================================================="
echo "  EDGE KIOSK - SETUP MÔI TRƯỜNG CHẠY THỬ LOCAL"
echo "=================================================================="

# 1. Thiết lập Python venv (.venv) & cài thư viện Kiosk/AI
PYTHON_SYS="$(command -v python3 || true)"
if [ -z "$PYTHON_SYS" ]; then
    echo "❌ Không tìm thấy python3. Vui lòng cài Python 3.10+ trước."
    exit 1
fi

if [ ! -d "$ROOT_DIR/.venv" ]; then
    echo "[1/5] Tạo virtual environment tại $ROOT_DIR/.venv..."
    "$PYTHON_SYS" -m venv "$ROOT_DIR/.venv"
fi

VENV_PY="$ROOT_DIR/.venv/bin/python"
VENV_PIP="$ROOT_DIR/.venv/bin/pip"

echo "[2/5] Cài đặt thư viện Python (kiosk/requirements.txt)..."
"$VENV_PIP" install --upgrade pip
"$VENV_PIP" install -r "$ROOT_DIR/kiosk/requirements.txt"

# 2. Cài đặt & build Backend NestJS
if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
    echo "[3/5] Cài đặt dependencies & build Backend (Node $(node -v))..."
    cd "$ROOT_DIR/backend"
    npm install
    if [ ! -f "$ROOT_DIR/backend/.env" ] && [ -f "$ROOT_DIR/backend/.env.example" ]; then
        cp "$ROOT_DIR/backend/.env.example" "$ROOT_DIR/backend/.env"
        echo "   -> Đã tạo backend/.env từ .env.example"
    fi
    npm run build
    npm test
    cd "$ROOT_DIR"
else
    echo "⚠️ Không tìm thấy Node.js/npm — bỏ qua bước setup Backend."
    echo "   (Cài Node.js v22.22+ hoặc v24 LTS rồi chạy: cd backend && npm install && npm run build)"
fi

# 3. Biên dịch C driver RFID PN532
if command -v make >/dev/null 2>&1 && command -v gcc >/dev/null 2>&1; then
    echo "[4/5] Biên dịch driver RFID C (kiosk/iot)..."
    make -C "$ROOT_DIR/kiosk/iot"
else
    echo "⚠️ Không có make/gcc — bỏ qua biên dịch kiosk/iot."
fi

# 4. Kiểm thử bộ đệm Offline & SyncWorker
echo "[5/5] Chạy kiểm thử OfflineStore & SyncWorker..."
"$VENV_PY" "$ROOT_DIR/kiosk/tests/test_offline_sync.py"

echo ""
echo "=================================================================="
echo "  ✅ SETUP HOÀN TẤT!"
echo "=================================================================="
echo "Các lệnh chạy nhanh:"
echo "  1. Chạy Kiosk kèm Bảng Giả Lập (không cần phần cứng / DB):"
echo "     .venv/bin/python kiosk/tests/run_kiosk_simulator.py"
echo "  2. Chạy Kiosk thực tế:"
echo "     .venv/bin/python kiosk/main.py"
echo "  3. Chạy Backend (nếu đã có PostgreSQL):"
echo "     cd backend && npm run seed && npm run start:dev"
echo "  4. Mở Web Admin:"
echo "     ./scripts/open_admin.sh"
echo "=================================================================="
