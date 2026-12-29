"""
Bộ đệm cục bộ (SQLite WAL) và Hàng đợi Đồng bộ (Store-and-Forward / Outbox Pattern)
cho Kiosk trên Jetson Nano.

Tương thích hoàn toàn Python 3.6+ (Jetson Nano Ubuntu 18.04) và Python 3.12+.
Đảm bảo an toàn khi mất điện đột ngột (WAL + atomic transactions) và đa luồng (RLock).
"""

import os
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List

from core.config import KIOSK_ROOT


DEFAULT_DB_PATH = os.path.join(KIOSK_ROOT, "data", "offline_store.db")


def utc_now_iso() -> str:
    """Trả về chuỗi thời gian UTC chuẩn ISO-8601 (tương thích Python 3.6)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class OfflineBusinessError(Exception):
    """Lỗi nghiệp vụ khi thực thi ở chế độ offline (vd: thiết bị đang được mượn)."""
    pass


class OfflineStore:
    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        db_dir = os.path.dirname(os.path.abspath(self.db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.db_path,
            timeout=15.0,
            isolation_level=None,  # Tự kiểm soát transaction tường minh (BEGIN IMMEDIATE)
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS lecture_halls_cache (
                        code TEXT PRIMARY KEY,
                        id TEXT NOT NULL,
                        name TEXT NOT NULL,
                        data_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS managers_cache (
                        id TEXT PRIMARY KEY,
                        manager_code TEXT NOT NULL,
                        rfid_card_epc TEXT,
                        hall_code TEXT,
                        data_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_managers_rfid
                    ON managers_cache(rfid_card_epc);
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS teachers_cache (
                        id TEXT PRIMARY KEY,
                        employee_code TEXT NOT NULL,
                        status TEXT NOT NULL,
                        data_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_teachers_code
                    ON teachers_cache(employee_code);
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS equipments_cache (
                        id TEXT PRIMARY KEY,
                        epc TEXT NOT NULL UNIQUE,
                        name TEXT NOT NULL,
                        type TEXT NOT NULL,
                        room TEXT,
                        lecture_hall_id TEXT,
                        status TEXT NOT NULL,
                        data_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_equipments_epc
                    ON equipments_cache(epc);
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS active_borrows_cache (
                        teacher_id TEXT PRIMARY KEY,
                        tx_id TEXT,
                        client_tx_id TEXT,
                        lecture_hall_id TEXT,
                        occurred_at TEXT NOT NULL,
                        data_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS transactions_history_cache (
                        id TEXT PRIMARY KEY,
                        lecture_hall_id TEXT,
                        teacher_id TEXT,
                        created_at TEXT NOT NULL,
                        is_offline INTEGER NOT NULL DEFAULT 0,
                        data_json TEXT NOT NULL
                    );
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS sync_queue (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        client_tx_id TEXT NOT NULL UNIQUE,
                        action_type TEXT NOT NULL,
                        method TEXT NOT NULL,
                        endpoint TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        occurred_at TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'PENDING',
                        retry_count INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT,
                        created_at TEXT NOT NULL,
                        synced_at TEXT
                    );
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_sync_queue_status_id
                    ON sync_queue(status, id);
                """)
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    # ==========================================================================
    # CẬP NHẬT CACHE TỪ SERVER
    # ==========================================================================
    def save_lecture_hall(self, hall: Dict[str, Any]) -> None:
        if not hall or not hall.get("code"):
            return
        code = str(hall["code"]).strip().upper()
        now = utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    INSERT OR REPLACE INTO lecture_halls_cache (code, id, name, data_json, updated_at)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (code, str(hall.get("id", "")), str(hall.get("name", code)), json.dumps(hall, ensure_ascii=False), now),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def replace_managers(self, managers: List[Dict[str, Any]]) -> None:
        now = utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM managers_cache;")
                for m in managers:
                    epc = (m.get("rfidCardEpc") or "").strip().upper() or None
                    hall_code = ((m.get("lectureHall") or {}).get("code") or "").strip().upper() or None
                    conn.execute(
                        """
                        INSERT INTO managers_cache (id, manager_code, rfid_card_epc, hall_code, data_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?);
                        """,
                        (
                            str(m.get("id", "")),
                            str(m.get("managerCode", "")).upper(),
                            epc,
                            hall_code,
                            json.dumps(m, ensure_ascii=False),
                            now,
                        ),
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def replace_teachers(self, teachers: List[Dict[str, Any]]) -> None:
        now = utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM teachers_cache;")
                for t in teachers:
                    conn.execute(
                        """
                        INSERT INTO teachers_cache (id, employee_code, status, data_json, updated_at)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (
                            str(t.get("id", "")),
                            str(t.get("employeeCode", "")).strip().upper(),
                            str(t.get("status", "active")),
                            json.dumps(t, ensure_ascii=False),
                            now,
                        ),
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def replace_equipments(self, equipments: List[Dict[str, Any]]) -> None:
        """Ghi đè cache thiết bị từ Server (CHỈ gọi khi sync_queue đã rỗng)."""
        now = utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM equipments_cache;")
                for eq in equipments:
                    epc = (eq.get("epc") or "").strip().upper()
                    if not epc:
                        continue
                    conn.execute(
                        """
                        INSERT INTO equipments_cache
                            (id, epc, name, type, room, lecture_hall_id, status, data_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            str(eq.get("id", "")),
                            epc,
                            str(eq.get("name", "")),
                            str(eq.get("type", "")),
                            eq.get("room"),
                            eq.get("lectureHallId"),
                            str(eq.get("status", "available")),
                            json.dumps(eq, ensure_ascii=False),
                            now,
                        ),
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def upsert_equipment(self, eq: Dict[str, Any]) -> None:
        if not eq or not eq.get("id") or not eq.get("epc"):
            return
        now = utc_now_iso()
        epc = str(eq["epc"]).strip().upper()
        eq_copy = dict(eq)
        eq_copy["epc"] = epc
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    INSERT OR REPLACE INTO equipments_cache
                        (id, epc, name, type, room, lecture_hall_id, status, data_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(eq_copy["id"]),
                        epc,
                        str(eq_copy.get("name", "")),
                        str(eq_copy.get("type", "")),
                        eq_copy.get("room"),
                        eq_copy.get("lectureHallId"),
                        str(eq_copy.get("status", "available")),
                        json.dumps(eq_copy, ensure_ascii=False),
                        now,
                    ),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def delete_equipment_cache(self, equipment_id: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM equipments_cache WHERE id = ?;", (equipment_id,))
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def replace_active_borrows(self, active_transactions: List[Dict[str, Any]]) -> None:
        """Đồng bộ danh sách lượt mượn đang ACTIVE từ Server (CHỈ gọi khi queue rỗng)."""
        now = utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM active_borrows_cache;")
                for tx in active_transactions:
                    teacher_id = tx.get("teacherId") or (tx.get("teacher") or {}).get("id")
                    if not teacher_id:
                        continue
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO active_borrows_cache
                            (teacher_id, tx_id, client_tx_id, lecture_hall_id, occurred_at, data_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            str(teacher_id),
                            tx.get("id"),
                            tx.get("clientTxId"),
                            tx.get("lectureHallId"),
                            str(tx.get("createdAt") or now),
                            json.dumps(tx, ensure_ascii=False),
                            now,
                        ),
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def set_active_borrow(self, teacher_id: str, tx_dict: Optional[Dict[str, Any]]) -> None:
        if not teacher_id:
            return
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                if not tx_dict:
                    conn.execute("DELETE FROM active_borrows_cache WHERE teacher_id = ?;", (teacher_id,))
                else:
                    now = utc_now_iso()
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO active_borrows_cache
                            (teacher_id, tx_id, client_tx_id, lecture_hall_id, occurred_at, data_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            str(teacher_id),
                            tx_dict.get("id"),
                            tx_dict.get("clientTxId"),
                            tx_dict.get("lectureHallId"),
                            str(tx_dict.get("createdAt") or now),
                            json.dumps(tx_dict, ensure_ascii=False),
                            now,
                        ),
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def clear_active_borrow(self, teacher_id: str) -> None:
        self.set_active_borrow(teacher_id, None)

    def replace_transactions_history(self, transactions: List[Dict[str, Any]], limit: int = 100) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                # Giữ lại các bản ghi offline chưa đồng bộ, thay thế các bản ghi từ server
                conn.execute("DELETE FROM transactions_history_cache WHERE is_offline = 0;")
                for tx in transactions[:limit]:
                    tx_id = str(tx.get("id", ""))
                    if not tx_id:
                        continue
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO transactions_history_cache
                            (id, lecture_hall_id, teacher_id, created_at, is_offline, data_json)
                        VALUES (?, ?, ?, ?, 0, ?);
                        """,
                        (
                            tx_id,
                            tx.get("lectureHallId"),
                            tx.get("teacherId"),
                            str(tx.get("createdAt") or utc_now_iso()),
                            json.dumps(tx, ensure_ascii=False),
                        ),
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    # ==========================================================================
    # ĐỌC TỪ LOCAL CACHE
    # ==========================================================================
    def get_lecture_hall_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        norm = code.strip().upper()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT data_json FROM lecture_halls_cache WHERE code = ?;", (norm,)).fetchone()
                return json.loads(row["data_json"]) if row else None
            finally:
                conn.close()

    def get_manager_by_rfid(self, epc: str) -> Optional[Dict[str, Any]]:
        norm = epc.strip().upper()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT data_json FROM managers_cache WHERE rfid_card_epc = ?;", (norm,)).fetchone()
                return json.loads(row["data_json"]) if row else None
            finally:
                conn.close()

    def get_managers(self) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT data_json FROM managers_cache ORDER BY manager_code ASC;").fetchall()
                return [json.loads(r["data_json"]) for r in rows]
            finally:
                conn.close()

    def get_teacher_by_code(self, employee_code: str) -> Optional[Dict[str, Any]]:
        norm = employee_code.strip().upper()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT data_json FROM teachers_cache WHERE employee_code = ? AND status = 'active';",
                    (norm,),
                ).fetchone()
                return json.loads(row["data_json"]) if row else None
            finally:
                conn.close()

    def get_teachers(self) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT data_json FROM teachers_cache WHERE status = 'active';").fetchall()
                return [json.loads(r["data_json"]) for r in rows]
            finally:
                conn.close()

    def get_equipment_by_epc(self, epc: str) -> Optional[Dict[str, Any]]:
        norm = epc.strip().upper()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT data_json FROM equipments_cache WHERE epc = ?;", (norm,)).fetchone()
                return json.loads(row["data_json"]) if row else None
            finally:
                conn.close()

    def get_equipment_by_id(self, equipment_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT data_json FROM equipments_cache WHERE id = ?;", (equipment_id,)).fetchone()
                return json.loads(row["data_json"]) if row else None
            finally:
                conn.close()

    def get_all_equipments(self) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT data_json FROM equipments_cache ORDER BY updated_at DESC;").fetchall()
                return [json.loads(r["data_json"]) for r in rows]
            finally:
                conn.close()

    def get_active_borrow(self, teacher_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT data_json FROM active_borrows_cache WHERE teacher_id = ?;", (teacher_id,)).fetchone()
                return json.loads(row["data_json"]) if row else None
            finally:
                conn.close()

    def get_transactions_history(self) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT data_json FROM transactions_history_cache ORDER BY created_at DESC LIMIT 100;"
                ).fetchall()
                return [json.loads(r["data_json"]) for r in rows]
            finally:
                conn.close()

    # ==========================================================================
    # HÀNG ĐỢI ĐỒNG BỘ (OUTBOX QUEUE)
    # ==========================================================================
    def enqueue(
        self,
        action_type: str,
        method: str,
        endpoint: str,
        payload: Optional[Dict[str, Any]] = None,
        client_tx_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
    ) -> int:
        cid = client_tx_id or str(uuid.uuid4())
        occ = occurred_at or utc_now_iso()
        now = utc_now_iso()
        payload_str = json.dumps(payload or {}, ensure_ascii=False)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO sync_queue
                        (client_tx_id, action_type, method, endpoint, payload_json, occurred_at, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?);
                    """,
                    (cid, action_type, method.upper(), endpoint, payload_str, occ, now),
                )
                row_id = cur.lastrowid
                if not row_id:
                    existing = conn.execute(
                        "SELECT id FROM sync_queue WHERE client_tx_id = ?;",
                        (cid,),
                    ).fetchone()
                    row_id = existing["id"] if existing else 0
                conn.execute("COMMIT;")
                return int(row_id)
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def get_pending_items(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM sync_queue WHERE status = 'PENDING' ORDER BY id ASC LIMIT ?;",
                    (limit,),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def mark_synced(self, queue_id: int) -> None:
        now = utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    UPDATE sync_queue
                    SET status = 'SYNCED', synced_at = ?, last_error = NULL
                    WHERE id = ?;
                    """,
                    (now, queue_id),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def mark_retry(self, queue_id: int, error_msg: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    UPDATE sync_queue
                    SET retry_count = retry_count + 1, last_error = ?
                    WHERE id = ?;
                    """,
                    (error_msg[:500], queue_id),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def mark_conflict(self, queue_id: int, error_msg: str) -> None:
        now = utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    UPDATE sync_queue
                    SET status = 'CONFLICT', retry_count = retry_count + 1, last_error = ?, synced_at = ?
                    WHERE id = ?;
                    """,
                    (error_msg[:500], now, queue_id),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def count_pending(self) -> int:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT COUNT(*) AS cnt FROM sync_queue WHERE status = 'PENDING';").fetchone()
                return int(row["cnt"]) if row else 0
            finally:
                conn.close()

    def get_queue_stats(self) -> Dict[str, int]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT status, COUNT(*) AS cnt FROM sync_queue GROUP BY status;").fetchall()
                stats = {"pending": 0, "synced": 0, "conflict": 0}
                for r in rows:
                    st = str(r["status"]).lower()
                    if st in stats:
                        stats[st] = int(r["cnt"])
                return stats
            finally:
                conn.close()

    def get_conflicts(self) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT * FROM sync_queue WHERE status = 'CONFLICT' ORDER BY id DESC;").fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def prune_synced(self, keep_days: int = 7) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                cur = conn.execute(
                    "DELETE FROM sync_queue WHERE status = 'SYNCED' AND synced_at IS NOT NULL AND synced_at < ?;",
                    (cutoff,),
                )
                deleted = cur.rowcount
                conn.execute("COMMIT;")
                return int(deleted)
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    # ==========================================================================
    # NGHIỆP VỤ OFFLINE NGUYÊN TỬ (ATOMIC LOCAL STATE + ENQUEUE)
    # ==========================================================================
    def record_offline_borrow(
        self,
        teacher: Dict[str, Any],
        equipments: List[Dict[str, Any]],
        lecture_hall_id: Optional[str] = None,
        client_tx_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Ghi nhận lượt MƯỢN khi mất kết nối trong cùng 1 SQLite transaction:
        1. Kiểm tra giáo viên chưa có lượt mượn active trong local cache.
        2. Kiểm tra tất cả thiết bị đang ở trạng thái 'available' trong local cache.
        3. Cập nhật lạc quan trạng thái thiết bị -> 'borrowed' & tạo active_borrows_cache.
        4. Đẩy lệnh POST /transactions/borrow vào sync_queue (kèm clientTxId + occurredAt).
        """
        teacher_id = str(teacher.get("id", "")).strip()
        if not teacher_id:
            raise OfflineBusinessError("Thiếu UUID giáo viên.")
        if not equipments:
            raise OfflineBusinessError("Danh sách thiết bị mượn rỗng.")

        cid = client_tx_id or str(uuid.uuid4())
        occ = occurred_at or utc_now_iso()
        now = utc_now_iso()
        eq_ids = [str(eq["id"]) for eq in equipments if eq.get("id")]

        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")

                # 1. Kiểm tra trùng client_tx_id (idempotent)
                dup_q = conn.execute("SELECT id FROM sync_queue WHERE client_tx_id = ?;", (cid,)).fetchone()
                if dup_q:
                    existing_active = conn.execute(
                        "SELECT data_json FROM active_borrows_cache WHERE teacher_id = ?;",
                        (teacher_id,),
                    ).fetchone()
                    conn.execute("COMMIT;")
                    if existing_active:
                        existing = json.loads(existing_active["data_json"])
                        if existing.get("clientTxId") == cid:
                            return existing
                    raise OfflineBusinessError("Mã giao dịch đã được sử dụng.")

                # 2. Kiểm tra giáo viên có lượt mượn đang active không
                active_row = conn.execute(
                    "SELECT tx_id FROM active_borrows_cache WHERE teacher_id = ?;",
                    (teacher_id,),
                ).fetchone()
                if active_row:
                    raise OfflineBusinessError(
                        f"Giáo viên \"{teacher.get('name', '')}\" đang có lượt mượn chưa hoàn trả (Offline Cache)."
                    )

                # 3. Kiểm tra & cập nhật từng thiết bị trong equipments_cache
                updated_eqs = []
                resolved_hall_id = lecture_hall_id
                for eq_id in eq_ids:
                    row = conn.execute("SELECT data_json, status, lecture_hall_id FROM equipments_cache WHERE id = ?;", (eq_id,)).fetchone()
                    if not row:
                        raise OfflineBusinessError(f"Thiết bị ({eq_id}) không có trong bộ đệm cục bộ.")
                    if row["status"] != "available":
                        eq_obj = json.loads(row["data_json"])
                        raise OfflineBusinessError(
                            f"Thiết bị '{eq_obj.get('name', eq_id)}' hiện không sẵn sàng ({row['status']})."
                        )
                    eq_obj = json.loads(row["data_json"])
                    if not resolved_hall_id:
                        resolved_hall_id = row["lecture_hall_id"] or eq_obj.get("lectureHallId")
                    if not resolved_hall_id or row["lecture_hall_id"] != resolved_hall_id:
                        raise OfflineBusinessError("Thiết bị không thuộc giảng đường của phiếu mượn.")
                    eq_obj["status"] = "borrowed"
                    updated_eqs.append(eq_obj)
                    conn.execute(
                        "UPDATE equipments_cache SET status = 'borrowed', data_json = ?, updated_at = ? WHERE id = ?;",
                        (json.dumps(eq_obj, ensure_ascii=False), now, eq_id),
                    )

                # 4. Tạo đối tượng Transaction chuẩn format Backend
                tx_dict = {
                    "id": cid,
                    "clientTxId": cid,
                    "teacherId": teacher_id,
                    "teacher": teacher,
                    "lectureHallId": resolved_hall_id,
                    "type": "borrow",
                    "status": "active",
                    "createdAt": occ,
                    "completedAt": None,
                    "offline": True,
                    "items": [
                        {
                            "id": str(uuid.uuid4()),
                            "equipmentId": eq_obj["id"],
                            "itemStatus": "borrowed",
                            "scannedAt": occ,
                            "equipment": eq_obj,
                        }
                        for eq_obj in updated_eqs
                    ],
                }

                # 5. Lưu active_borrows_cache & transactions_history_cache
                conn.execute(
                    """
                    INSERT OR REPLACE INTO active_borrows_cache
                        (teacher_id, tx_id, client_tx_id, lecture_hall_id, occurred_at, data_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (teacher_id, cid, cid, resolved_hall_id, occ, json.dumps(tx_dict, ensure_ascii=False), now),
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO transactions_history_cache
                        (id, lecture_hall_id, teacher_id, created_at, is_offline, data_json)
                    VALUES (?, ?, ?, ?, 1, ?);
                    """,
                    (cid, resolved_hall_id, teacher_id, occ, json.dumps(tx_dict, ensure_ascii=False)),
                )

                # 6. Đẩy vào hàng đợi đồng bộ FIFO
                payload: Dict[str, Any] = {
                    "teacherId": teacher_id,
                    "equipmentIds": eq_ids,
                    "clientTxId": cid,
                    "occurredAt": occ,
                }
                if resolved_hall_id:
                    payload["lectureHallId"] = resolved_hall_id

                conn.execute(
                    """
                    INSERT INTO sync_queue
                        (client_tx_id, action_type, method, endpoint, payload_json, occurred_at, status, created_at)
                    VALUES (?, 'BORROW', 'POST', '/transactions/borrow', ?, ?, 'PENDING', ?);
                    """,
                    (cid, json.dumps(payload, ensure_ascii=False), occ, now),
                )

                conn.execute("COMMIT;")
                return tx_dict
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def record_offline_return(
        self,
        teacher: Dict[str, Any],
        scanned_epc_list: List[str],
        client_tx_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
        allow_empty: bool = False,
        incidents: Optional[List[Dict[str, Any]]] = None,
        lecture_hall_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Ghi nhận lượt TRẢ khi mất kết nối trong cùng 1 SQLite transaction:
        1. Đối soát với active_borrows_cache (nếu có) -> xác định RETURNED / DAMAGED / LOST / MISSING / WRONG.
        2. Cập nhật trạng thái thiết bị trong equipments_cache tương ứng (returned->available, damaged/lost, missing->lost).
        3. Xóa active_borrows_cache của giáo viên.
        4. Đẩy 1 lệnh POST /transactions/return duy nhất vào sync_queue (FIFO), kèm incidents nếu có.
        """
        teacher_id = str(teacher.get("id", "")).strip()
        if not teacher_id:
            raise OfflineBusinessError("Thiếu UUID giáo viên.")
        norm_epcs = [str(e).strip().upper() for e in scanned_epc_list if str(e).strip()]

        t_name = str(teacher.get("name") or "").strip()
        t_code = str(teacher.get("employeeCode") or "").strip()
        default_reporter = f"{t_name} ({t_code})".strip() if t_code else (t_name or "Giảng viên")

        normalized_incidents: List[Dict[str, Any]] = []
        incident_map: Dict[str, Dict[str, Any]] = {}
        for inc in incidents or []:
            inc_epc = str(inc.get("epc") or "").strip().upper()
            if not inc_epc:
                continue
            inc_status = "lost" if str(inc.get("status") or "").lower() == "lost" else "damaged"
            inc_entry = {
                "epc": inc_epc,
                "status": inc_status,
                "reportedBy": str(inc.get("reportedBy") or default_reporter).strip(),
                "reason": str(
                    inc.get("reason")
                    or ("Báo mất khi trả" if inc_status == "lost" else "Báo hỏng khi trả")
                ).strip(),
            }
            if inc_epc in norm_epcs or inc_epc in incident_map:
                raise OfflineBusinessError("Mỗi thiết bị chỉ được chọn một trạng thái khi trả.")
            incident_map[inc_epc] = inc_entry
            normalized_incidents.append(inc_entry)

        if not norm_epcs and not normalized_incidents and not allow_empty:
            raise OfflineBusinessError("Danh sách thiết bị trả rỗng.")

        cid = client_tx_id or str(uuid.uuid4())
        occ = occurred_at or utc_now_iso()
        now = utc_now_iso()
        scanned_set = set(norm_epcs)

        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")

                active_row = conn.execute(
                    "SELECT tx_id, data_json FROM active_borrows_cache WHERE teacher_id = ?;",
                    (teacher_id,),
                ).fetchone()

                result_items: List[Dict[str, Any]] = []
                borrowed_epc_map: Dict[str, Dict[str, Any]] = {}
                hall_id = None
                tx_id = cid

                if active_row:
                    active_tx = json.loads(active_row["data_json"])
                    expected = {
                        (item.get("equipment", {}).get("epc") or "").strip().upper()
                        for item in active_tx.get("items", [])
                    }
                    if not incident_map.keys() <= expected or not expected.intersection(scanned_set | incident_map.keys()):
                        raise OfflineBusinessError("Kiểm tra lại danh sách thiết bị thuộc phiếu mượn.")
                    tx_id = active_tx.get("id") or cid
                    hall_id = active_tx.get("lectureHallId")
                    if lecture_hall_id and hall_id and str(hall_id) != str(lecture_hall_id):
                        raise OfflineBusinessError(
                            "Phiếu mượn này thuộc giảng đường khác, bắt buộc phải hoàn trả tại đúng tòa nhà đã mượn."
                        )
                    for item in active_tx.get("items") or []:
                        eq = item.get("equipment") or {}
                        epc = (eq.get("epc") or "").strip().upper()
                        borrowed_epc_map[epc] = item
                        if epc in scanned_set:
                            item["itemStatus"] = "returned"
                            eq["status"] = "available"
                            eq["reportedBy"] = None
                            eq["reportedAt"] = None
                            eq["reportReason"] = None
                            conn.execute(
                                "UPDATE equipments_cache SET status = 'available', data_json = ?, updated_at = ? WHERE epc = ?;",
                                (json.dumps(eq, ensure_ascii=False), now, epc),
                            )
                        elif epc in incident_map:
                            inc = incident_map[epc]
                            inc_status = inc["status"]
                            item["itemStatus"] = inc_status
                            eq["status"] = inc_status
                            eq["reportedBy"] = inc["reportedBy"]
                            eq["reportedAt"] = occ
                            eq["reportReason"] = inc["reason"]
                            conn.execute(
                                "UPDATE equipments_cache SET status = ?, data_json = ?, updated_at = ? WHERE epc = ?;",
                                (inc_status, json.dumps(eq, ensure_ascii=False), now, epc),
                            )
                        else:
                            item["itemStatus"] = "missing"
                            eq["status"] = "lost"
                            eq["reportedBy"] = default_reporter
                            eq["reportedAt"] = occ
                            eq["reportReason"] = "Trả thiếu thiết bị khi hoàn trả"
                            conn.execute(
                                "UPDATE equipments_cache SET status = 'lost', data_json = ?, updated_at = ? WHERE epc = ?;",
                                (json.dumps(eq, ensure_ascii=False), now, epc),
                            )
                        result_items.append(item)

                    for epc in norm_epcs:
                        if epc not in borrowed_epc_map:
                            row = conn.execute("SELECT data_json FROM equipments_cache WHERE epc = ?;", (epc,)).fetchone()
                            wrong_eq = json.loads(row["data_json"]) if row else {"epc": epc, "name": epc}
                            result_items.append({
                                "id": str(uuid.uuid4()),
                                "equipmentId": wrong_eq.get("id"),
                                "itemStatus": "wrong",
                                "scannedAt": occ,
                                "equipment": wrong_eq,
                            })
                else:
                    # Trường hợp Kiosk chưa kịp cache active borrow (vd mượn ở Kiosk khác trước khi mất mạng):
                    # Vẫn cho ghi nhận trả và cập nhật trạng thái cục bộ để đồng bộ đối soát sau.
                    for epc in norm_epcs:
                        row = conn.execute("SELECT data_json FROM equipments_cache WHERE epc = ?;", (epc,)).fetchone()
                        if row:
                            eq = json.loads(row["data_json"])
                            hall_id = hall_id or eq.get("lectureHallId")
                            eq["status"] = "available"
                            eq["reportedBy"] = None
                            eq["reportedAt"] = None
                            eq["reportReason"] = None
                            conn.execute(
                                "UPDATE equipments_cache SET status = 'available', data_json = ?, updated_at = ? WHERE epc = ?;",
                                (json.dumps(eq, ensure_ascii=False), now, epc),
                            )
                        else:
                            eq = {"epc": epc, "name": epc}
                        result_items.append({
                            "id": str(uuid.uuid4()),
                            "equipmentId": eq.get("id"),
                            "itemStatus": "returned",
                            "scannedAt": occ,
                            "equipment": eq,
                        })

                    for inc_epc, inc in incident_map.items():
                        inc_status = inc["status"]
                        row = conn.execute("SELECT data_json FROM equipments_cache WHERE epc = ?;", (inc_epc,)).fetchone()
                        if row:
                            eq = json.loads(row["data_json"])
                            hall_id = hall_id or eq.get("lectureHallId")
                            eq["status"] = inc_status
                            eq["reportedBy"] = inc["reportedBy"]
                            eq["reportedAt"] = occ
                            eq["reportReason"] = inc["reason"]
                            conn.execute(
                                "UPDATE equipments_cache SET status = ?, data_json = ?, updated_at = ? WHERE epc = ?;",
                                (inc_status, json.dumps(eq, ensure_ascii=False), now, inc_epc),
                            )

                tx_result: Dict[str, Any] = {
                    "id": tx_id,
                    "returnClientTxId": cid,
                    "teacherId": teacher_id,
                    "teacher": teacher,
                    "lectureHallId": hall_id,
                    "type": "borrow",
                    "status": "completed",
                    "createdAt": occ,
                    "completedAt": occ,
                    "offline": True,
                    "items": result_items,
                }
                if not active_row and normalized_incidents:
                    tx_result["reportedIncidentsCount"] = len(normalized_incidents)

                # Xóa khỏi active_borrows_cache & cập nhật lịch sử offline
                conn.execute("DELETE FROM active_borrows_cache WHERE teacher_id = ?;", (teacher_id,))
                conn.execute(
                    """
                    INSERT OR REPLACE INTO transactions_history_cache
                        (id, lecture_hall_id, teacher_id, created_at, is_offline, data_json)
                    VALUES (?, ?, ?, ?, 1, ?);
                    """,
                    (tx_id, hall_id, teacher_id, occ, json.dumps(tx_result, ensure_ascii=False)),
                )

                # Đẩy 1 lệnh duy nhất vào sync_queue
                payload: Dict[str, Any] = {
                    "teacherId": teacher_id,
                    "scannedEpcList": norm_epcs,
                    "clientTxId": cid,
                    "occurredAt": occ,
                }
                if active_row:
                    payload["borrowRef"] = active_tx.get("clientTxId") or tx_id
                if normalized_incidents:
                    payload["incidents"] = normalized_incidents
                if lecture_hall_id:
                    payload["lectureHallId"] = lecture_hall_id
                conn.execute(
                    """
                    INSERT OR IGNORE INTO sync_queue
                        (client_tx_id, action_type, method, endpoint, payload_json, occurred_at, status, created_at)
                    VALUES (?, 'RETURN', 'POST', '/transactions/return', ?, ?, 'PENDING', ?);
                    """,
                    (cid, json.dumps(payload, ensure_ascii=False), occ, now),
                )

                conn.execute("COMMIT;")
                return tx_result
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def record_offline_create_equipment(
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
        norm_epc = epc.strip().upper()
        new_id = eq_id or str(uuid.uuid4())
        occ = utc_now_iso()
        now = occ
        cid = str(uuid.uuid4())

        payload: Dict[str, Any] = {
            "id": new_id,
            "epc": norm_epc,
            "name": name.strip(),
            "type": eq_type,
        }
        if lecture_hall_id:
            payload["lectureHallId"] = lecture_hall_id
        if created_by_manager_id:
            payload["createdByManagerId"] = created_by_manager_id
        if room:
            payload["room"] = room
        if notes:
            payload["notes"] = notes

        eq_obj = dict(payload)
        eq_obj["status"] = "available"
        eq_obj["createdAt"] = now
        eq_obj["offline"] = True

        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                dup = conn.execute("SELECT name FROM equipments_cache WHERE epc = ?;", (norm_epc,)).fetchone()
                if dup:
                    raise OfflineBusinessError(f"Thẻ RFID [{norm_epc}] đã tồn tại cho thiết bị '{dup['name']}'.")

                conn.execute(
                    """
                    INSERT INTO equipments_cache
                        (id, epc, name, type, room, lecture_hall_id, status, data_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'available', ?, ?);
                    """,
                    (
                        new_id,
                        norm_epc,
                        eq_obj["name"],
                        eq_type,
                        room,
                        lecture_hall_id,
                        json.dumps(eq_obj, ensure_ascii=False),
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO sync_queue
                        (client_tx_id, action_type, method, endpoint, payload_json, occurred_at, status, created_at)
                    VALUES (?, 'CREATE_EQUIPMENT', 'POST', '/equipments', ?, ?, 'PENDING', ?);
                    """,
                    (cid, json.dumps(payload, ensure_ascii=False), occ, now),
                )
                conn.execute("COMMIT;")
                return eq_obj
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def record_offline_update_equipment(self, equipment_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        occ = utc_now_iso()
        now = occ
        cid = str(uuid.uuid4())
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                row = conn.execute("SELECT data_json FROM equipments_cache WHERE id = ?;", (equipment_id,)).fetchone()
                if not row:
                    raise OfflineBusinessError("Không tìm thấy thiết bị trong bộ đệm cục bộ để sửa.")
                eq_obj = json.loads(row["data_json"])
                if data.get("status") == "borrowed" or (
                    eq_obj.get("status") == "borrowed" and (
                        "status" in data or any(
                            key in data and data[key] != eq_obj.get(key) for key in ("epc", "lectureHallId")
                        )
                    )
                ):
                    raise OfflineBusinessError("Không thể thay đổi thông tin mượn ngoài phiếu mượn.")
                eq_obj.update(data)
                eq_obj["offline"] = True
                conn.execute(
                    """
                    UPDATE equipments_cache
                    SET name = ?, type = ?, room = ?, status = ?, data_json = ?, updated_at = ?
                    WHERE id = ?;
                    """,
                    (
                        str(eq_obj.get("name", "")),
                        str(eq_obj.get("type", "")),
                        eq_obj.get("room"),
                        str(eq_obj.get("status", "available")),
                        json.dumps(eq_obj, ensure_ascii=False),
                        now,
                        equipment_id,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO sync_queue
                        (client_tx_id, action_type, method, endpoint, payload_json, occurred_at, status, created_at)
                    VALUES (?, 'UPDATE_EQUIPMENT', 'PATCH', ?, ?, ?, 'PENDING', ?);
                    """,
                    (cid, f"/equipments/{equipment_id}", json.dumps(data, ensure_ascii=False), occ, now),
                )
                conn.execute("COMMIT;")
                return eq_obj
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def record_offline_delete_equipment(self, equipment_id: str) -> None:
        occ = utc_now_iso()
        now = occ
        cid = str(uuid.uuid4())
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                row = conn.execute(
                    "SELECT name, status FROM equipments_cache WHERE id = ?;",
                    (equipment_id,),
                ).fetchone()
                if row and row["status"] == "borrowed":
                    raise OfflineBusinessError(
                        f"Không thể xóa thiết bị '{row['name']}' vì đang được mượn."
                    )
                conn.execute("DELETE FROM equipments_cache WHERE id = ?;", (equipment_id,))
                conn.execute(
                    """
                    INSERT INTO sync_queue
                        (client_tx_id, action_type, method, endpoint, payload_json, occurred_at, status, created_at)
                    VALUES (?, 'DELETE_EQUIPMENT', 'DELETE', ?, '{}', ?, 'PENDING', ?);
                    """,
                    (cid, f"/equipments/{equipment_id}", occ, now),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()
