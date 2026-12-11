#!/bin/bash
# ==============================================================================
# SCRIPT MỞ GIAO DIỆN QUẢN TRỊ (ĐĂNG KÝ GIÁO VIÊN & THIẾT BỊ)
# ==============================================================================

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
DIR="$( cd "$SCRIPT_DIR/.." && pwd )"
HTML_PATH="$DIR/web_admin/index.html"

echo "=================================================="
echo "  🌐 KHỞI ĐỘNG GIAO DIỆN ADMIN (QUẢN TRỊ VIÊN)"
echo "=================================================="
echo "Đường dẫn file: $HTML_PATH"

# Thử mở bằng trình duyệt mặc định trên máy
if which xdg-open > /dev/null; then
    xdg-open "$HTML_PATH" &
elif which google-chrome > /dev/null; then
    google-chrome "$HTML_PATH" &
elif which firefox > /dev/null; then
    firefox "$HTML_PATH" &
else
    echo "⚠️ Không tìm thấy trình duyệt đồ họa mặc định."
    echo "👉 Bạn hãy mở trực tiếp file này trên trình duyệt:"
    echo "   file://$HTML_PATH"
fi

echo "✅ Đã gửi lệnh mở trình duyệt."
