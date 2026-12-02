#!/usr/bin/env python3
import os
import sys
import cv2
import numpy as np
import face_recognition

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
KIOSK_ROOT = os.path.dirname(os.path.dirname(CURRENT_DIR))
PROJECT_ROOT = os.path.dirname(KIOSK_ROOT)
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from face_engine import FaceEngine
from config import DATA_DIR

def main():
    print("=" * 60)
    print("KIEM THU DOI SOAT KHUON MAT CELEBA TREN JETSON")
    print("=" * 60)

    engine = FaceEngine(data_dir=DATA_DIR)
    engine.load_known_teachers(sync_with_backend=False)
    print("Tong so giao vien da nap trong RAM:", len(engine.known_teachers))

    # Test 1: Mat that cua ban (GV007)
    gv007_file = os.path.join(DATA_DIR, "GV007_Tuan_Minh.npy")
    if os.path.exists(gv007_file):
        vec007 = np.load(gv007_file).astype(np.float32)
        m007, d007 = engine.match_face(vec007)
        if m007:
            print("[Test 1 - Ban than] Khop: [{}] {} (d={:.4f})".format(
                m007.get("employeeCode"), m007.get("name"), d007
            ))

    # Test 2: Thu 3 anh CelebA bat ky
    celeba_dir = os.path.join(PROJECT_ROOT, "dataset", "celeba_faces")
    test_samples = ["celeba_0005.jpg", "celeba_0150.jpg", "celeba_0780.jpg"]

    for img_name in test_samples:
        img_path = os.path.join(celeba_dir, img_name)
        if not os.path.exists(img_path):
            continue
        frame = cv2.imread(img_path)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        locs = face_recognition.face_locations(rgb, model="hog")
        if len(locs) > 0:
            encs = face_recognition.face_encodings(rgb, locs)
            if len(encs) > 0:
                m_celeb, d_celeb = engine.match_face(encs[0])
                if m_celeb:
                    print("[Test 2 - CelebA] Anh {}: Khop [{}] {} (d={:.4f})".format(
                        img_name, m_celeb.get("employeeCode"), m_celeb.get("name"), d_celeb
                    ))
                else:
                    print("[Test 2 - CelebA] Anh {}: Khong khop".format(img_name))

    print("=" * 60)

if __name__ == "__main__":
    main()

