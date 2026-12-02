#!/usr/bin/env python3
"""
enroll_from_image.py
Trích xuất vector 128D từ ảnh chụp (hoặc upload), kiểm tra chống trùng lặp khuôn mặt (Deduplication),
lưu file .npy, .jpg và đồng bộ vào teachers_db.npz.
Được gọi từ NestJS Backend khi người dùng thêm giáo viên từ Web Admin.
"""

import sys
import os
import json
import argparse
import time
from typing import Optional

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
AI_SRC = os.path.join(CURRENT_DIR, "ai_module", "src")
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)
if AI_SRC not in sys.path:
    sys.path.insert(0, AI_SRC)

try:
    import cv2
    import numpy as np
    import face_recognition
    from face_engine import FaceEngine
    from config import FACE_DEDUP_TOLERANCE
except ImportError as e:
    print(json.dumps({"success": False, "error": f"Thiếu thư viện Python cần thiết: {e}"}, ensure_ascii=False))
    sys.exit(0)

# Ngưỡng chống trùng lặp khuôn mặt:
# Với N=1000 người, khoảng cách giữa 2 người khác nhau là ~0.35-0.45.
# Chỉ khi d <= 0.25 mới xem là CÙNG 1 NGƯỜI (tránh chặn nhầm người thật khi đăng ký).
DEDUP_TOLERANCE = FACE_DEDUP_TOLERANCE


