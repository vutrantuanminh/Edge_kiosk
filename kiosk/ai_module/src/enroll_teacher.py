import cv2
import face_recognition
import numpy as np
import os
import sys
import time

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
KIOSK_ROOT = os.path.dirname(os.path.dirname(CURRENT_DIR))
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from face_engine import FaceEngine
from config import DATA_DIR, RECOGNITION_TOLERANCE

os.makedirs(DATA_DIR, exist_ok=True)

# Cấu hình tham số AI
DEDUP_TOLERANCE = 0.40       # Ngưỡng chống trùng lặp: khoảng cách <= 0.40 mới coi là cùng 1 người
REQUIRED_STABLE_FRAMES = 3   # Số frame liên tiếp thấy mặt ổn định trước khi chụp
MAX_WAIT_TIME = 5.0          # Thời gian tối đa chờ người dùng ổn định khuôn mặt (giây)

def enroll_teacher(teacher_id, teacher_name):
    print("\n===================================")
    print("   ĐĂNG KÝ KHUÔN MẶT GIÁO VIÊN")
    print("===================================")
    print(f"[*] ID: {teacher_id}")
    print(f"[*] Tên: {teacher_name}")
    print("[*] Đang khởi động camera...")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[LỖI] Không thể mở Camera. Vui lòng kiểm tra lại kết nối thiết bị.")
        sys.exit(1)

    # Cố định độ phân giải 640x480 để tối ưu tốc độ xử lý trên Jetson Nano
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    print("[*] Camera đã sẵn sàng! Vui lòng nhìn thẳng vào ống kính...")
    
    stable_count = 0
    best_face_loc = None
    best_frame = None
    start_time = time.time()
    
    # 1. Bắt nét ổn định siêu tốc bằng HOG 320x240 (~30ms/frame)
    while time.time() - start_time < MAX_WAIT_TIME:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.03)
            continue

        # Fast HOG trên ảnh 1/2
        small_frame = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5)
        rgb_small = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
        small_locations = face_recognition.face_locations(rgb_small, number_of_times_to_upsample=0, model="hog")
        
        if len(small_locations) == 1:
            top, right, bottom, left = small_locations[0]
            face_loc = (top * 2, right * 2, bottom * 2, left * 2)
            face_h = face_loc[2] - face_loc[0]
            
            # Đảm bảo khuôn mặt đủ lớn (ít nhất 80px)
            if face_h >= 80:
                stable_count += 1
                best_face_loc = face_loc
                best_frame = frame.copy()
                if stable_count >= REQUIRED_STABLE_FRAMES:
                    print(f"[*] Đã khóa khuôn mặt ổn định ({stable_count} frames). Đang trích xuất đặc trưng AI...")
                    break
        elif len(small_locations) > 1:
            print("[CẢNH BÁO] Có nhiều hơn 1 người trong khung hình! Vui lòng chỉ đứng 1 người.")
            stable_count = 0
            time.sleep(0.2)
        else:
            stable_count = 0
            
        time.sleep(0.03)

    cap.release()

    if best_frame is None or best_face_loc is None:
        print("\n[LỖI] Không thể thu thập đủ mẫu khuôn mặt rõ nét!")
        print("-> Gợi ý: Hãy đứng thẳng trước camera, giữ khoảng cách 0.5m - 0.8m và đảm bảo đủ ánh sáng.")
        sys.exit(1)

    # 2. Trích xuất duy nhất 1 lần trên frame sắc nét nhất (chỉ mất ~0.6s)
    t_enc = time.time()
    rgb_full = cv2.cvtColor(best_frame, cv2.COLOR_BGR2RGB)
    encodings = face_recognition.face_encodings(rgb_full, [best_face_loc], num_jitters=1)
    
    if len(encodings) == 0:
        print("[LỖI] Không thể trích xuất vector đặc trưng. Vui lòng thử lại.")
        sys.exit(1)

    face_encoding = encodings[0].astype(np.float32)
    norm = np.linalg.norm(face_encoding)
    if norm > 0:
        face_encoding = face_encoding / norm
    print(f"[*] Đã hoàn tất trích xuất vector 128D ({time.time() - t_enc:.2f}s).")

    # --- KIỂM TRA CHỐNG ĐĂNG KÝ TRÙNG LẶP (DEDUPLICATION SIÊU TỐC QUA FACEENGINE) ---
    print("[*] Đang đối chiếu với cơ sở dữ liệu để chống gian lận...")
    t_dedup = time.time()
    engine = FaceEngine(data_dir=DATA_DIR)
    engine.load_known_teachers(sync_with_backend=False)
    
    nearest_teacher, min_dist = engine.find_nearest(face_encoding)
    dedup_time = (time.time() - t_dedup) * 1000

    if nearest_teacher is not None:
        reg_code = nearest_teacher.get("employeeCode", "UNKNOWN")
        reg_name = nearest_teacher.get("name", "Unknown")
        print(f"  -> So khớp gần nhất: '{reg_name}' (Mã: {reg_code}): Khoảng cách = {min_dist:.3f} [{dedup_time:.1f}ms] (Ngưỡng trùng <= {DEDUP_TOLERANCE})")

        if min_dist <= DEDUP_TOLERANCE:
            print(f"\n[TỪ CHỐI] 🛑 KHUÔN MẶT NÀY ĐÃ TỒN TẠI TRONG HỆ THỐNG!")
            print(f"-> Khuôn mặt trùng khớp với giáo viên: {reg_name} (Mã: {reg_code}) với khoảng cách {min_dist:.3f}")
            print("-> Hệ thống chặn không cho tạo 2 tài khoản với cùng 1 khuôn mặt.")
            sys.exit(1)
    else:
        print(f"  -> Cơ sở dữ liệu hiện tại chưa có ai. Tiến hành đăng ký bản ghi đầu tiên.")

    print("[*] Khuôn mặt hợp lệ, tiến hành lưu trữ...")

    # 1. Lưu file .npy dự phòng
    file_name = f"{teacher_id}_{teacher_name.replace(' ', '_')}.npy"
    file_path = os.path.join(DATA_DIR, file_name)
    np.save(file_path, face_encoding)

    # 2. Lưu ảnh đại diện .jpg
    if best_frame is not None:
        img_name = f"{teacher_id}_{teacher_name.replace(' ', '_')}.jpg"
        img_path = os.path.join(DATA_DIR, img_name)
        cv2.imwrite(img_path, best_frame)

    # 3. Cập nhật trực tiếp vào cơ sở dữ liệu tập trung teachers_db.npz
    engine.add_or_update_teacher(
        employee_code=teacher_id,
        teacher_name=teacher_name,
        encoding=face_encoding,
        sync_to_disk=True
    )

    print("\n[THÀNH CÔNG] 🎉 Đăng ký khuôn mặt hoàn tất!")
    print(f"-> Đã cập nhật vào cơ sở dữ liệu tập trung: teachers_db.npz (Tổng: {len(engine.known_teachers)} GV)")

    # 4. Đồng bộ đường dẫn embedding lên Backend Database nếu có kết nối
    try:
        from api_client import KioskAPIClient
        client = KioskAPIClient()
        teacher = client.get_teacher_by_code(teacher_id)
        if teacher and "id" in teacher:
            client.session.patch(
                f"{client.base_url}/teachers/{teacher['id']}/embedding",
                json={"embeddingPath": file_path},
                timeout=3.0
            )
            print(f"✅ Đã cập nhật embeddingPath lên Backend Database cho Giáo viên {teacher_id}!")
    except Exception as e:
        print(f"ℹ️ (Không thể cập nhật lên Backend lúc này: {e})")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("\nSử dụng lệnh sau để đăng ký:")
        print("  python3 enroll_teacher.py <Mã_Giáo_Viên> \"<Tên_Giáo_Viên>\"")
        print("Ví dụ:")
        print("  python3 enroll_teacher.py GV001 \"Nguyen Van A\"")
        sys.exit(1)

    enroll_teacher(sys.argv[1], sys.argv[2])
