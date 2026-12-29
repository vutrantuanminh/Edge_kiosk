"""
Cấu hình tập trung cho Kiosk Mượn Trả Thiết Bị trên Jetson Nano.
Tối ưu hóa tài nguyên phần cứng cho Jetson Nano (ARM64 Cortex-A57, 4GB RAM, Tegra GPU).
"""

import os
import platform

# Đường dẫn thư mục (file nằm trong kiosk/core/ -> KIOSK_ROOT là kiosk/)
KIOSK_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(KIOSK_ROOT, "data", "teachers")
os.makedirs(DATA_DIR, exist_ok=True)

# Kiểm tra xem có đang chạy thực tế trên Jetson Nano không
IS_JETSON = os.path.exists("/etc/nv_tegra_release") or platform.machine() in ("aarch64", "arm64")

# Cấu hình Backend NestJS:
def detect_backend_ip():
    # Máy phát triển dùng localhost; Jetson thử các địa chỉ trong mạng LAN.
    if not IS_JETSON:
        return "127.0.0.1"
    candidates = ["192.168.1.6", "192.168.1.11", "172.20.10.2"]
    try:
        import subprocess
        out = subprocess.check_output(["ip", "neigh"], stderr=subprocess.DEVNULL).decode()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 1 and parts[0] not in candidates and not parts[0].endswith(".1"):
                candidates.append(parts[0])
    except Exception:
        pass
    import socket
    for candidate in candidates:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.15)
            if sock.connect_ex((candidate, 3002)) == 0:
                sock.close()
                return candidate
            sock.close()
        except Exception:
            pass
    return "192.168.1.6"

# URL khai báo thủ công được ưu tiên hơn IP mặc định hoặc IP tự dò.
BACKEND_URL = os.environ.get("KIOSK_BACKEND_URL", "").rstrip("/")
if not BACKEND_URL:
    backend_ip = os.environ.get("DEFAULT_BACKEND_IP") or detect_backend_ip()
    BACKEND_URL = f"http://{backend_ip}:3002/api"
REQUEST_TIMEOUT = 5.0  # Giây (tránh treo giao diện)

# Cấu hình AI Face Recognition (Tối ưu hóa CPU/GPU Jetson Nano)
# Với quy mô N=1000 khuôn mặt:
# - RECOGNITION_TOLERANCE mặc định 0.42, có thể cấu hình qua FACE_TOLERANCE.
# - FACE_DEDUP_TOLERANCE = 0.36: Chặn trùng lặp khuôn mặt cùng 1 người (thực tế ~0.20-0.35, khác người >= 0.42)
RECOGNITION_TOLERANCE = float(os.environ.get("FACE_TOLERANCE", "0.42"))
FACE_DEDUP_TOLERANCE = 0.36
SCAN_TIMEOUT = 6.5  # Giây tối đa trước khi báo không nhận diện được
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
USE_CSI_CAMERA = os.environ.get("USE_CSI_CAMERA", "0") == "1"
FRAME_WIDTH = 640
FRAME_HEIGHT = 480

def get_jetson_csi_pipeline(
    capture_width=1280,
    capture_height=720,
    display_width=640,
    display_height=480,
    framerate=30,
    flip_method=0,
):
    """GStreamer pipeline cho Camera CSI (IMX219 / Raspberry Pi Camera v2) trên Jetson Nano."""
    return (
        "nvarguscamerasrc ! "
        "video/x-raw(memory:NVMM), "
        f"width=(int){capture_width}, height=(int){capture_height}, "
        "format=(string)NV12, "
        f"framerate=(fraction){framerate}/1 ! "
        f"nvvidconv flip-method={flip_method} ! "
        f"video/x-raw, width=(int){display_width}, height=(int){display_height}, format=(string)BGRx ! "
        "videoconvert ! "
        "video/x-raw, format=(string)BGR ! appsink drop=true max-buffers=1"
    )

# Cấu hình IoT / RFID PN532 (Pin 3: SDA, Pin 5: SCL -> /dev/i2c-1)
I2C_BUS = int(os.environ.get("RFID_I2C_BUS", "1"))
PN532_I2C_ADDR = int(os.environ.get("RFID_I2C_ADDR", "0x24"), 16)
RFID_C_DIR = os.path.join(KIOSK_ROOT, "iot")
RFID_C_BINARY = os.path.join(RFID_C_DIR, "bin", "rfid_reader_c")
RFID_DEBOUNCE_SEC = 2.0  # Chống quẹt lặp lại cùng 1 thẻ trong 2s

# Giảng đường / Tòa nhà mà Kiosk này phụ trách:
KIOSK_HALL_CODE = os.environ.get("KIOSK_HALL_CODE", "D9")

# Danh sách EPC / UID demo phục vụ kiểm thử (khi không có phần cứng I2C)
DEMO_TAGS = {
    "1": {"epc": "EPC-MICRO-001", "name": "Micro #1"},
    "2": {"epc": "EPC-MICRO-002", "name": "Micro #2"},
    "3": {"epc": "EPC-MICRO-003", "name": "Micro #3"},
    "4": {"epc": "EPC-HDMI-001", "name": "HDMI Cable #1"},
    "5": {"epc": "EPC-HDMI-002", "name": "HDMI Cable #2"},
    "6": {"epc": "EPC-REMOTE-001", "name": "Remote #1"},
    "7": {"epc": "EPC-REMOTE-002", "name": "Remote #2"},
    "8": {"epc": "EPC-ADAPTER-001", "name": "Adapter #1"},
    "9": {"epc": "EPC-MGR-001", "name": "Thẻ Master Quản Lý CB001 (Tòa GDA)"},
}
