#!/usr/bin/env python3
"""
Module quét thẻ RFID cho thiết bị mới.
Hỗ trợ:
  1. Đọc trực tiếp từ phần cứng PN532 (I2C trên Jetson Nano nếu có)
  2. Chế độ mô phỏng / tương tác nhập thẻ trên Laptop khi không có Jetson
  3. Tự động kiểm tra trùng lặp mã EPC với Backend trước khi xác nhận
"""

import sys
import os
import time
import argparse
import random
import string
import subprocess
import urllib.request
import urllib.error
import json

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
KIOSK_ROOT = os.path.dirname(CURRENT_DIR)
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

try:
    from core.config import BACKEND_URL, DEMO_TAGS, RFID_C_BINARY, IS_JETSON
except ImportError:
    BACKEND_URL = os.environ.get("KIOSK_BACKEND_URL", "http://localhost:3000/api")
    DEMO_TAGS = {}
    RFID_C_BINARY = os.path.join(KIOSK_ROOT, "iot", "bin", "rfid_reader_c")
    IS_JETSON = os.path.exists("/etc/nv_tegra_release")


def check_epc_exists(api_url: str, epc: str):
    """Kiểm tra xem mã EPC đã được gán cho thiết bị nào chưa."""
    try:
        url = f"{api_url.rstrip('/')}/equipments/epc/{urllib.request.quote(epc)}"
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            if resp.status == 200:
                data = resp.read().decode("utf-8")
                return json.loads(data)
        return None
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        return None
    except Exception:
        return None


def generate_unique_epc(api_url: str, eq_type: str = "") -> str:
    """Tự động sinh mã EPC hợp lệ chưa tồn tại trên hệ thống."""
    prefix = "EPC"
    if eq_type:
        clean_type = "".join(c for c in eq_type.upper() if c.isalnum())
        if clean_type:
            prefix = f"EPC-{clean_type[:6]}"

    for _ in range(50):
        rand_code = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
        candidate = f"{prefix}-{rand_code}"
        if not check_epc_exists(api_url, candidate):
            return candidate

    # Fallback timestamp
    return f"{prefix}-{int(time.time()) % 100000:05d}"


def read_from_pn532_hardware(timeout_sec: float = 30.0):
    """Đọc thẻ từ phần cứng PN532 thông qua binary C hoặc I2C."""
    if not (os.path.exists("/dev/i2c-1") and os.path.exists(RFID_C_BINARY) and os.access(RFID_C_BINARY, os.X_OK)):
        return None

    print("[*] Dang cho quet the RFID tren phan cung PN532...")
    print(f"[*] Dua the / tag RFID vao vung doc (thoi gian cho: {int(timeout_sec)} giay)...")

    proc = None
    try:
        proc = subprocess.Popen(
            [RFID_C_BINARY],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            bufsize=1
        )
        start_time = time.time()
        while time.time() - start_time < timeout_sec:
            if proc.poll() is not None:
                # Nếu process thoát (ví dụ lỗi mở thiết bị I2C), dừng lại ngay
                break
            line = proc.stdout.readline()
            if not line:
                time.sleep(0.05)
                continue
            if "UID: [" in line:
                start = line.find("UID: [") + 6
                end = line.find("]", start)
                if start != -1 and end != -1:
                    uid = line[start:end].strip().upper()
                    return uid

        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=1.0)
    except Exception:
        if proc and proc.poll() is None:
            proc.kill()
    return None