def process_enrollment(code: str, name: str, image_path: str, data_dir: str, teacher_id: Optional[str] = None):
    code = code.strip().upper()
    name = name.strip()

    if not os.path.exists(image_path):
        return {"success": False, "error": f"Không tìm thấy file ảnh tại đường dẫn: {image_path}"}

    frame = cv2.imread(image_path)
    if frame is None:
        return {"success": False, "error": "Định dạng ảnh không hợp lệ hoặc dữ liệu ảnh bị lỗi."}

    # Kiểm tra nếu ảnh quá tối (ví dụ webcam vừa bật chưa kịp phơi sáng)
    if np.mean(frame) < 12:
        return {
            "success": False,
            "error": "Ảnh chụp quá tối (camera chưa kịp phơi sáng). Vui lòng đợi 1 giây rồi bấm chụp lại."
        }

    # Giới hạn kích thước tối đa 1280px để tăng tốc xử lý
    h, w = frame.shape[:2]
    if max(h, w) > 1280:
        scale = 1280.0 / max(h, w)
        frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    # 1. Phát hiện khuôn mặt bằng HOG
    locs = face_recognition.face_locations(rgb, number_of_times_to_upsample=0, model="hog")
    if len(locs) == 0:
        # Thử upsample 1 lần nếu khuôn mặt nhỏ hoặc xa
        locs = face_recognition.face_locations(rgb, number_of_times_to_upsample=1, model="hog")

    if len(locs) == 0:
        return {
            "success": False,
            "error": "Không phát hiện khuôn mặt nào trong ảnh! Vui lòng nhìn thẳng vào ống kính và đảm bảo đủ ánh sáng."
        }

    if len(locs) > 1:
        return {
            "success": False,
            "error": f"Phát hiện {len(locs)} khuôn mặt trong khung hình! Yêu cầu chỉ có duy nhất 1 người khi đăng ký."
        }

    face_loc = locs[0]
    top, right, bottom, left = face_loc
    face_h = bottom - top
    if face_h < 35:
        return {
            "success": False,
            "error": "Khuôn mặt quá nhỏ hoặc ở quá xa camera. Vui lòng tiến lại gần ống kính hơn."
        }

    # 2. Trích xuất vector đặc trưng 128 chiều
    encodings = face_recognition.face_encodings(rgb, [face_loc], num_jitters=1)
    if len(encodings) == 0:
        return {
            "success": False,
            "error": "Không thể trích xuất vector đặc trưng khuôn mặt từ ảnh. Vui lòng thử lại với góc nhìn rõ hơn."
        }

    face_encoding = encodings[0].astype(np.float32)
    norm = np.linalg.norm(face_encoding)
    if norm > 0:
        face_encoding = face_encoding / norm

    # 3. Kiểm tra chống trùng lặp khuôn mặt (Deduplication)
    os.makedirs(data_dir, exist_ok=True)
    engine = FaceEngine(data_dir=data_dir)
    engine.load_known_teachers(sync_with_backend=True)
    # Đồng bộ với Backend để loại bỏ bất kỳ giáo viên nào đã bị xóa trước đó
    engine.sync_with_backend()

    # Kiểm tra trùng lặp ưu tiên trên giảng viên thật (ngưỡng DEDUP_TOLERANCE = 0.36);
    # với ảnh demo CelebA chỉ chặn nếu trùng gần như tuyệt đối (<= 0.25)
    min_dist = 1.0
    if engine.encodings_matrix is not None and len(engine.encodings_matrix) > 0:
        dists = np.linalg.norm(engine.encodings_matrix - face_encoding, axis=1)
        for idx, t in enumerate(engine.known_teachers):
            other_code = t.get("employeeCode", "UNKNOWN").upper()
            if other_code == code:
                continue
            dist = float(dists[idx])
            if dist < min_dist:
                min_dist = dist
            is_demo = "(celeba" in t.get("name", "").lower()
            limit = 0.25 if is_demo else DEDUP_TOLERANCE
            if dist <= limit:
                other_name = t.get("name", "Chưa rõ")
                return {
                    "success": False,
                    "error": f"Khuôn mặt này đã tồn tại trong hệ thống! Trùng khớp với Giáo viên: '{other_name}' (Mã: {other_code}) với khoảng cách {dist:.3f}. Hệ thống từ chối đăng ký trùng mặt cho 2 giáo viên khác nhau."
                }

    # 4. Lưu file .npy và ảnh chân dung .jpg
    name_clean = name.replace(" ", "_")
    npy_file = f"{code}_{name_clean}.npy"
    jpg_file = f"{code}_{name_clean}.jpg"
    npy_path = os.path.join(data_dir, npy_file)
    jpg_path = os.path.join(data_dir, jpg_file)

    np.save(npy_path, face_encoding)
    cv2.imwrite(jpg_path, frame)

    # 5. Cập nhật vào cơ sở dữ liệu tập trung teachers_db.npz
    engine.add_or_update_teacher(
        employee_code=code,
        teacher_name=name,
        encoding=face_encoding,
        teacher_id=teacher_id,
        sync_to_disk=True
    )

    return {
        "success": True,
        "embeddingPath": os.path.abspath(npy_path),
        "imagePath": os.path.abspath(jpg_path),
        "employeeCode": code,
        "name": name,
        "teacherId": teacher_id or (engine.known_teachers[-1].get("id") if engine.known_teachers else None),
        "distanceToNearest": float(min_dist),
    }


def main():
    parser = argparse.ArgumentParser(description="Đăng ký khuôn mặt từ file ảnh")
    parser.add_argument("--code", required=True, help="Mã giáo viên (VD: GV008)")
    parser.add_argument("--name", required=True, help="Họ và tên giáo viên")
    parser.add_argument("--image", required=True, help="Đường dẫn file ảnh đầu vào")
    parser.add_argument("--id", default=None, help="UUID giáo viên từ PostgreSQL")
    parser.add_argument("--data-dir", default=os.path.join(CURRENT_DIR, "data", "teachers"), help="Thư mục lưu data")
    args = parser.parse_args()

    # Chuyển hướng log print() trong quá trình xử lý sang stderr để stdout luôn là JSON thuần
    real_stdout = sys.stdout
    sys.stdout = sys.stderr
    try:
        result = process_enrollment(args.code, args.name, args.image, args.data_dir, teacher_id=args.id)
    except Exception as e:
        result = {"success": False, "error": f"Lỗi ngoại lệ khi xử lý ảnh AI: {str(e)}"}
    finally:
        sys.stdout = real_stdout

    # Luôn xuất ra JSON và thoát mã 0 để Node.js đọc stdout sạch
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
