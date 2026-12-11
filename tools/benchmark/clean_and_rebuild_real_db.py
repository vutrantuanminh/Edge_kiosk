#!/usr/bin/env python3
"""
clean_and_rebuild_real_db.py
Tái tạo file teachers_db.npz hoàn toàn từ các vector 128D THẬT trích xuất từ 1,000 ảnh CelebA.
Đồng bộ chính xác với cơ sở dữ liệu PostgreSQL (chỉ các giáo viên đang ACTIVE trong DB).
Không sinh bất kỳ vector ngẫu nhiên nào.
"""

import os
import sys
import json
import time
import urllib.request
import cv2
import numpy as np
import face_recognition
from multiprocessing import Pool, cpu_count

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATASET_DIR = os.path.join(PROJECT_ROOT, "dataset", "celeba_faces")
DATA_DIR = os.path.join(PROJECT_ROOT, "kiosk", "data", "teachers")


def process_single_image(img_name: str):
    img_path = os.path.join(DATASET_DIR, img_name)
    try:
        frame = cv2.imread(img_path)
        if frame is None:
            return img_name, None
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        locs = face_recognition.face_locations(rgb, number_of_times_to_upsample=0, model="hog")
        if not locs:
            locs = face_recognition.face_locations(rgb, number_of_times_to_upsample=1, model="hog")
        if not locs:
            return img_name, None
        encs = face_recognition.face_encodings(rgb, [locs[0]], num_jitters=1)
        if not encs:
            return img_name, None
        vec = encs[0].astype(np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec /= norm
        return img_name, vec
    except Exception as e:
        return img_name, None


def main():
    print("=" * 70)
    print("TÁI TẠO CƠ SỞ DỮ LIỆU VECTOR THẬT CHO CELEBA VÀ POSTGRESQL")
    print("=" * 70)

    # 1. Lấy danh sách giáo viên active từ Backend REST API
    print("[1/4] Đọc danh sách giáo viên ACTIVE từ Backend REST API...")
    req = urllib.request.urlopen("http://localhost:3000/api/teachers?status=active")
    db_teachers = json.loads(req.read().decode("utf-8"))

    db_by_code = {t["employeeCode"].upper(): t for t in db_teachers if t.get("employeeCode")}
    print(f"      -> Tìm thấy {len(db_by_code)} giáo viên active trong DB.")

    # 2. Trích xuất vector thật từ 1,000 ảnh CelebA
    print("\n[2/4] Trích xuất vector 128D thật từ 1,000 ảnh CelebA...")
    images = sorted([f for f in os.listdir(DATASET_DIR) if f.endswith(".jpg")])
    workers = min(cpu_count(), 10)
    t0 = time.time()
    with Pool(workers) as pool:
        results = pool.map(process_single_image, images)
    elapsed = time.time() - t0
    extracted_map = {name: vec for name, vec in results if vec is not None}
    print(f"      -> Đã trích xuất {len(extracted_map)}/{len(images)} ảnh thành công trong {elapsed:.2f}s.")

    # 3. Ghép nối với DB: celeba_xxxx.jpg -> GVxxxx
    print("\n[3/4] Ghép nối vector thật với giáo viên trong DB...")
    final_teachers = []
    final_encodings = []

    for img_name in images:
        num_str = img_name.replace("celeba_", "").replace(".jpg", "")
        if not num_str.isdigit():
            continue
        code = f"GV{int(num_str):04d}"
        if code in db_by_code:
            vec = extracted_map.get(img_name)
            if vec is not None:
                t = db_by_code[code]
                final_teachers.append({
                    "id": str(t["id"]),
                    "employeeCode": t["employeeCode"],
                    "name": t["name"],
                    "role": t.get("role", "teacher"),
                    "status": t.get("status", "active")
                })
                final_encodings.append(vec)

    enc_matrix = np.array(final_encodings, dtype=np.float32)
    print(f"      -> Khớp được {len(final_teachers)} giáo viên với vector khuôn mặt thật.")

    # 4. Lưu teachers_db.npz
    print("\n[4/4] Lưu file teachers_db.npz...")
    os.makedirs(DATA_DIR, exist_ok=True)
    db_file = os.path.join(DATA_DIR, "teachers_db.npz")
    np.savez_compressed(
        db_file,
        encodings=enc_matrix,
        metadata=json.dumps(final_teachers, ensure_ascii=False)
    )
    db_size = os.path.getsize(db_file) / 1024
    print(f"      -> Ghi thành công: {db_file} ({db_size:.1f} KB, Shape: {enc_matrix.shape})")
    print("=" * 70)
    print("HOÀN TẤT THÀNH CÔNG!")
    print("=" * 70)


if __name__ == "__main__":
    main()
