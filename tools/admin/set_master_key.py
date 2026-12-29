#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Công cụ cấu hình nhanh thẻ Master Key (Chìa khóa quản lý Kiosk).
Mỗi tòa nhà có 1 thẻ Master Key duy nhất dùng để mở Kiosk sang Chế độ Quản lý.

Sử dụng:
  ./scripts/set_master_key.sh <MÃ_THẺ_RFID> [MÃ_TÒA_NHÀ]
  Ví dụ:
    ./scripts/set_master_key.sh E28011700000020123456789 GDA
    ./scripts/set_master_key.sh E28011700000020123456789          (Mặc định là tòa GDA)
    ./scripts/set_master_key.sh                                   (Xem danh sách Master Key hiện tại)
    ./scripts/set_master_key.sh --clear GDA                       (Hủy thẻ Master Key của tòa GDA)
"""

import sys
import os
import json
import urllib.request
import urllib.error
import platform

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

def get_halls():
    return api_request("lecture-halls")

def get_managers():
    return api_request("managers")

def list_keys():
    print("=" * 86)
    print("             📋 DANH SÁCH THẺ MASTER KEY THEO TÒA NHÀ / KIOSK")
    print("=" * 86)
    try:
        halls = get_halls()
        managers = get_managers()
    except Exception as e:
        print(f"❌ Không thể kết nối Backend ({API_URL}): {e}")
        return

    # Map hall_id to manager
    mgr_map = {}
    for m in managers:
        hall_id = m.get("lectureHallId") or (m.get("lectureHall") or {}).get("id")
        if hall_id:
            mgr_map[hall_id] = m

    print(f"{'MÃ TÒA':<8} | {'TÊN TÒA NHÀ / GIẢNG ĐƯỜNG':<32} | {'MASTER KEY (RFID EPC)':<26} | {'TRẠNG THÁI'}")
    print("-" * 86)
    for h in halls:
        code = h.get("code", "---")
        name = h.get("name", "---")
        mgr = mgr_map.get(h["id"])
        epc = mgr.get("rfidCardEpc") if mgr else None
        
        if epc:
            status = "✅ Đã gán"
            epc_display = epc
        else:
            status = "⚪ Chưa có thẻ"
            epc_display = "(Chưa cài đặt)"
            
        print(f"{code:<8} | {name[:32]:<32} | {epc_display[:26]:<26} | {status}")

    print("=" * 86)
    print("👉 Cú pháp gán Master Key:")
    print("   ./scripts/set_master_key.sh <MÃ_THẺ_RFID> [MÃ_TÒA_NHÀ]")
    print("   Ví dụ: ./scripts/set_master_key.sh E28011700000020123456789 GDA\n")

def set_key(epc: str, hall_code: str = "GDA"):
    epc = epc.strip().upper()
    hall_code = hall_code.strip().upper()
    
    if not epc:
        print("❌ Mã thẻ RFID không được để trống!")
        sys.exit(1)

    try:
        halls = get_halls()
        managers = get_managers()
    except Exception as e:
        print(f"❌ Không thể kết nối Backend ({API_URL}): {e}")
        sys.exit(1)

    # Tìm giảng đường
    target_hall = None
    for h in halls:
        if h.get("code", "").upper() == hall_code:
            target_hall = h
            break
            
    if not target_hall:
        print(f"❌ Không tìm thấy tòa nhà có mã: '{hall_code}'")
        available = ", ".join([h.get("code", "") for h in halls if h.get("code")])
        print(f"Các mã tòa nhà hiện có trên hệ thống: {available}")
        sys.exit(1)

    # Kiểm tra xem thẻ EPC này có đang được gán cho tòa nào khác không
    for m in managers:
        m_epc = (m.get("rfidCardEpc") or "").upper()
        if m_epc == epc:
            current_hall_id = m.get("lectureHallId") or (m.get("lectureHall") or {}).get("id")
            if current_hall_id != target_hall["id"]:
                old_hall_name = (m.get("lectureHall") or {}).get("name", "khác")
                print(f"⚠️ Thẻ '{epc}' đang thuộc về {old_hall_name}. Đang chuyển giao sang {target_hall['name']}...")
                api_request(f"managers/{m['id']}", method="PATCH", data={"rfidCardEpc": None})

    # Tìm manager của target hall
    target_mgr = None
    for m in managers:
        hall_id = m.get("lectureHallId") or (m.get("lectureHall") or {}).get("id")
        if hall_id == target_hall["id"]:
            target_mgr = m
            break

    if target_mgr:
        # Cập nhật manager đã có
        api_request(f"managers/{target_mgr['id']}", method="PATCH", data={"rfidCardEpc": epc})
    else:
        # Tạo manager đại diện cho tòa nhà này
        new_mgr = {
            "managerCode": f"CB_{target_hall['code']}",
            "fullName": f"Quản lý {target_hall['name']}",
            "lectureHallId": target_hall["id"],
            "rfidCardEpc": epc,
            "status": "active"
        }
        api_request("managers", method="POST", data=new_mgr)

    # Xác thực lại
    try:
        verified = api_request(f"managers/rfid/{epc}")
        v_hall = verified.get("lectureHall", {})
        print("\n" + "=" * 76)
        print("          🔑 CÀI ĐẶT THẺ MASTER KEY CHO KIOSK THÀNH CÔNG!")
        print("=" * 76)
        print(f"📍 Tòa nhà / Kiosk  : [{v_hall.get('code')}] - {v_hall.get('name')}")
        print(f"💳 Mã thẻ RFID      : {epc}")
        print(f"🛠️  Quyền hạn        : Mở Chế độ Quản lý Kiosk (Nhập thiết bị, Xem lịch sử)")
        print(f"🏫 Vị trí áp dụng   : {v_hall.get('location', 'Tại chỗ')}")
        print("=" * 76)
        print("💡 Khi quẹt thẻ này tại Kiosk, hệ thống sẽ chuyển ngay sang Giao diện Quản lý.\n")
    except Exception as e:
        print(f"⚠️ Đã lưu nhưng kiểm tra lại gặp lỗi: {e}")

def clear_key(hall_code: str):
    hall_code = hall_code.strip().upper()
    try:
        halls = get_halls()
        managers = get_managers()
    except Exception as e:
        print(f"❌ Không thể kết nối Backend ({API_URL}): {e}")
        sys.exit(1)

    target_hall = None
    for h in halls:
        if h.get("code", "").upper() == hall_code:
            target_hall = h
            break

    if not target_hall:
        print(f"❌ Không tìm thấy mã tòa nhà: '{hall_code}'")
        sys.exit(1)

    for m in managers:
        hall_id = m.get("lectureHallId") or (m.get("lectureHall") or {}).get("id")
        if hall_id == target_hall["id"]:
            api_request(f"managers/{m['id']}", method="PATCH", data={"rfidCardEpc": None})
            print(f"✅ Đã hủy Master Key của tòa {target_hall['name']} [{target_hall['code']}].")
            return

    print(f"ℹ️ Tòa {target_hall['name']} chưa từng có thẻ Master Key.")

def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-l", "--list", "list"):
        list_keys()
        return

    if args[0] in ("-c", "--clear", "clear"):
        if len(args) < 2:
            print("❌ Vui lòng nhập mã tòa nhà cần hủy thẻ: ./scripts/set_master_key.sh --clear [MÃ_TÒA]")
            sys.exit(1)
        clear_key(args[1])
        return

    epc = args[0]
    hall_code = args[1] if len(args) > 1 else "GDA"
    set_key(epc, hall_code)

if __name__ == "__main__":
    main()
