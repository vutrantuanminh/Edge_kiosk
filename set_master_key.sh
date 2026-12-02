#!/bin/bash
# ==============================================================================
# CÔNG CỤ CÀI ĐẶT NHANH THẺ MASTER KEY CHO TÒA NHÀ / KIOSK
# ==============================================================================

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"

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

exec "$PYTHON_BIN" "$DIR/tools/set_master_key.py" "$@"

