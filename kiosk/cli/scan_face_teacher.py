#!/usr/bin/env python3
"""
Module quét khuôn mặt giáo viên từ Camera Laptop / Kiosk và trích xuất vector 128D.
Tích hợp kiểm tra chống trùng lặp khuôn mặt (Deduplication).
"""

import sys
import os
import time

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
KIOSK_ROOT = os.path.dirname(CURRENT_DIR)
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)
DATA_DIR = os.path.join(KIOSK_ROOT, "data", "teachers")
os.makedirs(DATA_DIR, exist_ok=True)

try:
    import cv2
    import numpy as np
    import face_recognition
except ImportError as e:
    print(f"[LOI] Thieu thu vien can thiet: {e}", file=sys.stderr)
    sys.exit(2)

DEDUP_TOLERANCE = 0.40      # Khoang cach <= 0.40 la cung 1 nguoi
REQUIRED_STABLE_FRAMES = 3   # So frame on dinh lien tiep truoc khi chup
MAX_WAIT_TIME = 25.0        # Thoi gian cho toi da (giay)


def scan_and_enroll(employee_code, teacher_name, camera_index=0):
    print("--------------------------------------------------------------------------------")
    print(f"[*] Bat dau quet khuon mat cho: {teacher_name} (Ma GV: {employee_code})")
    print(f"[*] Dang mo Camera webcam (index #{camera_index})...")

    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        # Thu thiet bi 1 neu camera 0 khong mo duoc
        cap = cv2.VideoCapture(1)
        if not cap.isOpened():
            print("[LOI] Khong the mo Camera. Vui long kiem tra webcam cua may tinh.", file=sys.stderr)
            return None

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    # Can bang sang 5 frame dau
    for _ in range(5):
        cap.read()
        time.sleep(0.04)

    print("[*] Camera da san sang!")
    print("[*] Vui long nhin thang vao camera (khoang cach 0.5m - 0.8m). Nhan 'q' tren cua so de huy.")

    stable_count = 0
    best_face_loc = None
    best_frame = None
    start_time = time.time()

    show_window = False
    try:
        if "DISPLAY" in os.environ or "WAYLAND_DISPLAY" in os.environ:
            cv2.namedWindow("Quet Khuon Mat Giao Vien", cv2.WINDOW_AUTOSIZE)
            show_window = True
    except Exception:
        show_window = False

    while time.time() - start_time < MAX_WAIT_TIME:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.03)
            continue

        display = frame.copy() if show_window else None

        # Phat hien khuon mat sieu toc bang HOG tren anh 1/2
        small_frame = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5)
        rgb_small = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
        locations = face_recognition.face_locations(rgb_small, number_of_times_to_upsample=0, model="hog")

        if len(locations) == 1:
            top, right, bottom, left = locations[0]
            face_loc = (top * 2, right * 2, bottom * 2, left * 2)
            face_h = face_loc[2] - face_loc[0]

            if face_h >= 80:
                stable_count += 1
                best_face_loc = face_loc
                best_frame = frame.copy()
                print(f"  -> Dang giu net khuon mat ({stable_count}/{REQUIRED_STABLE_FRAMES})...")

                if show_window:
                    t, r, b, l = face_loc
                    cv2.rectangle(display, (l, t), (r, b), (0, 255, 0), 2)
                    cv2.putText(display, f"Giu yen ({stable_count}/{REQUIRED_STABLE_FRAMES})",
                                (l, max(25, t - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

                if stable_count >= REQUIRED_STABLE_FRAMES:
                    print("[*] Da khoa net khuon mat thanh cong!")
                    time.sleep(0.2)
                    break
            else:
                stable_count = 0
                if show_window:
                    cv2.putText(display, "Hay den gan camera hon", (30, 40),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
        elif len(locations) > 1:
            stable_count = 0
            print("  [CANH BAO] Phat hien nhieu hon 1 nguoi, vui long chi dung 1 nguoi...")
            if show_window:
                cv2.putText(display, "Chi duoc 1 nguoi truoc camera", (30, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        else:
            stable_count = 0
            if show_window:
                cv2.putText(display, "Vui long nhin thang vao camera", (30, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        if show_window:
            try:
                cv2.imshow("Quet Khuon Mat Giao Vien", display)
                key = cv2.waitKey(30) & 0xFF
                if key == ord('q') or key == 27:
                    print("[THONG BAO] Nguoi dung da bam 'q' de huy.")
                    break
            except Exception:
                show_window = False

        time.sleep(0.03)

    cap.release()
    if show_window:
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass

    if best_frame is None or best_face_loc is None:
        print("[LOI] Khong the thu thap khuon mat ro net (het thoi gian hoac da huy).", file=sys.stderr)
        return None

    # Trich xuat vector dac trung 128 chieu
    print("[*] Dang trich xuat dac trung vector AI (128 chieu)...")
    t0 = time.time()
    rgb_full = cv2.cvtColor(best_frame, cv2.COLOR_BGR2RGB)
    encodings = face_recognition.face_encodings(rgb_full, [best_face_loc], num_jitters=1)

    if len(encodings) == 0:
        print("[LOI] Khong the trich xuat vector dac trung. Vui long thu lai.", file=sys.stderr)
        return None

    face_encoding = encodings[0]
    norm = np.linalg.norm(face_encoding)
    if norm > 0:
        face_encoding = face_encoding / norm
    print(f"[*] Da hoan tat trich xuat vector ({time.time() - t0:.2f}s).")

    # Kiem tra chong trung lap voi cac giao vien da co bang FaceEngine
    print("[*] Kiem tra chong trung lap khuon mat voi du lieu he thong...")
    try:
        from ai.face_engine import FaceEngine
        engine = FaceEngine(data_dir=DATA_DIR)
        engine.load_known_teachers(sync_with_backend=False)
        nearest, dist = engine.find_nearest(face_encoding)
        if nearest is not None and nearest.get("employeeCode", "").upper() != employee_code.upper():
            if dist <= DEDUP_TOLERANCE:
                other_name = nearest.get("name", "Unknown")
                other_code = nearest.get("employeeCode", "UNKNOWN")
                print(f"\n[TU CHOI] KHUON MAT NAY DA TON TAI TRONG HE THONG!", file=sys.stderr)
                print(f"-> Khuon mat trung khop voi: {other_name} (Ma GV: {other_code}) - Khoang cach: {dist:.3f}", file=sys.stderr)
                print("-> He thong tu choi dang ky trung khuon mat cho 2 giao vien khac nhau.", file=sys.stderr)
                return None
    except Exception as e:
        print(f"[CANH BAO] Kiem tra trung lap gap loi nhe: {e}")

    # Luu file anh va file vector
    name_clean = teacher_name.replace(" ", "_")
    npy_file = f"{employee_code}_{name_clean}.npy"
    jpg_file = f"{employee_code}_{name_clean}.jpg"
    npy_path = os.path.join(DATA_DIR, npy_file)
    jpg_path = os.path.join(DATA_DIR, jpg_file)

    np.save(npy_path, face_encoding)
    cv2.imwrite(jpg_path, best_frame)

    # Dong bo vao teachers_db.npz
    try:
        from ai.face_engine import FaceEngine
        engine = FaceEngine(data_dir=DATA_DIR)
        engine.load_known_teachers(sync_with_backend=False)
        engine.add_or_update_teacher(
            employee_code=employee_code,
            teacher_name=teacher_name,
            encoding=face_encoding,
            sync_to_disk=True
        )
    except Exception as e:
        print(f"[CANH BAO] Cap nhat vao teachers_db.npz gap loi: {e}")

    print(f"[THANH CONG] Da luu vector khuon mat: {npy_file}")
    print(f"[THANH CONG] Da luu anh chan dung:    {jpg_file}")
    print(f"[THANH CONG] Da cap nhat co so du lieu tap trung teachers_db.npz")
    print("--------------------------------------------------------------------------------")

    return npy_path


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Cach dung: python3 scan_face_teacher.py <MA_GV> \"<HO_TEN>\" [CAMERA_INDEX]")
        sys.exit(1)

    emp_code = sys.argv[1].strip().upper()
    t_name = sys.argv[2].strip()
    c_idx = int(sys.argv[3]) if len(sys.argv) > 3 else 0

    res = scan_and_enroll(emp_code, t_name, camera_index=c_idx)
    if res:
        print(f"EMBEDDING_PATH={res}")
        sys.exit(0)
    else:
        sys.exit(1)
