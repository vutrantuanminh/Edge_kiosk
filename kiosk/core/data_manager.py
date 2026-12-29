"""
Lớp điều phối dữ liệu Offline-First & Tiến trình Đồng bộ Nền (SyncWorker)
cho Kiosk Mượn Trả Thiết Bị trên Jetson Nano.

Nguyên lý hoạt động (Store-and-Forward):
1. Khi có mạng và hàng đợi trống: gọi trực tiếp REST API lên NestJS, đồng thời
   cập nhật ngay Local SQLite Cache để sẵn sàng nếu mạng đứt bất ngờ.
2. Nếu xảy ra NetworkConnectionError hoặc đang mất mạng hoặc hàng đợi vẫn còn
   bản ghi chưa đồng bộ: mọi thao tác đọc/ghi đều chạy qua Local SQLite Cache
   và đẩy lệnh vào sync_queue theo thứ tự FIFO nghiêm ngặt.
3. Khi mạng thông trở lại: SyncWorker tự động dò lại IP Backend (nếu đổi IP),
   đẩy toàn bộ hàng đợi FIFO lên Server kèm clientTxId (chống trùng lặp) và
   occurredAt (giờ thực tế tại Kiosk), sau đó kéo lại dữ liệu chuẩn từ PostgreSQL.
"""

import json
import time
import uuid
import logging
import threading
from typing import Optional, Dict, Any, List, Callable

from core.config import KIOSK_HALL_CODE
from core.api_client import KioskAPIClient, BackendAPIError, NetworkConnectionError
from core.offline_store import OfflineStore, utc_now_iso

logger = logging.getLogger("KioskDataManager")


