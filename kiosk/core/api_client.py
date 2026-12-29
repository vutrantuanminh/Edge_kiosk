"""
API Client cho Kiosk kết nối trực tiếp đến Backend NestJS.
Đóng gói toàn bộ các tác vụ gọi API: giáo viên, thiết bị, mượn và trả, giảng đường, cán bộ quản lý, admin.
"""

import os
import logging
import urllib.parse
from typing import Optional, Dict, Any, List
import requests
from core.config import BACKEND_URL, REQUEST_TIMEOUT, detect_backend_ip

logger = logging.getLogger("KioskAPI")


class BackendAPIError(Exception):
    """Lỗi phản hồi từ Backend (status >= 400 hoặc lỗi kết nối)."""
    def __init__(self, message: str, status_code: Optional[int] = None, response_data: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data


class NetworkConnectionError(BackendAPIError):
    """Lỗi mất kết nối mạng, timeout hoặc gateway 502/503/504 -> kích hoạt chế độ Offline."""
    pass


class KioskAPIClient:
    def __init__(self, base_url: str = BACKEND_URL, timeout: float = REQUEST_TIMEOUT):
        self.base_url = base_url.rstrip("/")
        # Tách thời gian chờ kết nối và chờ phản hồi khi nhận một giá trị timeout.
        if isinstance(timeout, (tuple, list)):
            self.timeout = timeout
        else:
            self.timeout = (1.5, float(timeout))
        self.session = requests.Session()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Kiosk-Client/1.0",
        }
        # Gắn khóa API vào session để mọi request sau đó cùng sử dụng.
        api_key = os.environ.get("KIOSK_API_KEY", "").strip()
        if api_key:
            headers["X-Kiosk-Key"] = api_key
        self.session.headers.update(headers)

    def set_base_url(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def try_rediscover_backend(self) -> Optional[str]:
        """Thử dò lại IP Backend trong mạng LAN khi mất kết nối (phòng Server đổi IP DHCP)."""
        if os.environ.get("KIOSK_BACKEND_URL") or os.environ.get("DEFAULT_BACKEND_IP"):
            return None
        try:
            detected_ip = detect_backend_ip()
            if not detected_ip:
                return None
            candidate_url = f"http://{detected_ip}:3002/api"
            res = self.session.get(f"{candidate_url}/equipments", timeout=(1.0, 1.5))
            if res.ok:
                if candidate_url != self.base_url:
                    logger.info(f"[API] Cập nhật Backend URL mới: {self.base_url} -> {candidate_url}")
                    self.base_url = candidate_url
                return candidate_url
        except Exception:
            pass
        return None

    def _handle_response(self, response: requests.Response) -> Any:
        content = response.text.strip()
        if not content or content == "null":
            data = None
        else:
            try:
                data = response.json()
            except Exception:
                data = {"message": response.text}

        if not response.ok:
            error_msg = data.get("message") if isinstance(data, dict) else str(data)
            if isinstance(error_msg, list):
                error_msg = "; ".join(error_msg)
            logger.error(f"[API Error] HTTP {response.status_code}: {error_msg}")
            if response.status_code >= 500 or response.status_code in (408, 429):
                raise NetworkConnectionError(
                    error_msg or f"HTTP {response.status_code}",
                    response.status_code,
                    data,
                )
            raise BackendAPIError(error_msg or f"HTTP {response.status_code}", response.status_code, data)

        return data

    # ==========================
    # HEALTH CHECK
    # ==========================
    def check_health(self) -> bool:
        """Kiểm tra kết nối tới Backend (connect 1.0s, read 1.5s)."""
        # Chỉ trả về trạng thái online/offline để kiosk quyết định chế độ hoạt động.
        try:
            res = self.session.get(f"{self.base_url}/health", timeout=(1.0, 1.5))
            return res.ok
        except Exception:
            return False

    def replay_request(self, method: str, endpoint: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        """Gửi lại 1 request đã lưu trong bộ đệm đồng bộ (SyncWorker gọi)."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        try:
            res = self.session.request(
                method=method.upper(),
                url=url,
                json=payload if method.upper() in ("POST", "PATCH", "PUT") else None,
                timeout=self.timeout,
            )
            return self._handle_response(res)
        except requests.RequestException as e:
            raise NetworkConnectionError(f"Lỗi kết nối khi đồng bộ ({method} {endpoint}): {e}")

    # ==========================
    # LECTURE HALLS (GIẢNG ĐƯỜNG)
    # ==========================
    def get_lecture_halls(self) -> List[Dict[str, Any]]:
        """Lấy danh sách các giảng đường."""
        try:
            res = self.session.get(f"{self.base_url}/lecture-halls", timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch lecture halls: {e}")
            raise NetworkConnectionError(f"Không thể kết nối đến máy chủ: {e}")

    def get_lecture_hall_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        """Tra cứu giảng đường theo mã (ví dụ: GDA)."""
        try:
            res = self.session.get(f"{self.base_url}/lecture-halls/code/{code}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch lecture hall code {code}: {e}")
            raise NetworkConnectionError(f"Không thể tra cứu giảng đường: {e}")

    # ==========================
    # MANAGERS (CÁN BỘ QUẢN LÝ)
    # ==========================
    def get_managers(self) -> List[Dict[str, Any]]:
        """Lấy danh sách các cán bộ quản lý."""
        try:
            res = self.session.get(f"{self.base_url}/managers", timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch managers: {e}")
            raise NetworkConnectionError(f"Không thể kết nối đến máy chủ: {e}")

    def get_manager_by_code(self, manager_code: str) -> Optional[Dict[str, Any]]:
        """Tra cứu cán bộ quản lý theo mã (ví dụ: CB001)."""
        try:
            res = self.session.get(f"{self.base_url}/managers/code/{manager_code}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch manager code {manager_code}: {e}")
            raise NetworkConnectionError(f"Không thể tra cứu cán bộ quản lý: {e}")

    def get_manager_by_rfid(self, rfid_epc: str) -> Optional[Dict[str, Any]]:
        """Tra cứu cán bộ quản lý theo mã thẻ RFID Master Key (GET /managers/rfid/:epc)."""
        epc = rfid_epc.strip().upper()
        safe_epc = urllib.parse.quote(epc, safe="")
        try:
            res = self.session.get(f"{self.base_url}/managers/rfid/{safe_epc}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch manager by RFID {rfid_epc}: {e}")
            raise NetworkConnectionError(f"Không thể kết nối kiểm tra thẻ Quản lý: {e}")

    # ==========================
    # TEACHERS (GIÁO VIÊN)
    # ==========================
    def get_teachers(
        self,
        status: Optional[str] = None,
        search: Optional[str] = None,
        role: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách giáo viên (hỗ trợ lọc status: active/inactive/all, search, role)."""
        try:
            params = {}
            if status is not None:
                params["status"] = status
            if search:
                params["search"] = search
            if role:
                params["role"] = role
            res = self.session.get(f"{self.base_url}/teachers", params=params, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch teachers: {e}")
            raise NetworkConnectionError(f"Không thể kết nối đến máy chủ: {e}")

    def get_teacher_by_code(self, employee_code: str) -> Optional[Dict[str, Any]]:
        """Tìm giáo viên theo mã nhân viên (ví dụ: GV001)."""
        try:
            res = self.session.get(f"{self.base_url}/teachers/code/{employee_code}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch teacher code {employee_code}: {e}")
            raise NetworkConnectionError(f"Không thể tra cứu thông tin giáo viên: {e}")

    def get_teacher_by_id(self, teacher_id: str) -> Optional[Dict[str, Any]]:
        """Tìm giáo viên theo UUID."""
        try:
            res = self.session.get(f"{self.base_url}/teachers/{teacher_id}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch teacher id {teacher_id}: {e}")
            raise NetworkConnectionError(f"Lỗi kết nối khi tìm giáo viên: {e}")

    def create_teacher(
        self,
        employee_code: str,
        name: str,
        department: Optional[str] = None,
        created_by_manager_id: Optional[str] = None,
        role: str = "teacher",
        status: str = "active",
        embedding_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """Tạo giáo viên mới do cán bộ quản lý tạo."""
        try:
            payload = {
                "employeeCode": employee_code.strip(),
                "name": name.strip(),
                "role": role,
                "status": status,
            }
            if department:
                payload["department"] = department
            if created_by_manager_id:
                payload["createdByManagerId"] = created_by_manager_id
            if embedding_path:
                payload["embeddingPath"] = embedding_path
            res = self.session.post(f"{self.base_url}/teachers", json=payload, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to create teacher: {e}")
            raise BackendAPIError(f"Lỗi khi tạo giáo viên: {e}")

    def enroll_teacher_web(
        self,
        employee_code: str,
        name: str,
        image_base64: str,
        department: Optional[str] = None,
        role: str = "teacher"
    ) -> Dict[str, Any]:
        """Đăng ký giáo viên kèm ảnh chụp trực tiếp từ giao diện web."""
        try:
            payload = {
                "employeeCode": employee_code.strip(),
                "name": name.strip(),
                "imageBase64": image_base64,
                "role": role,
            }
            if department:
                payload["department"] = department.strip()
            res = self.session.post(f"{self.base_url}/teachers/enroll-web", json=payload, timeout=20.0)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to enroll teacher via web: {e}")
            raise BackendAPIError(f"Lỗi đăng ký giáo viên: {e}")

    def update_teacher(self, teacher_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Cập nhật thông tin giáo viên."""
        try:
            res = self.session.patch(f"{self.base_url}/teachers/{teacher_id}", json=data, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to update teacher {teacher_id}: {e}")
            raise BackendAPIError(f"Lỗi khi cập nhật giáo viên: {e}")

    def update_teacher_embedding(self, teacher_id: str, embedding_path: str) -> Optional[Dict[str, Any]]:
        """Cập nhật đường dẫn file embedding của giáo viên lên Backend."""
        try:
            res = self.session.patch(
                f"{self.base_url}/teachers/{teacher_id}/embedding",
                json={"embeddingPath": embedding_path},
                timeout=self.timeout
            )
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to update embedding for teacher {teacher_id}: {e}")
            return None

    def set_teacher_status(self, teacher_id: str, status: str) -> Optional[Dict[str, Any]]:
        """Cập nhật trạng thái active/inactive của giáo viên."""
        try:
            res = self.session.patch(
                f"{self.base_url}/teachers/{teacher_id}/status",
                json={"status": status},
                timeout=self.timeout
            )
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to set status for teacher {teacher_id}: {e}")
            return None

    def delete_teacher(self, teacher_id: str, hard: bool = False) -> Dict[str, Any]:
        """Xóa giáo viên (hard=True: xóa vĩnh viễn, False: tự động soft-delete nếu có giao dịch)."""
        try:
            params = {"hard": "true"} if hard else {}
            res = self.session.delete(f"{self.base_url}/teachers/{teacher_id}", params=params, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to delete teacher {teacher_id}: {e}")
            raise BackendAPIError(f"Lỗi khi xóa giáo viên: {e}")

    def get_teacher_stats(self, teacher_id: str) -> Dict[str, Any]:
        """Lấy thống kê giao dịch của giáo viên."""
        try:
            res = self.session.get(f"{self.base_url}/teachers/{teacher_id}/stats", timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to get stats for teacher {teacher_id}: {e}")
            raise BackendAPIError(f"Lỗi khi lấy thống kê giáo viên: {e}")

    def get_face_db_info(self) -> Optional[Dict[str, Any]]:
        """Lấy thông tin file teachers_db.npz trên server (mtime, size)."""
        try:
            res = self.session.get(f"{self.base_url}/teachers/face-db/info", timeout=3.0)
            if res.ok:
                return res.json()
        except Exception:
            pass
        return None

    def download_face_db(self, save_path: str) -> bool:
        """Tải file teachers_db.npz mới nhất từ Server về Kiosk."""
        try:
            res = self.session.get(f"{self.base_url}/teachers/face-db/download", timeout=20.0, stream=True)
            if res.ok:
                tmp_path = save_path + ".tmp"
                with open(tmp_path, "wb") as f:
                    for chunk in res.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                os.replace(tmp_path, save_path)
                return True
        except Exception as e:
            logger.error(f"Failed to download face-db: {e}")
        return False

    # ==========================
    # EQUIPMENTS (THIẾT BỊ)
    # ==========================
    def get_equipment_by_epc(self, epc: str) -> Optional[Dict[str, Any]]:
        """
        Tra cứu thiết bị qua mã thẻ EPC/UID.
        Trả về dict: { id, epc, name, status, lectureHall, ... } hoặc None nếu không tồn tại.
        """
        try:
            safe_epc = urllib.parse.quote(epc.strip().upper(), safe="")
            res = self.session.get(f"{self.base_url}/equipments/epc/{safe_epc}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch equipment EPC {epc}: {e}")
            raise NetworkConnectionError(f"Lỗi kiểm tra thiết bị qua RFID: {e}")

    def get_equipment_by_id(self, equipment_id: str) -> Optional[Dict[str, Any]]:
        """Lấy thông tin thiết bị theo ID."""
        try:
            res = self.session.get(f"{self.base_url}/equipments/{equipment_id}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch equipment ID {equipment_id}: {e}")
            raise NetworkConnectionError(f"Lỗi kết nối khi tra cứu thiết bị: {e}")

    def get_all_equipments(
        self,
        search: Optional[str] = None,
        eq_type: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách thiết bị (hỗ trợ tìm kiếm theo search, type, status)."""
        try:
            params = {}
            if search:
                params["search"] = search
            if eq_type:
                params["type"] = eq_type
            if status:
                params["status"] = status
            res = self.session.get(f"{self.base_url}/equipments", params=params, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch equipments: {e}")
            raise NetworkConnectionError(f"Lỗi tải danh sách thiết bị: {e}")

    def create_equipment(
        self,
        epc: str,
        name: str,
        eq_type: str,
        lecture_hall_id: Optional[str] = None,
        created_by_manager_id: Optional[str] = None,
        room: Optional[str] = None,
        notes: Optional[str] = None,
        eq_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Đăng ký thiết bị mới với mã thẻ RFID EPC/UID gắn với giảng đường lưu trữ.
        Gửi yêu cầu POST lên Backend NestJS /equipments.
        """
        payload = {
            "epc": epc,
            "name": name,
            "type": eq_type,
        }
        if eq_id:
            payload["id"] = eq_id
        if lecture_hall_id:
            payload["lectureHallId"] = lecture_hall_id
        if created_by_manager_id:
            payload["createdByManagerId"] = created_by_manager_id
        if room:
            payload["room"] = room
        if notes:
            payload["notes"] = notes

        try:
            res = self.session.post(f"{self.base_url}/equipments", json=payload, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to create equipment: {e}")
            raise NetworkConnectionError(f"Lỗi đăng ký thiết bị mới: {e}")

    def update_equipment(self, equipment_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Cập nhật thông tin thiết bị."""
        try:
            res = self.session.patch(f"{self.base_url}/equipments/{equipment_id}", json=data, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to update equipment {equipment_id}: {e}")
            raise NetworkConnectionError(f"Lỗi cập nhật thiết bị: {e}")

    def delete_equipment(self, equipment_id: str) -> Dict[str, Any]:
        """Xóa thiết bị khỏi hệ thống."""
        try:
            res = self.session.delete(f"{self.base_url}/equipments/{equipment_id}", timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to delete equipment {equipment_id}: {e}")
            raise NetworkConnectionError(f"Lỗi khi xóa thiết bị: {e}")

    # ==========================
    # TRANSACTIONS (MƯỢN / TRẢ)
    # ==========================
    def get_active_transactions(self) -> List[Dict[str, Any]]:
        """Lấy toàn bộ các lượt mượn đang ACTIVE để đồng bộ cache offline."""
        try:
            res = self.session.get(f"{self.base_url}/transactions/active", timeout=self.timeout)
            return self._handle_response(res) or []
        except requests.RequestException as e:
            logger.error(f"Failed to fetch active transactions: {e}")
            raise NetworkConnectionError(f"Không thể tải danh sách mượn đang hoạt động: {e}")

    def get_active_borrow(self, teacher_id: str) -> Optional[Dict[str, Any]]:
        """
        Lấy lượt mượn đang ACTIVE của giáo viên.
        Dùng để hiển thị danh sách thiết bị cần trả khi giáo viên chọn chế độ TRẢ.
        """
        try:
            res = self.session.get(f"{self.base_url}/transactions/active/teacher/{teacher_id}", timeout=self.timeout)
            if res.status_code == 404:
                return None
            data = self._handle_response(res)
            return data if data else None
        except requests.RequestException as e:
            logger.error(f"Failed to fetch active borrow: {e}")
            raise NetworkConnectionError(f"Không thể kiểm tra lượt mượn hiện tại: {e}")

    def borrow_equipments(
        self,
        teacher_id: str,
        equipment_ids: List[str],
        lecture_hall_id: Optional[str] = None,
        client_tx_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Gửi yêu cầu mượn thiết bị lên Backend.
        - teacher_id: UUID của giáo viên
        - equipment_ids: Danh sách UUID của các thiết bị đã quét
        - lecture_hall_id: UUID của giảng đường nơi Kiosk đang hoạt động
        - client_tx_id: Idempotency key do Kiosk sinh ra
        - occurred_at: Thời điểm thực tế (ISO-8601)
        """
        payload: Dict[str, Any] = {
            "teacherId": teacher_id,
            "equipmentIds": equipment_ids
        }
        if lecture_hall_id:
            payload["lectureHallId"] = lecture_hall_id
        if client_tx_id:
            payload["clientTxId"] = client_tx_id
        if occurred_at:
            payload["occurredAt"] = occurred_at

        try:
            res = self.session.post(f"{self.base_url}/transactions/borrow", json=payload, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to submit borrow transaction: {e}")
            raise NetworkConnectionError(f"Không thể hoàn tất mượn thiết bị: {e}")

    def return_equipments(
        self,
        teacher_id: str,
        scanned_epc_list: List[str],
        client_tx_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
        incidents: Optional[List[Dict[str, Any]]] = None,
        lecture_hall_id: Optional[str] = None,
        borrow_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Gửi yêu cầu trả thiết bị lên Backend.
        Backend sẽ tự động đối soát nguyên tử:
          - RETURNED: Thiết bị trả đúng
          - DAMAGED / LOST: Thiết bị báo hỏng / báo mất khi trả
          - MISSING: Thiết bị mượn nhưng chưa quét/chưa báo khi trả
          - WRONG: Thiết bị quét nhầm không thuộc lượt mượn
        """
        payload: Dict[str, Any] = {
            "teacherId": teacher_id,
            "scannedEpcList": scanned_epc_list
        }
        if client_tx_id:
            payload["clientTxId"] = client_tx_id
        if occurred_at:
            payload["occurredAt"] = occurred_at
        if borrow_ref:
            payload["borrowRef"] = borrow_ref
        if incidents:
            payload["incidents"] = incidents
        if lecture_hall_id:
            payload["lectureHallId"] = lecture_hall_id

        try:
            res = self.session.post(f"{self.base_url}/transactions/return", json=payload, timeout=self.timeout)
            return self._handle_response(res)
        except requests.RequestException as e:
            logger.error(f"Failed to submit return transaction: {e}")
            raise NetworkConnectionError(f"Không thể hoàn tất trả thiết bị: {e}")

    def get_transactions(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Lấy toàn bộ lịch sử giao dịch mượn trả từ Backend."""
        try:
            res = self.session.get(f"{self.base_url}/transactions", params={"limit": limit}, timeout=self.timeout)
            return self._handle_response(res) or []
        except requests.RequestException as e:
            logger.error(f"Failed to fetch transactions: {e}")
            raise NetworkConnectionError(f"Không thể tải lịch sử giao dịch: {e}")
