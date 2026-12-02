"""
Face Recognition Engine tối ưu hóa cho Kiosk & Jetson Nano.
Quản lý vector đặc trưng 128D dạng ma trận NumPy tập trung (teachers_db.npz).
Hỗ trợ quy mô 1:1000 đến 1:2000 với thời gian truy xuất < 0.1 giây trong RAM.
"""

import os
import sys
import time
import json
import threading
import numpy as np
from typing import Optional, List, Dict, Any, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
KIOSK_ROOT = os.path.dirname(os.path.dirname(CURRENT_DIR))
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from config import DATA_DIR, RECOGNITION_TOLERANCE
from api_client import KioskAPIClient


class FaceEngine:
    def __init__(self, api_client: Optional[KioskAPIClient] = None, data_dir: str = DATA_DIR):
        self.api_client = api_client or KioskAPIClient()
        self.data_dir = data_dir
        self.db_file = os.path.join(self.data_dir, "teachers_db.npz")
        
        # Ma trận vector trong RAM: Shape (N, 128), float32, đã chuẩn hóa L2
        self.encodings_matrix: Optional[np.ndarray] = None
        # Danh sách metadata giáo viên tương ứng index của từng hàng trong ma trận
        self.known_teachers: List[Dict[str, Any]] = []
        self.is_loaded = False
        self.last_db_mtime: float = 0.0
        self._lock = threading.RLock()

    @property
    def known_encodings(self) -> List[np.ndarray]:
        """Tương thích ngược cho các module cũ cần danh sách vector."""
        if self.encodings_matrix is not None and len(self.encodings_matrix) > 0:
            return [self.encodings_matrix[i] for i in range(len(self.encodings_matrix))]
        return []

    def remove_teacher(self, employee_code: str, sync_to_disk: bool = True) -> bool:
        """
        Xóa một giáo viên khỏi RAM và file teachers_db.npz.
        Đồng thời xóa các file .npy, .jpg liên quan trong data_dir.
        """
        target_code = employee_code.strip().upper()
        found_idx = -1
        for i, t in enumerate(self.known_teachers):
            if t.get("employeeCode", "").upper() == target_code:
                found_idx = i
                break

        # Xóa các file vật lý trên đĩa
        if os.path.exists(self.data_dir):
            for fname in os.listdir(self.data_dir):
                if fname.upper().startswith(f"{target_code}_") or fname.upper().startswith(f"{target_code}."):
                    try:
                        os.remove(os.path.join(self.data_dir, fname))
                    except Exception:
                        pass

        if found_idx < 0:
            return False

        self.known_teachers.pop(found_idx)
        if self.encodings_matrix is not None and len(self.encodings_matrix) > 0:
            if len(self.known_teachers) == 0:
                self.encodings_matrix = np.empty((0, 128), dtype=np.float32)
            else:
                self.encodings_matrix = np.delete(self.encodings_matrix, found_idx, axis=0)

        if sync_to_disk:
            self._save_to_npz()
        return True

    def sync_with_backend(self) -> bool:
        """
        Đồng bộ trực tiếp với Backend PostgreSQL qua REST API.
        - Xóa khỏi RAM và file cache tất cả các giáo viên không còn tồn tại hoặc đã bị xóa/inactive.
        - Đảm bảo Kiosk luôn phản ánh chính xác 100% dữ liệu từ Web Admin.
        """
        if not self.is_loaded:
            self.load_known_teachers(sync_with_backend=False)

        try:
            if not self.api_client.check_health():
                return False

            db_teachers = self.api_client.get_teachers(status="active")
            if db_teachers is None:
                return False

            db_by_code = {t.get("employeeCode", "").upper(): t for t in db_teachers if t.get("employeeCode")}
            current_codes = {t.get("employeeCode", "").upper() for t in self.known_teachers}
            valid_db_codes = set(db_by_code.keys())

            removed_codes = current_codes - valid_db_codes
            has_changes = False

            # 1. Gỡ bỏ giáo viên đã bị xóa trên Web Admin
            if removed_codes:
                print(f"🗑️ [FaceEngine] Phát hiện {len(removed_codes)} giáo viên đã bị xóa trên Web Admin: {removed_codes}. Đang loại bỏ khỏi Kiosk...")
                for code in removed_codes:
                    self.remove_teacher(code, sync_to_disk=False)
                has_changes = True

            # 2. Cập nhật ID thật từ database cho các giáo viên nếu ID cũ bị lệch
            for i, t in enumerate(self.known_teachers):
                code = t.get("employeeCode", "").upper()
                if code in db_by_code:
                    real_id = db_by_code[code].get("id")
                    if real_id and t.get("id") != real_id:
                        t["id"] = real_id
                        has_changes = True

            if has_changes:
                self._save_to_npz()
                print(f"✅ [FaceEngine] Đã đồng bộ xong với Backend. Hiện còn {len(self.known_teachers)} giáo viên hoạt động.")
                return True

            return False
        except Exception as e:
            print(f"⚠️ [FaceEngine] Lỗi đồng bộ với Backend: {e}")
            return False

    def check_and_reload_if_updated(self) -> bool:
        """
        Kiểm tra thay đổi cơ sở dữ liệu khuôn mặt:
        1. Kiểm tra với Server Backend: Nếu có vector mới hơn hoặc vừa có giáo viên đăng ký/xóa từ Web Admin,
           tự động tải file teachers_db.npz mới về Kiosk và hot-reload vào RAM (< 0.05s).
        2. Kiểm tra thời gian chỉnh sửa (mtime) của file teachers_db.npz cục bộ.
        """
        # 1. Kiểm tra tự động với Server mỗi 5 giây
        now = time.time()
        if now - getattr(self, "_last_server_check", 0) > 5.0:
            self._last_server_check = now
            try:
                info = self.api_client.get_face_db_info()
                if info and info.get("exists"):
                    server_mtime = info.get("mtime", 0)
                    server_size = info.get("size", 0)
                    local_mtime = (os.path.getmtime(self.db_file) * 1000) if os.path.exists(self.db_file) else 0
                    local_size = os.path.getsize(self.db_file) if os.path.exists(self.db_file) else 0
                    if server_mtime > local_mtime + 500 or (server_size > 0 and server_size != local_size):
                        print(f"📥 [FaceEngine] Phát hiện cơ sở dữ liệu khuôn mặt mới từ Server! Đang đồng bộ về Kiosk...")
                        if self.api_client.download_face_db(self.db_file):
                            res = self.load_known_teachers(sync_with_backend=False, force_reload=True, merge_local_npy=False)
                            print(f"✅ [FaceEngine] Đã nạp thành công {len(self.known_teachers)} giáo viên vào RAM Kiosk!")
                            return res
            except Exception as e:
                pass

        # 2. Kiểm tra file cache mtime cục bộ
        if os.path.exists(self.db_file):
            try:
                current_mtime = os.path.getmtime(self.db_file)
                if current_mtime > self.last_db_mtime:
                    res = self.load_known_teachers(sync_with_backend=False, force_reload=True)
                    return res
            except Exception:
                pass

        return False

    def load_known_teachers(self, sync_with_backend: bool = True, force_reload: bool = False, merge_local_npy: bool = True) -> bool:
        """
        Nạp toàn bộ vector khuôn mặt vào RAM.
        Ưu tiên đọc file gộp teachers_db.npz (< 0.05s).
        Nếu file chưa tồn tại hoặc force_reload=True, tự động tổng hợp từ các file .npy và backend.
        """
        with self._lock:
            if self.is_loaded and not force_reload:
                return True

            os.makedirs(self.data_dir, exist_ok=True)
            t0 = time.time()

            # 1. Kiểm tra xem file gộp teachers_db.npz đã có chưa
            if os.path.exists(self.db_file):
                try:
                    data = np.load(self.db_file, allow_pickle=True)
                    raw_matrix = data["encodings"]
                    raw_meta = str(data["metadata"])
                    teachers = json.loads(raw_meta)

                    if len(raw_matrix) == len(teachers) and len(raw_matrix) > 0:
                        self.encodings_matrix = raw_matrix.astype(np.float32)
                        self.known_teachers = teachers
                        self.is_loaded = True
                        self.last_db_mtime = os.path.getmtime(self.db_file)
                        if merge_local_npy and not sync_with_backend:
                            self._check_and_merge_new_npy_files()
                        elif sync_with_backend:
                            self.sync_with_backend()
                        return True
                    else:
                        print("⚠️ [FaceEngine] File cache .npz rỗng hoặc không khớp, tiến hành tái tạo...")
                except Exception as e:
                    print(f"⚠️ [FaceEngine] Lỗi đọc {self.db_file}: {e}. Tiến hành tái tạo cơ sở dữ liệu...")

            # 2. Nếu chưa có hoặc hỏng, tiến hành tái tạo toàn bộ (rebuild)
            return self.rebuild_database(sync_with_backend=sync_with_backend)

    def _check_and_merge_new_npy_files(self):
        """Kiểm tra nếu có file .npy mới sinh ra chưa được gộp vào .npz thì bổ sung ngay."""
        try:
            npy_files = [f for f in os.listdir(self.data_dir) if f.endswith(".npy") and not f.startswith(".")]
            existing_codes = {t.get("employeeCode", "").upper() for t in self.known_teachers}
            new_files = [f for f in npy_files if f.split("_")[0].replace(".npy", "").upper() not in existing_codes]

            if new_files:
                for f in new_files:
                    code = f.split("_")[0].replace(".npy", "").upper()
                    raw_name = f.replace(".npy", "").split("_", 1)[1].replace("_", " ") if "_" in f else code
                    fpath = os.path.join(self.data_dir, f)
                    try:
                        emb = np.load(fpath).astype(np.float32)
                        self.add_or_update_teacher(
                            employee_code=code,
                            teacher_name=raw_name,
                            encoding=emb,
                            sync_to_disk=False
                        )
                    except Exception:
                        pass

                # Lưu cập nhật một lần duy nhất
                self._save_to_npz()
        except Exception:
            pass

    def rebuild_database(self, sync_with_backend: bool = True) -> bool:
        """
        Quét toàn bộ Backend và các file .npy trong DATA_DIR,
        chuẩn hóa vector và xuất ra file gộp teachers_db.npz duy nhất.
        """
        enc_list: List[np.ndarray] = []
        teacher_list: List[Dict[str, Any]] = []

        # 1. Thử lấy danh sách giáo viên từ Backend nếu có kết nối
        db_teachers_by_code: Dict[str, Dict[str, Any]] = {}
        if sync_with_backend:
            if self.api_client.check_health():
                try:
                    teachers = self.api_client.get_teachers()
                    for t in teachers:
                        code = t.get("employeeCode", "").upper()
                        if code:
                            db_teachers_by_code[code] = t
                except Exception:
                    pass

        # 2. Xử lý các giáo viên từ Backend
        for code, t in db_teachers_by_code.items():
            name_clean = t.get("name", "").replace(" ", "_")
            emb_file = t.get("embeddingPath")
            if not emb_file or not os.path.exists(emb_file):
                standard_file = os.path.join(self.data_dir, f"{code}_{name_clean}.npy")
                fallback_file = os.path.join(self.data_dir, f"{code}.npy")
                if os.path.exists(standard_file):
                    emb_file = standard_file
                elif os.path.exists(fallback_file):
                    emb_file = fallback_file
                else:
                    # Không có file vector thật -> bỏ qua, không sinh vector ngẫu nhiên
                    continue

            try:
                emb = np.load(emb_file).astype(np.float32)
                norm = np.linalg.norm(emb)
                if norm > 0:
                    emb = emb / norm
                enc_list.append(emb)
                teacher_list.append(t)
            except Exception as e:
                print(f"❌ [FaceEngine] Lỗi đọc vector {emb_file}: {e}")

        # 3. Quét thêm các file .npy còn lại trong DATA_DIR
        # Chỉ nạp fallback nếu Backend hoàn toàn không có kết nối
        if not db_teachers_by_code:
            loaded_codes = {t.get("employeeCode", "").upper() for t in teacher_list}
            npy_files = [f for f in os.listdir(self.data_dir) if f.endswith(".npy") and not f.startswith(".")]
            for filename in npy_files:
                code = filename.split("_")[0].replace(".npy", "").upper()
                if code not in loaded_codes:
                    file_path = os.path.join(self.data_dir, filename)
                    try:
                        emb = np.load(file_path).astype(np.float32)
                        norm = np.linalg.norm(emb)
                        if norm > 0:
                            emb = emb / norm
                        raw_name = filename.replace(".npy", "").split("_", 1)[1].replace("_", " ") if "_" in filename else code
                        fallback_teacher = {
                            "id": f"local-{code}",
                            "employeeCode": code,
                            "name": raw_name,
                            "role": "teacher",
                            "status": "active"
                        }
                        enc_list.append(emb)
                        teacher_list.append(fallback_teacher)
                        loaded_codes.add(code)
                    except Exception as e:
                        print(f"❌ [FaceEngine] Lỗi đọc file phụ {filename}: {e}")
        else:
            # Nếu có kết nối Backend, dọn sạch mọi file .npy mồ côi không có trên DB
            valid_codes = set(db_teachers_by_code.keys())
            npy_files = [f for f in os.listdir(self.data_dir) if f.endswith(".npy") and not f.startswith(".")]
            for filename in npy_files:
                code = filename.split("_")[0].replace(".npy", "").upper()
                if code not in valid_codes:
                    try:
                        os.remove(os.path.join(self.data_dir, filename))
                        jpg_file = os.path.join(self.data_dir, filename.replace(".npy", ".jpg"))
                        if os.path.exists(jpg_file):
                            os.remove(jpg_file)
                    except Exception:
                        pass

        # 4. Lưu lại thành ma trận NumPy
        if len(enc_list) > 0:
            self.encodings_matrix = np.array(enc_list, dtype=np.float32)
        else:
            self.encodings_matrix = np.empty((0, 128), dtype=np.float32)

        self.known_teachers = teacher_list
        self._save_to_npz()
        self.is_loaded = True
        return True

    def _save_to_npz(self):
        """Lưu ma trận và metadata hiện tại ra file npz nén."""
        try:
            if self.encodings_matrix is not None:
                meta_json = json.dumps(self.known_teachers, ensure_ascii=False)
                np.savez_compressed(
                    self.db_file,
                    encodings=self.encodings_matrix,
                    metadata=meta_json
                )
                if os.path.exists(self.db_file):
                    self.last_db_mtime = os.path.getmtime(self.db_file)
        except Exception as e:
            print(f"❌ [FaceEngine] Lỗi lưu {self.db_file}: {e}")

    def add_or_update_teacher(self, employee_code: str, teacher_name: str,
                              encoding: np.ndarray, teacher_id: Optional[str] = None,
                              sync_to_disk: bool = True):
        """
        Thêm hoặc cập nhật một giáo viên trực tiếp vào RAM và cập nhật file .npz.
        Tránh phải nạp lại toàn bộ cơ sở dữ liệu.
        """
        enc = encoding.astype(np.float32)
        norm = np.linalg.norm(enc)
        if norm > 0:
            enc = enc / norm

        target_code = employee_code.upper()
        found_idx = -1
        for i, t in enumerate(self.known_teachers):
            if t.get("employeeCode", "").upper() == target_code:
                found_idx = i
                break

        teacher_info = {
            "id": teacher_id or (self.known_teachers[found_idx].get("id") if found_idx >= 0 else f"local-{target_code}"),
            "employeeCode": target_code,
            "name": teacher_name,
            "role": "teacher",
            "status": "active"
        }

        if found_idx >= 0:
            # Cập nhật giáo viên đã có
            if self.encodings_matrix is not None:
                self.encodings_matrix[found_idx] = enc
            self.known_teachers[found_idx] = teacher_info
        else:
            # Thêm mới
            if self.encodings_matrix is None or len(self.encodings_matrix) == 0:
                self.encodings_matrix = np.array([enc], dtype=np.float32)
            else:
                self.encodings_matrix = np.vstack([self.encodings_matrix, enc])
            self.known_teachers.append(teacher_info)

        self.is_loaded = True
        if sync_to_disk:
            self._save_to_npz()

    def find_nearest(self, query_encoding: np.ndarray) -> Tuple[Optional[Dict[str, Any]], float]:
        """
        Tìm kiếm đối tượng gần nhất trong cơ sở dữ liệu và trả về khoảng cách Euclidean.
        Hỗ trợ đối soát chống trùng lặp (Deduplication) cực nhanh O(1) matrix op.
        """
        with self._lock:
            if not self.is_loaded:
                self.load_known_teachers(sync_with_backend=False)

            if self.encodings_matrix is None or len(self.encodings_matrix) == 0:
                return None, 1.0

            matrix = self.encodings_matrix
            teachers = list(self.known_teachers)

        q = query_encoding.astype(np.float32)
        q_norm = np.linalg.norm(q)
        if q_norm > 0:
            q = q / q_norm

        # Tính khoảng cách Euclidean song song toàn bộ N giáo viên bằng BLAS
        diff = matrix - q
        distances = np.linalg.norm(diff, axis=1)

        best_idx = int(np.argmin(distances))
        best_dist = float(distances[best_idx])
        return teachers[best_idx], best_dist

    def match_face(self, query_encoding: np.ndarray, tolerance: float = RECOGNITION_TOLERANCE) -> Tuple[Optional[Dict[str, Any]], float]:
        """
        So khớp vector khuôn mặt với cơ sở dữ liệu trong RAM.
        Độ phức tạp O(1) vectorized: với N=1000 giáo viên, tính toán chỉ mất ~0.1ms trên CPU.
        Ưu tiên nhận diện chuẩn xác 100% cho Giáo viên thật đăng ký trên hệ thống (GVABC,...).
        """
        with self._lock:
            if not self.is_loaded:
                self.load_known_teachers(sync_with_backend=False)

            if self.encodings_matrix is None or len(self.encodings_matrix) == 0:
                return None, 1.0

            matrix = self.encodings_matrix
            teachers = list(self.known_teachers)

        q = query_encoding.astype(np.float32)
        q_norm = np.linalg.norm(q)
        if q_norm > 0:
            q = q / q_norm

        diff = matrix - q
        distances = np.linalg.norm(diff, axis=1)

        best_real_idx = None
        best_real_dist = 999.0
        best_celeba_idx = None
        best_celeba_dist = 999.0

        for i, t in enumerate(teachers):
            d = float(distances[i])
            is_demo = "(celeba" in t.get("name", "").lower()
            if is_demo:
                if d < best_celeba_dist:
                    best_celeba_dist = d
                    best_celeba_idx = i
            else:
                if d < best_real_dist:
                    best_real_dist = d
                    best_real_idx = i

        # 1. Giáo viên THẬT đăng ký trên hệ thống (GVABC, Tuấn Minh,...):
        # Ngưỡng nhận diện thực tế linh hoạt d <= 0.44 (nhận diện ổn định ngay cả khi khác camera/ánh sáng)
        REAL_TEACHER_TOLERANCE = 0.44
        if best_real_idx is not None and best_real_dist <= REAL_TEACHER_TOLERANCE:
            return teachers[best_real_idx], best_real_dist

        # 2. Ảnh CelebA demo: Chỉ nhận khi d rất gần (d <= 0.28, khi người dùng thực sự giơ ảnh CelebA trước camera)
        CELEBA_DEMO_TOLERANCE = 0.28
        if best_celeba_idx is not None and best_celeba_dist <= CELEBA_DEMO_TOLERANCE:
            return teachers[best_celeba_idx], best_celeba_dist

        overall_min = min(best_real_dist, best_celeba_dist)
        return None, overall_min
