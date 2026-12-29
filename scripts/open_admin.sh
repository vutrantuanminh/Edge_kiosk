#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ADMIN_URL="http://localhost:8081/"

python3 - "$DIR/web_admin" <<'PY'
import subprocess
import sys
import urllib.request

try:
    with urllib.request.urlopen("http://localhost:8081/", timeout=2) as response:
        if b'id="backendUrl"' not in response.read():
            raise SystemExit("Cong 8081 dang phuc vu ung dung khac.")
except urllib.error.URLError:
    subprocess.Popen(
        [sys.executable, "-m", "http.server", "8081", "--bind", "0.0.0.0",
         "--directory", sys.argv[1]],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True,
    )
PY

if command -v google-chrome >/dev/null; then
    google-chrome "$ADMIN_URL" >/dev/null 2>&1 &
elif command -v xdg-open >/dev/null; then
    xdg-open "$ADMIN_URL" >/dev/null 2>&1 &
else
    echo "$ADMIN_URL"
fi
