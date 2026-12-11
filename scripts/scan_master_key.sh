#!/bin/bash
# ==============================================================================
# CÂU LỆNH BÍ MẬT: QUÉT TRỰC TIẾP THẺ GÁN MASTER KEY CHO TÒA D9 VÀ B1
# ==============================================================================

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
DIR="$( cd "$SCRIPT_DIR/.." && pwd )"

# Nếu chạy trên Laptop (không phải Jetson Nano), tự động kết nối qua Jetson Nano để dùng đầu đọc PN532
if [ ! -e "/etc/nv_tegra_release" ]; then
    echo "⚡ Phát hiện đang chạy trên Laptop. Tự động kết nối tới đầu đọc PN532 trên Jetson Nano..."
    ssh -t jetson "cd ~/datn_project && ./scripts/scan_master_key.sh $*"
    exit $?
fi

# Tự động tìm môi trường Python
if [ -x "/home/oc/Desktop/test/venv/bin/python" ]; then
    PYTHON_BIN="/home/oc/Desktop/test/venv/bin/python"
elif [ -x "$DIR/venv/bin/python" ]; then
    PYTHON_BIN="$DIR/venv/bin/python"
elif [ -x "$DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$DIR/.venv/bin/python"
else
    PYTHON_BIN="python3"
fi

exec "$PYTHON_BIN" -u "$DIR/tools/admin/scan_master_key.py" "$@"