def interactive_rfid_scan(api_url: str, eq_name: str, eq_type: str) -> str:
    """Giao diện dòng lệnh đọc thẻ RFID trên Jetson hoặc mô phỏng trên laptop."""
    print("--------------------------------------------------------------------------------")
    print(f"[*] CHE DO QUET THE RFID CHO THIET BI: {eq_name} (Loai: {eq_type or 'Chung'})")
    print("--------------------------------------------------------------------------------")

    # Kiểm tra xem có phần cứng I2C thật không
    has_hw = (IS_JETSON or os.environ.get("FORCE_HW_RFID") == "1") and os.path.exists("/dev/i2c-1") and os.path.exists(RFID_C_BINARY)
    if has_hw:
        print("[*] Phat hien phan cung Jetson & PN532 I2C. Dang thu doc tu dau doc...")
        hw_tag = read_from_pn532_hardware(timeout_sec=15.0)
        if hw_tag:
            print(f"[+] Doc thanh cong ma the tu PN532: [{hw_tag}]")
            return hw_tag

    print("[THONG BAO] Khong phat hien phan cung Jetson PN532 (Dang chay tren Laptop / Che do test).")
    print("Vui long chon phuong thuc nhap ma the RFID:")
    print("  [1] Tu dong tao ma the moi (ngau nhien theo loai thiet bi)")
    print("  [2] Nhap ma the RFID thu cong (vi du: 04:A1:B2:C3 hoac EPC-MIC-001)")
    print("  [3] Chon tu danh sach the mau san co (Demo Tags)")
    print("  [0] Huy bo")
    print("--------------------------------------------------------------------------------")


    while True:
        try:
            choice = input("Nhap lua chon [1/2/3/0] (Mac dinh [1]): ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n[HUY] Nguoi dung huy thao tac quet the.")
            sys.exit(1)

        if choice == "" or choice == "1":
            generated = generate_unique_epc(api_url, eq_type)
            print(f"[+] Da tao ma the RFID hop le: [{generated}]")
            return generated

        elif choice == "2":
            while True:
                try:
                    manual_epc = input("Nhap ma thẻ RFID (hoac 'b' de quay lai): ").strip()
                except (KeyboardInterrupt, EOFError):
                    print("\n[HUY] Nguoi dung huy thao tac.")
                    sys.exit(1)

                if manual_epc.lower() == 'b':
                    break
                if not manual_epc:
                    print("[LOI] Ma the khong duoc de trong. Vui long nhap lai.")
                    continue

                existing = check_epc_exists(api_url, manual_epc)
                if existing:
                    print(f"[LOI] Ma the [{manual_epc}] da duoc su dung cho: '{existing.get('name')}' (ID: {existing.get('id')}).")
                    print("Vui long nhap ma the khac.")
                    continue

                return manual_epc

        elif choice == "3":
            print("\nDanh sach the RFID mau:")
            # Lấy các thẻ demo từ backend để xem thẻ nào chưa dùng
            valid_demo = []
            demo_items = list(DEMO_TAGS.items()) if DEMO_TAGS else [
                ("1", {"epc": "EPC-MICRO-004", "name": "Micro #4"}),
                ("2", {"epc": "EPC-HDMI-003", "name": "HDMI Cable #3"}),
                ("3", {"epc": "EPC-REMOTE-003", "name": "Remote #3"}),
                ("4", {"epc": "EPC-ADAPTER-002", "name": "Adapter #2"}),
                ("5", {"epc": "EPC-POINTER-001", "name": "But Trinh Chieu #1"}),
            ]

            for idx, item in demo_items:
                epc = item.get("epc")
                existing = check_epc_exists(api_url, epc)
                status_str = f"Da dung boi '{existing.get('name')}'" if existing else "San sang (Chua su dung)"
                print(f"  [{idx}] {epc:<18} - {item.get('name', '')} [{status_str}]")
                if not existing:
                    valid_demo.append(idx)

            if not valid_demo:
                print("  [!] Tat ca the mau da duoc su dung. Xin vui long chon [1] hoac [2].")
                continue

            try:
                pick = input(f"Chon the [{'/'.join(valid_demo)}] (hoac 'b' de quay lai): ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\n[HUY] Nguoi dung huy thao tac.")
                sys.exit(1)

            if pick.lower() == 'b':
                continue

            matched = next((item.get("epc") for idx, item in demo_items if idx == pick), None)
            if matched:
                if not check_epc_exists(api_url, matched):
                    return matched
                else:
                    print(f"[LOI] The {matched} da duoc su dung. Vui long chon the khac.")
            else:
                print("[LOI] Lua chon khong hop le.")

        elif choice == "0":
            print("[HUY] Da huy bo quet the RFID.")
            sys.exit(1)
        else:
            print("[LOI] Lua chon khong hop le. Vui long nhap 1, 2, 3 hoac 0.")


def main():
    parser = argparse.ArgumentParser(description="Quet the RFID cho thiet bi moi")
    parser.add_argument("--name", default="", help="Ten thiet bi")
    parser.add_argument("--type", default="", help="Loai thiet bi (Microphone, HDMI, Remote...)")
    parser.add_argument("--api-url", default=BACKEND_URL, help="URL Backend API")
    parser.add_argument("--auto", action="store_true", help="Tu dong tao ma the khong can hoi")
    parser.add_argument("--epc", default="", help="Ma the chi dinh truc tiep")
    args = parser.parse_args()

    api_url = args.api_url.rstrip("/")

    # Nếu chỉ định trực tiếp mã EPC
    if args.epc:
        epc = args.epc.strip()
        existing = check_epc_exists(api_url, epc)
        if existing:
            print(f"[LOI] Ma the [{epc}] da ton tai tren he thong (Thiet bi: '{existing.get('name')}').", file=sys.stderr)
            sys.exit(2)
        print(f"[THANH CONG] The hop le: {epc}")
        print(f"RFID_EPC={epc}")
        sys.exit(0)

    # Nếu chọn tự động
    if args.auto:
        epc = generate_unique_epc(api_url, args.type)
        print(f"[THANH CONG] Tu dong tao ma the: {epc}")
        print(f"RFID_EPC={epc}")
        sys.exit(0)

    # Chế độ quét tương tác
    scanned_epc = interactive_rfid_scan(api_url, args.name, args.type)
    if not scanned_epc:
        print("[LOI] Khong lay duoc ma the RFID hop le.", file=sys.stderr)
        sys.exit(1)

    # Kiểm tra lần cuối với backend
    existing = check_epc_exists(api_url, scanned_epc)
    if existing:
        print(f"[LOI] Ma the [{scanned_epc}] da ton tai tren he thong!", file=sys.stderr)
        sys.exit(2)

    print(f"\n[THANH CONG] Quet the RFID thanh cong: [{scanned_epc}]")
    print(f"RFID_EPC={scanned_epc}")
    sys.exit(0)


if __name__ == "__main__":
    main()
