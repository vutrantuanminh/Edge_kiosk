#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CÂU LỆNH BÍ MẬT: QUÉT TRỰC TIẾP THẺ ĐỂ GÁN MASTER KEY CHO CÁC TÒA NHÀ
Tự động kích hoạt đầu đọc PN532 I2C, chờ bạn quẹt lần lượt từng thẻ
và tự động gán thẳng vào các tòa nhà (Mặc định: Tòa D9 -> Tòa B1).

Sử dụng:
  ./scripts/scan_master_key.sh           (Quẹt thẻ 1 nhận D9, quẹt thẻ 2 nhận B1)
  ./scripts/scan_master_key.sh D9 B1     (Tương tự, có thể tùy biến danh sách tòa)
"""

import sys
import os
import time
import subprocess
import json
import urllib.request
import urllib.error
import platform

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(os.path.dirname(CURRENT_DIR))
RFID_C_BINARY = os.path.join(PROJECT_ROOT, "kiosk", "iot", "bin", "rfid_reader_c")

IS_JETSON = os.path.exists("/etc/nv_tegra_release") or platform.machine() in ("aarch64", "arm64")
DEFAULT_BACKEND_IP = "192.168.1.6" if IS_JETSON else "127.0.0.1"
def detect_backend_ip():
    if not IS_JETSON:
        return "127.0.0.1"
    candidates = ["192.168.1.11", "192.168.1.6", "172.20.10.2"]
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
            sock.settimeout(0.3)
            if sock.connect_ex((candidate, 3002)) == 0:
                sock.close()
                return candidate
            sock.close()
        except Exception:
            pass
    return "192.168.1.11"

DEFAULT_BACKEND_IP = os.environ.get("DEFAULT_BACKEND_IP", detect_backend_ip())

API_URL = os.environ.get(
    "API_URL",
    os.environ.get(
        "BACKEND_URL",
        os.environ.get("KIOSK_BACKEND_URL", f"http://{DEFAULT_BACKEND_IP}:3002/api")
    )
).rstrip("/")


def api_request(endpoint, method="GET", data=None):
    url = f"{API_URL}/{endpoint.lstrip('/')}"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if os.environ.get("KIOSK_API_KEY"):
        headers["X-Kiosk-Key"] = os.environ["KIOSK_API_KEY"]
    body = json.dumps(data).encode("utf-8") if data is not None else None

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            content = resp.read().decode("utf-8")
            return json.loads(content) if content else {}
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8")
        try:
            parsed = json.loads(err_msg)
            message = parsed.get("message", err_msg)
        except Exception:
            message = err_msg
        raise RuntimeError(f"HTTP {e.code}: {message}")
    except Exception as e:
        raise RuntimeError(f"Lỗi kết nối Backend ({url}): {e}")


def ensure_lecture_hall(code: str):
    code = code.strip().upper()
    try:
        halls = api_request("lecture-halls")
        for h in halls:
            if h.get("code", "").upper() == code:
                return h
        
        # Tạo mới nếu chưa có (ví dụ tòa D9)
        new_hall = {
            "code": code,
            "name": f"Giảng đường {code}",
            "location": f"Tòa {code}"
        }
        created = api_request("lecture-halls", method="POST", data=new_hall)
        print(f"✨ [Auto-Create] Đã tạo mới Giảng đường [{code}] trên hệ thống.")
        return created
    except Exception as e:
        raise RuntimeError(f"Không thể kiểm tra/tạo tòa nhà {code}: {e}")


def assign_master_key_to_hall(epc: str, hall: dict):
    epc = epc.strip().upper()
    hall_id = hall["id"]
    hall_code = hall["code"]
    hall_name = hall["name"]

    managers = api_request("managers")

    # Gỡ thẻ khỏi tòa khác nếu bị trùng
    for m in managers:
        m_epc = (m.get("rfidCardEpc") or "").upper()
        if m_epc == epc:
            curr_hall_id = m.get("lectureHallId") or (m.get("lectureHall") or {}).get("id")
            if curr_hall_id != hall_id:
                old_name = (m.get("lectureHall") or {}).get("name", "khác")
                print(f"   ⚠️ Thẻ '{epc}' trước đó thuộc {old_name}. Đang chuyển giao sang {hall_name}...")
                api_request(f"managers/{m['id']}", method="PATCH", data={"rfidCardEpc": None})

    # Tìm manager của tòa mục tiêu
    target_mgr = None
    for m in managers:
        m_hall_id = m.get("lectureHallId") or (m.get("lectureHall") or {}).get("id")
        if m_hall_id == hall_id:
            target_mgr = m
            break

    if target_mgr:
        api_request(f"managers/{target_mgr['id']}", method="PATCH", data={"rfidCardEpc": epc})
    else:
        new_mgr = {
            "managerCode": f"KEY_{hall_code}",
            "fullName": f"Master Key {hall_name}",
            "lectureHallId": hall_id,
            "rfidCardEpc": epc,
            "status": "active"
        }
        api_request("managers", method="POST", data=new_mgr)


def stop_competing_rfid_processes():
    """Tắt các tiến trình rfid_reader_c cũ để giải phóng bus I2C-1."""
    try:
        subprocess.run(["pkill", "-f", "rfid_reader_c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.3)
    except Exception:
        pass


def scan_single_card(target_hall_code: str, exclude_tags: set) -> str:
    """Đọc 1 thẻ từ anten PN532 hoặc cho phép nhập/mô phỏng nếu không có phần cứng."""
    has_hw = IS_JETSON and os.path.exists("/dev/i2c-1") and os.path.exists(RFID_C_BINARY)
    
    if not has_hw:
        print(f"\n⚠️ [Thông báo] Không phát hiện phần cứng PN532 I2C trên máy tính này.")
        print(f"👉 Để quẹt thẻ vật lý, bạn hãy chạy lệnh này trực tiếp trên Jetson Nano:")
        print(f"   ssh jetson \"cd ~/datn_project && ./scripts/scan_master_key.sh\"")
        print(f"Hoặc nhập mã thẻ thủ công cho tòa [{target_hall_code}]:")
        while True:
            manual = input(f"Nhập mã thẻ cho tòa {target_hall_code} (hoặc Ctrl+C để hủy): ").strip().upper()
            if not manual:
                continue
            if manual in exclude_tags:
                print(f"❌ Thẻ [{manual}] vừa được gán cho tòa trước! Vui lòng dùng thẻ khác.")
                continue
            return manual

    # Có phần cứng PN532
    stop_competing_rfid_processes()
    proc = subprocess.Popen(
        [RFID_C_BINARY],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
        bufsize=1
    )

    try:
        print(f"   ⏳ Đang chờ bạn quẹt thẻ vào anten PN532...")
        while proc.poll() is None:
            line = proc.stdout.readline()
            if not line:
                time.sleep(0.05)
                continue
            
            if "UID: [" in line:
                start = line.find("UID: [") + 6
                end = line.find("]", start)
                if start != -1 and end != -1:
                    raw_uid = line[start:end].strip().upper()
                    # Chuẩn hóa (ví dụ: 04:A1:B2:C3 -> 04:A1:B2:C3)
                    if raw_uid in exclude_tags:
                        print(f"\n   ⚠️ Bạn vừa quẹt lại thẻ của tòa trước ({raw_uid})! Hãy nhấc ra và quẹt thẻ khác...")
                        time.sleep(1.5)
                        continue
                    
                    # Đọc thành công thẻ mới
                    proc.terminate()
                    proc.wait(timeout=1.0)
                    return raw_uid
    finally:
        if proc.poll() is None:
            proc.kill()


def main():
    targets = sys.argv[1:]
    if not targets:
        targets = ["D9", "B1"]  # Mặc định theo yêu cầu của bạn: D9 rồi đến B1

    print("=" * 80)
    print("      🔮 CÂU LỆNH BÍ MẬT: ĐĂNG KÝ NHANH MASTER KEY CHO KIOSK")
    print("=" * 80)
    print(f"🌐 Backend API  : {API_URL}")
    print(f"📋 Mục tiêu      : Quét lần lượt {len(targets)} thẻ cho các tòa: {', '.join(targets)}")
    print("=" * 80)

    # Đảm bảo kết nối Backend
    try:
        api_request("lecture-halls")
    except Exception as e:
        print(f"❌ Không thể kết nối Backend tại {API_URL}!\nChi tiết: {e}")
        print("Vui lòng đảm bảo Backend NestJS đang chạy (node dist/main.js).")
        sys.exit(1)

    assigned_results = {}
    used_epcs = set()

    for idx, hall_code in enumerate(targets, 1):
        hall_code = hall_code.upper().strip()
        print(f"\n👉 [BƯỚC {idx}/{len(targets)}] ĐĂNG KÝ MASTER KEY CHO TÒA NHÀ [{hall_code}]")
        print(f"   Xin mời quẹt thẻ thứ {idx} lên đầu đọc PN532...")

        # Đảm bảo tòa nhà có trong DB
        hall = ensure_lecture_hall(hall_code)

        # Quét thẻ
        epc = scan_single_card(hall_code, used_epcs)
        used_epcs.add(epc)

        # Gán vào DB
        assign_master_key_to_hall(epc, hall)
        assigned_results[hall_code] = epc

        print(f"   🎉 [TÍNH TOONG!] ĐÃ BẮT ĐƯỢC THẺ! UID: [{epc}]")
        print(f"   ✅ ĐÃ GÁN THÀNH CÔNG LÀM MASTER KEY TÒA [{hall_code}] ({hall.get('name')})!")
        
        # Chờ 2 giây để người dùng nhấc thẻ ra trước khi quét thẻ kế tiếp
        if idx < len(targets):
            print("   (Vui lòng nhấc thẻ ra khỏi anten để chuẩn bị quét thẻ tiếp theo...)")
            time.sleep(2.0)

    print("\n" + "=" * 80)
    print("               ✨ HOÀN TẤT ĐĂNG KÝ TẤT CẢ MASTER KEY!")
    print("=" * 80)
    for h_code, tag in assigned_results.items():
        print(f"  🏢 Tòa {h_code:<6}  ====>  Master Key: [{tag}]")
    print("=" * 80)
    print("💡 Giờ đây bạn có thể dùng các thẻ này quẹt trực tiếp trên Kiosk để mở Chế độ Quản lý!\n")


if __name__ == "__main__":
    main()
