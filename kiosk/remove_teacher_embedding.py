#!/usr/bin/env python3
"""
remove_teacher_embedding.py
Gỡ bỏ vector khuôn mặt của giáo viên khỏi teachers_db.npz và xóa các file .npy, .jpg liên quan.
Được gọi từ NestJS Backend khi Quản lý xóa giáo viên trên Web Admin.
"""

import sys
import os
import json
import argparse

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
AI_SRC = os.path.join(CURRENT_DIR, "ai_module", "src")
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)
if AI_SRC not in sys.path:
    sys.path.insert(0, AI_SRC)

try:
    from face_engine import FaceEngine
except ImportError as e:
    print(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False))
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Xóa vector giáo viên khỏi Face Engine")
    parser.add_argument("--code", required=True, help="Mã giáo viên cần xóa (VD: GV008)")
    parser.add_argument("--data-dir", default=os.path.join(CURRENT_DIR, "data", "teachers"), help="Thư mục data")
    args = parser.parse_args()

    code = args.code.strip().upper()
    data_dir = os.path.abspath(args.data_dir)

    try:
        engine = FaceEngine(data_dir=data_dir)
        engine.load_known_teachers(sync_with_backend=False)
        removed = engine.remove_teacher(code, sync_to_disk=True)

        # Xóa các file .npy và .jpg trong data_dir mang tên code
        deleted_files = []
        if os.path.exists(data_dir):
            for fname in os.listdir(data_dir):
                if fname.upper().startswith(f"{code}_") or fname.upper().startswith(f"{code}."):
                    fp = os.path.join(data_dir, fname)
                    try:
                        os.remove(fp)
                        deleted_files.append(fname)
                    except Exception:
                        pass

        print(json.dumps({
            "success": True,
            "code": code,
            "removedFromNpz": removed,
            "deletedFiles": deleted_files,
            "remainingTeachers": len(engine.known_teachers)
        }, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()