class KioskDataManager:
    def __init__(
        self,
        api_client: Optional[KioskAPIClient] = None,
        store: Optional[OfflineStore] = None,
        hall_code: str = KIOSK_HALL_CODE,
        sync_interval_sec: float = 4.0,
        cache_refresh_sec: float = 20.0,
        auto_start_worker: bool = True,
    ):
        self.api_client = api_client or KioskAPIClient()
        self.store = store or OfflineStore()
        self.hall_code = hall_code.strip().upper()
        self.sync_interval_sec = float(sync_interval_sec)
        self.cache_refresh_sec = float(cache_refresh_sec)

        self._state_lock = threading.RLock()
        self._sync_lock = threading.Lock()
        self.is_online = False
        self.is_syncing = False
        self.last_sync_error: Optional[str] = None
        self._last_cache_refresh = 0.0
        self._offline_streak = 0

        self._status_callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

        # Khởi tạo kiểm tra kết nối nhanh 1 lần
        try:
            self.is_online = self.api_client.check_health()
        except Exception:
            self.is_online = False

        if auto_start_worker:
            self.start_sync_worker()

    # ==========================================================================
    # QUẢN LÝ TRẠNG THÁI & WORKER NỀN
    # ==========================================================================
    def add_status_listener(self, cb: Callable[[Dict[str, Any]], None]) -> None:
        with self._state_lock:
            if cb not in self._status_callbacks:
                self._status_callbacks.append(cb)

    def get_status_snapshot(self) -> Dict[str, Any]:
        stats = self.store.get_queue_stats()
        with self._state_lock:
            return {
                "online": self.is_online,
                "syncing": self.is_syncing,
                "pending": stats["pending"],
                "synced": stats["synced"],
                "conflict": stats["conflict"],
                "last_error": self.last_sync_error,
                "backend_url": self.api_client.base_url,
            }

    def _notify_status(self) -> None:
        snap = self.get_status_snapshot()
        with self._state_lock:
            callbacks = list(self._status_callbacks)
        for cb in callbacks:
            try:
                cb(snap)
            except Exception as ex:
                logger.warning(f"Status callback error: {ex}")

    def _mark_offline(self, reason: Optional[str] = None) -> None:
        with self._state_lock:
            changed = self.is_online
            self.is_online = False
            if reason:
                self.last_sync_error = reason
        if changed:
            logger.warning(f"[OfflineMode] Chuyển sang chế độ OFFLINE: {reason}")
            self._notify_status()

    def _mark_online(self) -> None:
        with self._state_lock:
            changed = not self.is_online
            self.is_online = True
            self.last_sync_error = None
            self._offline_streak = 0
        if changed:
            logger.info("[OnlineMode] Đã khôi phục kết nối tới Backend!")
            self._notify_status()

    def should_use_local_store(self) -> bool:
        """
        Đảm bảo tính nhất quán nhân quả (causal consistency):
        Nếu đang mất mạng HOẶC vẫn còn lệnh chưa đồng bộ xong trong hàng đợi,
        mọi thao tác đọc/ghi tiếp theo đều phải đi qua Local Cache + FIFO Queue.
        """
        if not self.is_online:
            return True
        return self.store.count_pending() > 0

    def start_sync_worker(self) -> None:
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        self._worker_thread = threading.Thread(
            target=self._sync_loop,
            name="KioskSyncWorker",
            daemon=True,
        )
        self._worker_thread.start()

    def stop_sync_worker(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=3.0)

    def trigger_sync_now(self) -> None:
        self._wake_event.set()

    def _sync_loop(self) -> None:
        # Chạy ngay 1 lần sau khi khởi động
        while not self._stop_event.is_set():
            try:
                self.run_sync_cycle()
            except Exception as ex:
                logger.error(f"[SyncWorker] Unhandled cycle error: {ex}")
            self._wake_event.wait(timeout=self.sync_interval_sec)
            self._wake_event.clear()

    def run_sync_cycle(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Thực hiện 1 chu kỳ kiểm tra mạng -> đẩy hàng đợi FIFO -> làm mới cache."""
        if not self._sync_lock.acquire(blocking=False):
            return self.get_status_snapshot()

        try:
            online = self.api_client.check_health()
            if not online:
                self._offline_streak += 1
                # Mỗi 3 lần mất kết nối (hoặc lần thứ 2 liên tiếp), thử dò lại IP Backend (phòng server đổi IP DHCP)
                if self._offline_streak == 2 or (self._offline_streak % 3 == 0):
                    found_url = self.api_client.try_rediscover_backend()
                    if found_url:
                        online = True

            if not online:
                self._mark_offline("Không thể kết nối Backend")
                return self.get_status_snapshot()

            self._mark_online()

            # 1. Xả hàng đợi FIFO trước khi kéo cache mới
            pending_before = self.store.count_pending()
            if pending_before > 0:
                with self._state_lock:
                    self.is_syncing = True
                self._notify_status()

                try:
                    flushed_ok = self.flush_pending_queue()
                finally:
                    with self._state_lock:
                        self.is_syncing = False
                    self._notify_status()

                if flushed_ok and self.store.count_pending() == 0:
                    # Đã đẩy sạch hàng đợi -> làm mới ngay toàn bộ cache từ PostgreSQL
                    self.refresh_caches_from_server(force=True)
            else:
                now = time.time()
                if force_refresh or (now - self._last_cache_refresh >= self.cache_refresh_sec):
                    self.refresh_caches_from_server(force=force_refresh)

            return self.get_status_snapshot()
        finally:
            self._sync_lock.release()

    def flush_pending_queue(self) -> bool:
        """
        Đẩy tuần tự toàn bộ bản ghi PENDING theo thứ tự id ASC (FIFO).
        Trả về True nếu không bị ngắt kết nối giữa chừng.
        """
        while not self._stop_event.is_set():
            items = self.store.get_pending_items(limit=50)
            if not items:
                return True

            for item in items:
                if self._stop_event.is_set():
                    return False

                qid = item["id"]
                action = item["action_type"]
                method = item["method"]
                endpoint = item["endpoint"]
                try:
                    payload = json.loads(item["payload_json"])
                except ValueError:
                    self.store.mark_conflict(qid, "Dữ liệu hàng đợi không hợp lệ")
                    self._notify_status()
                    continue

                try:
                    logger.info(f"[SyncWorker] Đang đồng bộ #{qid} {action} ({method} {endpoint})...")
                    self.api_client.replay_request(method, endpoint, payload)
                    self.store.mark_synced(qid)
                    logger.info(f"[SyncWorker] Đồng bộ thành công #{qid} ({action})")
                    self._notify_status()

                except NetworkConnectionError as net_err:
                    # Mất mạng giữa chừng -> DỪNG NGAY để giữ chặt thứ tự FIFO!
                    err_str = str(net_err)
                    self.store.mark_retry(qid, err_str)
                    self._mark_offline(err_str)
                    return False

                except BackendAPIError as api_err:
                    if api_err.status_code in (401, 403):
                        self.store.mark_retry(qid, str(api_err))
                        self._mark_offline(str(api_err))
                        return False

                    # Trường hợp xóa thiết bị mà trên server đã xóa rồi -> xem như xong
                    if action == "DELETE_EQUIPMENT" and api_err.status_code == 404:
                        self.store.mark_synced(qid)
                        self._notify_status()
                        continue

                    # Lỗi nghiệp vụ 4xx (xung đột dữ liệu) -> đánh dấu CONFLICT để không tắc hàng đợi
                    err_str = f"HTTP {api_err.status_code}: {api_err}"
                    logger.error(f"[SyncWorker] Xung đột nghiệp vụ #{qid} ({action}): {err_str}")
                    self.store.mark_conflict(qid, err_str)
                    self._notify_status()

        return True

    def refresh_caches_from_server(self, force: bool = False) -> bool:
        """Kéo dữ liệu mới nhất từ PostgreSQL về Local SQLite Cache (chỉ khi queue rỗng)."""
        if not force and self.store.count_pending() > 0:
            return False

        try:
            hall = self.api_client.get_lecture_hall_by_code(self.hall_code)
            if hall:
                self.store.save_lecture_hall(hall)

            managers = self.api_client.get_managers()
            self.store.replace_managers(managers)

            teachers = self.api_client.get_teachers(status="active")
            self.store.replace_teachers(teachers)

            # Kiểm tra lại một lần nữa để không ghi đè trạng thái vừa phát sinh offline
            if self.store.count_pending() > 0:
                return False

            equipments = self.api_client.get_all_equipments()
            if self.store.count_pending() > 0:
                return False
            self.store.replace_equipments(equipments)

            active_txs = self.api_client.get_active_transactions()
            if self.store.count_pending() > 0:
                return False
            self.store.replace_active_borrows(active_txs)

            history = self.api_client.get_transactions(limit=100)
            self.store.replace_transactions_history(history, limit=100)

            self.store.prune_synced(keep_days=7)
            self._last_cache_refresh = time.time()
            return True

        except (NetworkConnectionError, BackendAPIError) as e:
            self._mark_offline(str(e))
            return False
        except Exception as e:
            logger.warning(f"[SyncWorker] Lỗi làm mới cache: {e}")
            return False

    # ==========================================================================
    # API GIAO DIỆN KIOSK SỬ DỤNG (TỰ ĐỘNG CHUYỂN ĐỔI ONLINE <-> OFFLINE)
    # ==========================================================================
    def get_lecture_hall_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                hall = self.api_client.get_lecture_hall_by_code(code)
                if hall:
                    self.store.save_lecture_hall(hall)
                return hall
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_lecture_hall_by_code(code)

    def get_managers(self) -> List[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                managers = self.api_client.get_managers()
                self.store.replace_managers(managers)
                return managers
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_managers()

    def get_manager_by_rfid(self, epc: str) -> Optional[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                mgr = self.api_client.get_manager_by_rfid(epc)
                return mgr
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_manager_by_rfid(epc)

    def get_teacher_by_code(self, employee_code: str) -> Optional[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                return self.api_client.get_teacher_by_code(employee_code)
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_teacher_by_code(employee_code)

    def get_teachers(self) -> List[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                teachers = self.api_client.get_teachers(status="active")
                self.store.replace_teachers(teachers)
                return teachers
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_teachers()

    def get_equipment_by_epc(self, epc: str) -> Optional[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                eq = self.api_client.get_equipment_by_epc(epc)
                if eq:
                    self.store.upsert_equipment(eq)
                return eq
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_equipment_by_epc(epc)

    def get_all_equipments(self) -> List[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                equips = self.api_client.get_all_equipments()
                if self.store.count_pending() == 0:
                    self.store.replace_equipments(equips)
                return equips
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_all_equipments()

    def get_active_borrow(self, teacher_id: str) -> Optional[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                tx = self.api_client.get_active_borrow(teacher_id)
                self.store.set_active_borrow(teacher_id, tx)
                return tx
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_active_borrow(teacher_id)

    def get_transactions(self) -> List[Dict[str, Any]]:
        if not self.should_use_local_store():
            try:
                txs = self.api_client.get_transactions(limit=100)
                self.store.replace_transactions_history(txs, limit=100)
                return txs
            except NetworkConnectionError as e:
                self._mark_offline(str(e))
        return self.store.get_transactions_history()

    def borrow_equipments(
        self,
        teacher: Dict[str, Any],
        equipments: List[Dict[str, Any]],
        lecture_hall_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Thực hiện Mượn thiết bị (hỗ trợ cả Online và Offline).
        Luôn tạo sẵn clientTxId & occurredAt ngay từ đầu để đảm bảo idempotency
        ngay cả khi mạng rớt giữa lúc Server vừa commit xong!
        """
        teacher_id = str(teacher.get("id", "")).strip()
        equipment_ids = [str(eq.get("id", "")).strip() for eq in equipments if eq.get("id")]
        client_tx_id = str(uuid.uuid4())
        occurred_at = utc_now_iso()

        if not self.should_use_local_store():
            try:
                res = self.api_client.borrow_equipments(
                    teacher_id=teacher_id,
                    equipment_ids=equipment_ids,
                    lecture_hall_id=lecture_hall_id,
                    client_tx_id=client_tx_id,
                    occurred_at=occurred_at,
                )
                # Cập nhật ngay Local Cache để phản ánh tức thì
                for eq in equipments:
                    eq_copy = dict(eq)
                    eq_copy["status"] = "borrowed"
                    self.store.upsert_equipment(eq_copy)
                self.store.set_active_borrow(teacher_id, res)
                return res
            except NetworkConnectionError as net_err:
                self._mark_offline(str(net_err))
                # Rớt xuống lưu bộ đệm offline bên dưới với CÙNG client_tx_id & occurred_at!

        res = self.store.record_offline_borrow(
            teacher=teacher,
            equipments=equipments,
            lecture_hall_id=lecture_hall_id,
            client_tx_id=client_tx_id,
            occurred_at=occurred_at,
        )
        self._notify_status()
        return res

    def return_equipments(
        self,
        teacher: Dict[str, Any],
        scanned_epc_list: List[str],
        allow_empty: bool = False,
        incidents: Optional[List[Dict[str, Any]]] = None,
        lecture_hall_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Thực hiện Trả thiết bị (hỗ trợ cả Online và Offline, kèm báo sự cố nguyên tử).
        """
        teacher_id = str(teacher.get("id", "")).strip()
        client_tx_id = str(uuid.uuid4())
        occurred_at = utc_now_iso()

        if not self.should_use_local_store():
            try:
                active = self.store.get_active_borrow(teacher_id) or {}
                res = self.api_client.return_equipments(
                    borrow_ref=active.get("clientTxId") or active.get("id"),
                    teacher_id=teacher_id,
                    scanned_epc_list=scanned_epc_list,
                    client_tx_id=client_tx_id,
                    occurred_at=occurred_at,
                    incidents=incidents,
                    lecture_hall_id=lecture_hall_id,
                )
                # Cập nhật cache cục bộ theo trạng thái thực tế từ Server
                for it in res.get("items") or []:
                    eq = it.get("equipment")
                    if not eq:
                        continue
                    item_st = (it.get("itemStatus") or "").lower()
                    if item_st not in ("returned", "damaged", "lost", "missing"):
                        continue
                    eq_copy = dict(eq)
                    if item_st == "returned":
                        eq_copy["status"] = "available"
                        eq_copy["reportedBy"] = None
                        eq_copy["reportedAt"] = None
                        eq_copy["reportReason"] = None
                    elif item_st in ("damaged", "lost"):
                        eq_copy["status"] = item_st
                    elif item_st == "missing":
                        eq_copy["status"] = "lost"
                    self.store.upsert_equipment(eq_copy)
                self.store.clear_active_borrow(teacher_id)
                return res
            except NetworkConnectionError as net_err:
                self._mark_offline(str(net_err))

        res = self.store.record_offline_return(
            teacher=teacher,
            scanned_epc_list=scanned_epc_list,
            client_tx_id=client_tx_id,
            occurred_at=occurred_at,
            allow_empty=allow_empty,
            incidents=incidents,
            lecture_hall_id=lecture_hall_id,
        )
        self._notify_status()
        return res

    def create_equipment(
        self,
        epc: str,
        name: str,
        eq_type: str,
        lecture_hall_id: Optional[str] = None,
        created_by_manager_id: Optional[str] = None,
        room: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        eq_id = str(uuid.uuid4())
        if not self.should_use_local_store():
            try:
                res = self.api_client.create_equipment(
                    epc=epc,
                    name=name,
                    eq_type=eq_type,
                    lecture_hall_id=lecture_hall_id,
                    created_by_manager_id=created_by_manager_id,
                    room=room,
                    notes=notes,
                    eq_id=eq_id,
                )
                self.store.upsert_equipment(res)
                return res
            except NetworkConnectionError as net_err:
                self._mark_offline(str(net_err))

        res = self.store.record_offline_create_equipment(
            epc=epc,
            name=name,
            eq_type=eq_type,
            lecture_hall_id=lecture_hall_id,
            created_by_manager_id=created_by_manager_id,
            room=room,
            notes=notes,
            eq_id=eq_id,
        )
        self._notify_status()
        return res

    def update_equipment(self, equipment_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        if not self.should_use_local_store():
            try:
                res = self.api_client.update_equipment(equipment_id, data)
                self.store.upsert_equipment(res)
                return res
            except NetworkConnectionError as net_err:
                self._mark_offline(str(net_err))

        res = self.store.record_offline_update_equipment(equipment_id, data)
        self._notify_status()
        return res

    def delete_equipment(self, equipment_id: str) -> Dict[str, Any]:
        if not self.should_use_local_store():
            try:
                res = self.api_client.delete_equipment(equipment_id)
                self.store.delete_equipment_cache(equipment_id)
                return res
            except NetworkConnectionError as net_err:
                self._mark_offline(str(net_err))

        self.store.record_offline_delete_equipment(equipment_id)
        self._notify_status()
        return {"success": True, "offline": True}
