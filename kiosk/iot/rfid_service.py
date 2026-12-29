"""
Dịch vụ Quản lý Đầu đọc RFID PN532.
Hỗ trợ đa chế độ:
  1. Phần cứng thực tế qua I2C (Jetson Nano - C Driver hoặc CircuitPython)
  2. Chế độ giả lập (Simulation / Fallback) phục vụ dev trên laptop
Tích hợp cơ chế Debounce chống đọc lặp và chuẩn hóa mã thẻ.
"""

import os
import sys
import time
import subprocess
import threading
from typing import Optional, Callable

# Thêm kiosk root vào sys.path
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
KIOSK_ROOT = os.path.dirname(CURRENT_DIR)
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from core.config import RFID_C_BINARY, RFID_DEBOUNCE_SEC, DEMO_TAGS


class RFIDService:
    def __init__(self, debounce_sec: float = RFID_DEBOUNCE_SEC):
        self.debounce_sec = debounce_sec
        self.last_tag: Optional[str] = None
        self.last_scan_time: float = 0.0
        self.running = False
        self.worker_thread: Optional[threading.Thread] = None
        self.on_tag_detected: Optional[Callable[[str], None]] = None
        self.hardware_available = False
        self.mode = "UNKNOWN"

        self._init_hardware()

    def _ensure_c_binary(self):
        """Đảm bảo binary C được biên dịch đúng kiến trúc của máy hiện tại (đặc biệt là Jetson Nano ARM64)."""
        from core.config import RFID_C_DIR
        try:
            # Kiểm tra xem binary đã tồn tại và chạy thử được không
            if os.path.exists(RFID_C_BINARY) and os.access(RFID_C_BINARY, os.X_OK):
                res = subprocess.run([RFID_C_BINARY], timeout=0.2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                raise FileNotFoundError("Chưa có binary C")
        except (subprocess.TimeoutExpired, PermissionError):
            # TimeoutExpired nghĩa là binary chạy được bình thường và đang chờ quét thẻ -> Tốt!
            return True
        except (OSError, FileNotFoundError):
            # Lỗi kiến trúc (Exec format error giữa x86 và aarch64) hoặc chưa build -> Tự động compile
            try:
                res = subprocess.run(["make", "-C", RFID_C_DIR], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
                if res.returncode == 0:
                    return True
            except Exception:
                pass
        return os.path.exists(RFID_C_BINARY) and os.access(RFID_C_BINARY, os.X_OK)

    def _init_hardware(self):
        """Kiểm tra và quyết định chế độ đọc RFID."""
        # 1. Thử binary C nếu có phần cứng I2C (/dev/i2c-1 trên Jetson Nano)
        if os.path.exists("/dev/i2c-1") and self._ensure_c_binary():
            self.mode = "C_BINARY"
            self.hardware_available = True
            return

        # 2. Thử adafruit_pn532
        try:
            import board
            import busio
            from adafruit_pn532.i2c import PN532_I2C
            i2c = busio.I2C(board.SCL, board.SDA)
            pn532 = PN532_I2C(i2c, debug=False)
            ic, ver, rev, support = pn532.firmware_version
            self.mode = "PYTHON_CIRCUITPYTHON"
            self.hardware_available = True
            return
        except Exception:
            pass

        # 3. Fallback chế độ giả lập
        self.mode = "SIMULATION"
        self.hardware_available = False

    def _debounce_check(self, tag: str) -> bool:
        """Kiểm tra chống rung quẹt thẻ nhiều lần liên tiếp."""
        tag = tag.strip().upper()
        now = time.time()
        if tag == self.last_tag and (now - self.last_scan_time) < self.debounce_sec:
            return False  # Bỏ qua vì vừa đọc trong khoảng debounce
        self.last_tag = tag
        self.last_scan_time = now
        return True

    def trigger_tag(self, tag: str):
        """Hàm dùng cho cả phần cứng lẫn giả lập/bàn phím."""
        if not tag:
            return
        tag = tag.strip()
        # Chuyển đổi mã phím demo thành EPC thực nếu có
        if tag in DEMO_TAGS:
            tag = DEMO_TAGS[tag]["epc"]

        if self._debounce_check(tag):
            print(f"🎯 [RFID Event] Phát hiện mã RFID: [{tag}]")
            if self.on_tag_detected:
                self.on_tag_detected(tag)

    def _c_binary_loop(self):
        """Đọc thẻ từ luồng stdout của binary C rfid_reader_c với cơ chế tự phục hồi."""
        while self.running:
            # Dọn dẹp tiến trình rfid_reader_c cũ còn chiếm I2C (nếu còn lưu PID từ lần trước)
            # Không dùng pkill system-wide để tránh kill nhầm process khác cùng tên
            if hasattr(self, '_prev_rfid_proc') and self._prev_rfid_proc is not None:
                try:
                    if self._prev_rfid_proc.poll() is None:
                        self._prev_rfid_proc.kill()
                        self._prev_rfid_proc.wait(timeout=0.5)
                except Exception:
                    pass
                self._prev_rfid_proc = None
            time.sleep(0.1)

            if not self.running:
                break

            print(f"📡 [RFID Service] Đang kích hoạt đầu đọc C: {RFID_C_BINARY}...")
            proc = None
            try:
                proc = subprocess.Popen(
                    [RFID_C_BINARY],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    universal_newlines=True,
                    bufsize=1
                )
                # Lưu proc để vòng lặp tiếp theo có thể kill đúng PID, không dùng pkill system-wide
                self._prev_rfid_proc = proc
                while self.running and proc.poll() is None:
                    line = proc.stdout.readline()
                    if not line:
                        time.sleep(0.05)
                        continue
                    # Parsing: "🎉 [C-CORE] ĐÃ PHÁT HIỆN THẺ! UID: [4A:2B:1C:89]"
                    if "UID: [" in line:
                        start = line.find("UID: [")
                        if start == -1:
                            continue
                        start += len("UID: [")
                        end = line.find("]", start)
                        if end != -1:
                            uid = line[start:end].strip()
                            print(f"📡 [RFID Service] Đã bắt được thẻ UID: [{uid}]")
                            self.trigger_tag(uid)

                if proc and proc.poll() is not None:
                    err = proc.stderr.read() if proc.stderr else ""
                    print(f"⚠️ [RFID Service] Tiến trình rfid_reader_c kết thúc (code {proc.poll()}): {err.strip()}")
            except Exception as e:
                print(f"⚠️ [RFID Service] C reader error: {e}")
            finally:
                if proc and proc.poll() is None:
                    try:
                        proc.terminate()
                        proc.wait(timeout=0.5)
                    except Exception:
                        proc.kill()

            if self.running:
                print("🔄 [RFID Service] Tự động khởi động lại đầu đọc RFID sau 1.5s...")
                time.sleep(1.5)

    def _python_loop(self):
        """Vòng lặp đọc bằng adafruit_pn532."""
        try:
            import board
            import busio
            from adafruit_pn532.i2c import PN532_I2C
            i2c = busio.I2C(board.SCL, board.SDA)
            pn532 = PN532_I2C(i2c, debug=False)
            pn532.SAM_configuration()

            while self.running:
                uid = pn532.read_passive_target(timeout=0.3)
                if uid is not None:
                    uid_str = ":".join([f"{b:02X}" for b in uid])
                    self.trigger_tag(uid_str)
                time.sleep(0.05)
        except Exception as e:
            print(f"⚠️ [RFID Service] Python reader loop error: {e}")

    def start(self, callback: Callable[[str], None]):
        """Bắt đầu lắng nghe thẻ trong background thread."""
        if self.running:
            return
        self.running = True
        self.on_tag_detected = callback

        if self.mode == "C_BINARY":
            self.worker_thread = threading.Thread(target=self._c_binary_loop, daemon=True)
            self.worker_thread.start()
        elif self.mode == "PYTHON_CIRCUITPYTHON":
            self.worker_thread = threading.Thread(target=self._python_loop, daemon=True)
            self.worker_thread.start()
        else:
            # Chế độ giả lập: không cần background thread đọc I2C, kích hoạt qua trigger_tag
            pass

    def stop(self):
        """Dừng luồng đọc thẻ."""
        self.running = False
        self.last_tag = None
        proc = getattr(self, "_prev_rfid_proc", None)
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._prev_rfid_proc = None

    def scan_single_tag(self, timeout: float = 10.0) -> Optional[str]:
        """
        Quét thẻ đơn (chặn đồng bộ cho đến khi phát hiện thẻ hoặc hết thời gian timeout).
        Phục vụ các luồng tuần tự như:
          - Nhập thiết bị mới (quẹt thẻ để lấy UID)
          - Quét kiểm tra thiết bị cũ
        """
        start_time = time.time()

        if self.mode == "C_BINARY":
            try:
                proc = subprocess.Popen(
                    [RFID_C_BINARY],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    universal_newlines=True,
                    bufsize=1
                )
                try:
                    while time.time() - start_time < timeout:
                        line = proc.stdout.readline()
                        if not line:
                            time.sleep(0.05)
                            continue
                        if "UID: [" in line:
                            start = line.find("UID: [") + 6
                            end = line.find("]", start)
                            if start != -1 and end != -1:
                                uid = line[start:end].strip()
                                return uid
                    return None
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=0.5)
                        except subprocess.TimeoutExpired:
                            proc.kill()
            except Exception as e:
                print(f"⚠️ [RFID Service] Lỗi khi chạy binary C đọc đơn: {e}")
                return None

        elif self.mode == "PYTHON_CIRCUITPYTHON":
            try:
                import board
                import busio
                from adafruit_pn532.i2c import PN532_I2C
                i2c = busio.I2C(board.SCL, board.SDA)
                pn532 = PN532_I2C(i2c, debug=False)
                pn532.SAM_configuration()

                while time.time() - start_time < timeout:
                    uid = pn532.read_passive_target(timeout=0.5)
                    if uid is not None:
                        return ":".join([f"{b:02X}" for b in uid])
                    time.sleep(0.1)
                return None
            except Exception as e:
                print(f"⚠️ [RFID Service] Lỗi Python scan_single_tag: {e}")
                return None

        else:
            # Chế độ GIẢ LẬP: cho phép người dùng nhập mã thẻ hoặc chọn thẻ demo
            print("\n   [Chế độ Giả Lập] Nhập mã thẻ EPC/UID hoặc chọn thẻ demo:")
            for k, v in DEMO_TAGS.items():
                print(f"   [{k}] {v['name']} ({v['epc']})")
            user_input = input("   👉 Nhập mã thẻ (hoặc phím 1-8, Enter để bỏ qua): ").strip()
            if not user_input:
                return None
            if user_input in DEMO_TAGS:
                return DEMO_TAGS[user_input]["epc"]
            return user_input.upper()
