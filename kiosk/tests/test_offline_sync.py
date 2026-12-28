#!/usr/bin/env python3
"""
Kiểm thử toàn diện cơ chế Bộ đệm Offline (SQLite WAL) & Đồng bộ FIFO
giữa Kiosk và NestJS Backend / PostgreSQL.

Tương thích Python 3.6+ (Jetson Nano) và Python 3.12+ (Laptop).
"""

import os
import sys
import json
import uuid
import shutil
import tempfile
import unittest
from typing import Dict, Any, List

KIOSK_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from core.offline_store import OfflineStore, OfflineBusinessError, utc_now_iso
from core.api_client import KioskAPIClient, BackendAPIError, NetworkConnectionError
from core.data_manager import KioskDataManager


class MockAPIClient:
    """Mock APIClient giả lập rớt mạng, nghẽn mạng giữa response, xung đột 4xx, và khôi phục mạng."""
    def __init__(self):
        self.base_url = "http://mock-backend:3000/api"
        self.online = True
        self.drop_after_commit = False
        self.calls: List[Dict[str, Any]] = []
        self.halls = [{"id": "hall-1", "code": "GDA", "name": "Giảng đường A"}]
        self.managers = [{
            "id": "mgr-1",
            "managerCode": "CB001",
            "fullName": "Quản Lý GDA",
            "rfidCardEpc": "EPC-MGR-001",
            "lectureHallId": "hall-1",
            "lectureHall": {"id": "hall-1", "code": "GDA", "name": "Giảng đường A"},
        }]
        self.teachers = [{
            "id": "11111111-1111-4111-8111-111111111111",
            "employeeCode": "GVABC",
            "name": "Tuấn Minh",
            "status": "active",
            "role": "teacher",
        }]
        self.equipments: Dict[str, Dict[str, Any]] = {
            "22222222-2222-4222-8222-222222222222": {
                "id": "22222222-2222-4222-8222-222222222222",
                "epc": "EPC-MICRO-001",
                "name": "Micro #1",
                "type": "Microphone",
                "room": "101",
                "lectureHallId": "hall-1",
                "status": "available",
            }
        }
        self.active_txs: Dict[str, Dict[str, Any]] = {}
        self.committed_cids: Dict[str, Dict[str, Any]] = {}
        self.force_conflict_endpoints: Dict[str, str] = {}

    def check_health(self) -> bool:
        return self.online

    def try_rediscover_backend(self):
        return self.base_url if self.online else None

    def _ensure_online(self):
        if not self.online:
            raise NetworkConnectionError("Simulated network outage")

    def get_lecture_hall_by_code(self, code: str):
        self._ensure_online()
        for h in self.halls:
            if h["code"] == code.upper():
                return h
        return None

    def get_managers(self):
        self._ensure_online()
        return list(self.managers)

    def get_manager_by_rfid(self, epc: str):
        self._ensure_online()
        for m in self.managers:
            if (m.get("rfidCardEpc") or "").upper() == epc.upper():
                return m
        return None

    def get_teachers(self, status=None):
        self._ensure_online()
        return list(self.teachers)

    def get_teacher_by_code(self, code: str):
        self._ensure_online()
        for t in self.teachers:
            if t["employeeCode"].upper() == code.upper():
                return t
        return None

    def get_all_equipments(self):
        self._ensure_online()
        return [dict(v) for v in self.equipments.values()]

    def get_equipment_by_epc(self, epc: str):
        self._ensure_online()
        for eq in self.equipments.values():
            if eq["epc"].upper() == epc.upper():
                return dict(eq)
        return None

    def get_active_transactions(self):
        self._ensure_online()
        return list(self.active_txs.values())

    def get_active_borrow(self, teacher_id: str):
        self._ensure_online()
        return self.active_txs.get(teacher_id)

    def get_transactions(self):
        self._ensure_online()
        return list(self.active_txs.values())

    def borrow_equipments(self, teacher_id, equipment_ids, lecture_hall_id=None, client_tx_id=None, occurred_at=None):
        self._ensure_online()
        if client_tx_id and client_tx_id in self.committed_cids:
            return self.committed_cids[client_tx_id]
        if teacher_id in self.active_txs:
            raise BackendAPIError("Giáo viên đang có lượt mượn chưa hoàn trả.", 400)
        items = []
        for eid in equipment_ids:
            eq = self.equipments.get(eid)
            if not eq or eq["status"] != "available":
                raise BackendAPIError("Thiết bị không sẵn sàng", 400)
            eq["status"] = "borrowed"
            items.append({"equipment": dict(eq), "itemStatus": "borrowed"})
        tx = {
            "id": str(uuid.uuid4()),
            "clientTxId": client_tx_id,
            "teacherId": teacher_id,
            "lectureHallId": lecture_hall_id or "hall-1",
            "status": "active",
            "createdAt": occurred_at or utc_now_iso(),
            "items": items,
        }
        self.active_txs[teacher_id] = tx
        if client_tx_id:
            self.committed_cids[client_tx_id] = tx
        self.calls.append({"action": "BORROW", "cid": client_tx_id})
        if self.drop_after_commit:
            self.online = False
            raise NetworkConnectionError("Connection dropped right after DB commit!")
        return tx

    def return_equipments(self, teacher_id, scanned_epc_list, client_tx_id=None, occurred_at=None, incidents=None, lecture_hall_id=None):
        self._ensure_online()
        if client_tx_id and client_tx_id in self.committed_cids:
            return self.committed_cids[client_tx_id]
        tx = self.active_txs.get(teacher_id)
        if not tx:
            raise BackendAPIError("No active borrow transaction found", 404)
        if lecture_hall_id and tx.get("lectureHallId") and tx["lectureHallId"] != lecture_hall_id:
            raise BackendAPIError("Phiếu mượn thuộc giảng đường khác.", 400)
        self.active_txs.pop(teacher_id, None)
        scanned_set = {e.strip().upper() for e in (scanned_epc_list or [])}
        inc_map = {
            str(i.get("epc", "")).strip().upper(): i
            for i in (incidents or [])
            if i.get("epc")
        }
        event_time = occurred_at or utc_now_iso()
        for it in tx["items"]:
            epc = it["equipment"]["epc"].strip().upper()
            eq = self.equipments[it["equipment"]["id"]]
            if epc in scanned_set:
                it["itemStatus"] = "returned"
                eq["status"] = "available"
                eq["reportedBy"] = None
                eq["reportedAt"] = None
                eq["reportReason"] = None
            elif epc in inc_map:
                inc = inc_map[epc]
                st = "lost" if inc.get("status") == "lost" else "damaged"
                it["itemStatus"] = st
                eq["status"] = st
                eq["reportedBy"] = inc.get("reportedBy")
                eq["reportedAt"] = event_time
                eq["reportReason"] = inc.get("reason")
            else:
                it["itemStatus"] = "missing"
                eq["status"] = "lost"
                eq["reportedBy"] = "Giảng viên"
                eq["reportedAt"] = event_time
                eq["reportReason"] = "Trả thiếu thiết bị khi hoàn trả"
            it["equipment"] = dict(eq)
        tx["status"] = "completed"
        tx["returnClientTxId"] = client_tx_id
        tx["completedAt"] = event_time
        if client_tx_id:
            self.committed_cids[client_tx_id] = tx
        self.calls.append({"action": "RETURN", "cid": client_tx_id})
        return tx

    def replay_request(self, method: str, endpoint: str, payload=None):
        self._ensure_online()
        payload = payload or {}
        if endpoint in self.force_conflict_endpoints:
            raise BackendAPIError(self.force_conflict_endpoints[endpoint], 400)

        if method == "POST" and endpoint == "/transactions/borrow":
            return self.borrow_equipments(
                payload["teacherId"],
                payload["equipmentIds"],
                payload.get("lectureHallId"),
                payload.get("clientTxId"),
                payload.get("occurredAt"),
            )
        elif method == "POST" and endpoint == "/transactions/return":
            return self.return_equipments(
                payload["teacherId"],
                payload["scannedEpcList"],
                payload.get("clientTxId"),
                payload.get("occurredAt"),
                payload.get("incidents"),
                payload.get("lectureHallId"),
            )
        elif method == "POST" and endpoint == "/equipments":
            eid = payload.get("id") or str(uuid.uuid4())
            if eid not in self.equipments:
                eq = {
                    "id": eid,
                    "epc": payload["epc"],
                    "name": payload["name"],
                    "type": payload["type"],
                    "room": payload.get("room"),
                    "lectureHallId": payload.get("lectureHallId", "hall-1"),
                    "status": "available",
                }
                self.equipments[eid] = eq
            self.calls.append({"action": "CREATE_EQUIPMENT", "id": eid})
            return self.equipments[eid]
        elif method == "PATCH" and endpoint.startswith("/equipments/"):
            eid = endpoint.split("/")[-1]
            if eid not in self.equipments:
                raise BackendAPIError("Not found", 404)
            self.equipments[eid].update(payload)
            self.calls.append({"action": "UPDATE_EQUIPMENT", "id": eid})
            return self.equipments[eid]
        elif method == "DELETE" and endpoint.startswith("/equipments/"):
            eid = endpoint.split("/")[-1]
            if eid not in self.equipments:
                raise BackendAPIError("Not found", 404)
            self.equipments.pop(eid)
            self.calls.append({"action": "DELETE_EQUIPMENT", "id": eid})
            return {"success": True}
        raise AssertionError(f"Unexpected replay: {method} {endpoint}")


class TestOfflineSyncArchitecture(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="kiosk_offline_test_")
        self.db_path = os.path.join(self.tmp_dir, "offline_store.db")
        self.store = OfflineStore(db_path=self.db_path)
        self.mock_api = MockAPIClient()
        self.dm = KioskDataManager(
            api_client=self.mock_api,
            store=self.store,
            hall_code="GDA",
            auto_start_worker=False,
        )
        self.dm.refresh_caches_from_server(force=True)

    def tearDown(self):
        self.dm.stop_sync_worker()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_offline_borrow_return_create_and_fifo_sync(self):
        # 1. Cắt mạng hoàn toàn
        self.mock_api.online = False
        self.dm.run_sync_cycle()
        self.assertFalse(self.dm.is_online)

        # Kiểm tra Manager RFID & Hall vẫn hoạt động offline
        hall = self.dm.get_lecture_hall_by_code("GDA")
        self.assertIsNotNone(hall)
        mgr = self.dm.get_manager_by_rfid("EPC-MGR-001")
        self.assertEqual(mgr["managerCode"], "CB001")

        teacher = self.mock_api.teachers[0]
        eq = self.dm.get_equipment_by_epc("EPC-MICRO-001")
        self.assertEqual(eq["status"], "available")

        # 2. Mượn offline -> thành công, trạng thái thiết bị chuyển 'borrowed'
        res_borrow = self.dm.borrow_equipments(teacher, [eq], "hall-1")
        self.assertTrue(res_borrow.get("offline"))
        self.assertEqual(self.store.count_pending(), 1)
        self.assertEqual(self.dm.get_equipment_by_epc("EPC-MICRO-001")["status"], "borrowed")

        # Mượn trùng khi đang giữ đồ offline -> chặn ngay
        with self.assertRaises(OfflineBusinessError):
            self.dm.borrow_equipments(teacher, [eq], "hall-1")

        # 3. Trả ngay lúc vẫn mất mạng -> đối soát chuẩn với active_borrows_cache
        active = self.dm.get_active_borrow(teacher["id"])
        self.assertIsNotNone(active)
        self.assertEqual(len(active["items"]), 1)

        res_return = self.dm.return_equipments(teacher, ["EPC-MICRO-001"])
        self.assertTrue(res_return.get("offline"))
        self.assertEqual(res_return["items"][0]["itemStatus"], "returned")
        self.assertEqual(self.dm.get_equipment_by_epc("EPC-MICRO-001")["status"], "available")
        self.assertIsNone(self.dm.get_active_borrow(teacher["id"]))
        self.assertEqual(self.store.count_pending(), 2)

        # 4. Quản lý tạo thiết bị mới offline, rồi giáo viên mượn chính thiết bị đó ngay lúc offline
        new_eq = self.dm.create_equipment(
            epc="EPC-HDMI-NEW",
            name="HDMI Phòng 305",
            eq_type="HDMI",
            lecture_hall_id="hall-1",
            room="305",
        )
        self.assertTrue(new_eq.get("offline"))
        res_borrow_new = self.dm.borrow_equipments(teacher, [new_eq], "hall-1")
        self.assertTrue(res_borrow_new.get("offline"))
        self.assertEqual(self.store.count_pending(), 4)

        # 5. Có mạng trở lại -> SyncWorker đẩy toàn bộ 4 lệnh theo đúng thứ tự FIFO!
        self.mock_api.online = True
        snap = self.dm.run_sync_cycle()
        self.assertTrue(snap["online"])
        self.assertEqual(snap["pending"], 0)
        self.assertEqual(snap["conflict"], 0)
        self.assertEqual(snap["synced"], 4)

        # Xác minh thứ tự đẩy lên server: BORROW -> RETURN -> CREATE_EQUIPMENT -> BORROW
        actions = [c["action"] for c in self.mock_api.calls]
        self.assertEqual(actions, ["BORROW", "RETURN", "CREATE_EQUIPMENT", "BORROW"])
        # Xác minh trên server: HDMI mới đang borrowed, Micro #1 đã returned về available
        self.assertEqual(self.mock_api.equipments[new_eq["id"]]["status"], "borrowed")
        self.assertEqual(self.mock_api.equipments[eq["id"]]["status"], "available")

    def test_mid_response_drop_is_idempotent(self):
        teacher = self.mock_api.teachers[0]
        eq = self.dm.get_equipment_by_epc("EPC-MICRO-001")

        # Giả lập: gửi online -> Server ĐÃ commit, nhưng rớt mạng ngay trước khi response về Kiosk!
        self.mock_api.drop_after_commit = True
        res = self.dm.borrow_equipments(teacher, [eq], "hall-1")
        self.assertTrue(res.get("offline"))
        self.assertEqual(self.store.count_pending(), 1)
        self.assertEqual(len(self.mock_api.calls), 1)

        # Mạng thông lại -> SyncWorker gửi lại đúng clientTxId đó -> Server replay idempotent, KHÔNG lỗi 400!
        self.mock_api.drop_after_commit = False
        self.mock_api.online = True
        snap = self.dm.run_sync_cycle()
        self.assertEqual(snap["pending"], 0)
        self.assertEqual(snap["conflict"], 0)
        self.assertEqual(snap["synced"], 1)
        # Vẫn chỉ có đúng 1 active transaction trên server
        self.assertIn(teacher["id"], self.mock_api.active_txs)

    def test_business_conflict_does_not_jam_queue(self):
        self.mock_api.online = False
        self.dm.run_sync_cycle()

        teacher = self.mock_api.teachers[0]
        eq = self.dm.get_equipment_by_epc("EPC-MICRO-001")
        self.dm.borrow_equipments(teacher, [eq], "hall-1")
        new_eq = self.dm.create_equipment("EPC-REM-999", "Remote X", "Remote", "hall-1")

        # Ép lệnh BORROW bị xung đột 400 trên Server, còn CREATE_EQUIPMENT phải vẫn sync được!
        self.mock_api.force_conflict_endpoints["/transactions/borrow"] = "Conflict test"
        self.mock_api.online = True
        snap = self.dm.run_sync_cycle()
        self.assertEqual(snap["pending"], 0)
        self.assertEqual(snap["conflict"], 1)
        self.assertEqual(snap["synced"], 1)
        self.assertIn(new_eq["id"], self.mock_api.equipments)

    def test_offline_return_with_incidents_and_missing_is_atomic(self):
        # Thêm 2 thiết bị nữa rồi kéo cache
        eq2_id = "33333333-3333-4333-8333-333333333333"
        eq3_id = "44444444-4444-4444-8444-444444444444"
        self.mock_api.equipments[eq2_id] = {
            "id": eq2_id,
            "epc": "EPC-HDMI-002",
            "name": "HDMI #2",
            "type": "HDMI",
            "room": "101",
            "lectureHallId": "hall-1",
            "status": "available",
        }
        self.mock_api.equipments[eq3_id] = {
            "id": eq3_id,
            "epc": "EPC-REM-003",
            "name": "Remote #3",
            "type": "Remote",
            "room": None,
            "lectureHallId": "hall-1",
            "status": "available",
        }
        self.dm.refresh_caches_from_server(force=True)

        # Ngắt mạng
        self.mock_api.online = False
        self.dm.run_sync_cycle()
        teacher = self.mock_api.teachers[0]
        eq1 = self.dm.get_equipment_by_epc("EPC-MICRO-001")
        eq2 = self.dm.get_equipment_by_epc("EPC-HDMI-002")
        eq3 = self.dm.get_equipment_by_epc("EPC-REM-003")

        # Mượn 3 thiết bị offline
        self.dm.borrow_equipments(teacher, [eq1, eq2, eq3], "hall-1")
        self.assertEqual(self.store.count_pending(), 1)

        # Trả offline: eq1 returned, eq2 damaged, eq3 missing
        res_ret = self.dm.return_equipments(
            teacher,
            ["EPC-MICRO-001"],
            incidents=[
                {
                    "epc": "EPC-HDMI-002",
                    "status": "damaged",
                    "reportedBy": "Tuấn Minh (GVABC)",
                    "reason": "Báo hỏng khi trả",
                }
            ],
        )
        # Chỉ sinh 1 lệnh RETURN duy nhất (tổng hàng đợi = BORROW + RETURN = 2)
        self.assertEqual(self.store.count_pending(), 2)
        pending_items = self.store.get_pending_items()
        self.assertEqual([it["action_type"] for it in pending_items], ["BORROW", "RETURN"])

        statuses = {it["equipment"]["epc"]: it["itemStatus"] for it in res_ret["items"]}
        self.assertEqual(statuses["EPC-MICRO-001"], "returned")
        self.assertEqual(statuses["EPC-HDMI-002"], "damaged")
        self.assertEqual(statuses["EPC-REM-003"], "missing")

        # Kiểm tra cache cục bộ
        self.assertEqual(self.dm.get_equipment_by_epc("EPC-MICRO-001")["status"], "available")
        cached_eq2 = self.dm.get_equipment_by_epc("EPC-HDMI-002")
        self.assertEqual(cached_eq2["status"], "damaged")
        self.assertEqual(cached_eq2["reportedBy"], "Tuấn Minh (GVABC)")
        self.assertEqual(cached_eq2["reportReason"], "Báo hỏng khi trả")
        cached_eq3 = self.dm.get_equipment_by_epc("EPC-REM-003")
        self.assertEqual(cached_eq3["status"], "lost")
        self.assertEqual(cached_eq3["reportReason"], "Trả thiếu thiết bị khi hoàn trả")

        # Sync lên server
        self.mock_api.online = True
        snap = self.dm.run_sync_cycle()
        self.assertEqual(snap["pending"], 0)
        self.assertEqual(snap["conflict"], 0)
        self.assertEqual(snap["synced"], 2)
        self.assertEqual(self.mock_api.equipments[eq1["id"]]["status"], "available")
        self.assertEqual(self.mock_api.equipments[eq2["id"]]["status"], "damaged")
        self.assertEqual(self.mock_api.equipments[eq2["id"]]["reportedBy"], "Tuấn Minh (GVABC)")
        self.assertEqual(self.mock_api.equipments[eq3["id"]]["status"], "lost")
        self.assertEqual(self.mock_api.equipments[eq3["id"]]["reportReason"], "Trả thiếu thiết bị khi hoàn trả")

    def test_offline_delete_borrowed_equipment_rejected(self):
        self.mock_api.online = False
        self.dm.run_sync_cycle()
        teacher = self.mock_api.teachers[0]
        eq = self.dm.get_equipment_by_epc("EPC-MICRO-001")
        self.dm.borrow_equipments(teacher, [eq], "hall-1")
        with self.assertRaises(OfflineBusinessError):
            self.dm.delete_equipment(eq["id"])

    def test_offline_return_wrong_hall_rejected(self):
        self.mock_api.online = False
        self.dm.run_sync_cycle()
        teacher = self.mock_api.teachers[0]
        eq = self.dm.get_equipment_by_epc("EPC-MICRO-001")
        self.dm.borrow_equipments(teacher, [eq], "hall-1")
        with self.assertRaises(OfflineBusinessError):
            self.dm.return_equipments(teacher, ["EPC-MICRO-001"], lecture_hall_id="hall-2")


def run_live_backend_e2e_test():
    """
    Kiểm thử E2E thật với NestJS Backend + PostgreSQL đang chạy ở BACKEND_URL.
    Tạo dữ liệu test tạm thời -> kéo cache -> ngắt kết nối (URL giả) -> mượn/trả offline ->
    nối lại URL thật -> sync -> kiểm chứng dữ liệu trong PostgreSQL -> dọn dẹp sạch dữ liệu test!
    """
    from core.config import BACKEND_URL
    live_url = BACKEND_URL
    probe = KioskAPIClient(base_url=live_url)
    if not probe.check_health():
        print(f"⚠️ [LIVE E2E] Backend chưa chạy ở {live_url}, bỏ qua phần live E2E.")
        return

    print(f"\n🚀 [LIVE E2E] Bắt đầu kiểm thử E2E Offline -> Online Sync với {live_url}...")
    tmp_dir = tempfile.mkdtemp(prefix="kiosk_live_e2e_")
    created_eq_id = None
    created_teacher_id = None
    try:
        halls = probe.get_lecture_halls()
        assert len(halls) > 0, "Cần ít nhất 1 giảng đường trong DB"
        hall_id = halls[0]["id"]
        hall_code = halls[0]["code"]

        # Tạo giáo viên test tạm (hoặc không có ảnh vẫn tạo qua POST /teachers)
        test_code = f"GVSYNC{str(uuid.uuid4())[:6].upper()}"
        teacher = probe.create_teacher(
            employee_code=test_code,
            name="Test Offline Sync Teacher",
            department="Test",
        )
        created_teacher_id = teacher["id"]

        # Tạo thiết bị test tạm
        test_epc = f"EPC-SYNC-{str(uuid.uuid4())[:8].upper()}"
        eq_id = str(uuid.uuid4())
        eq = probe.create_equipment(
            epc=test_epc,
            name="Thiết Bị Test Sync",
            eq_type="Microphone",
            lecture_hall_id=hall_id,
            eq_id=eq_id,
        )
        created_eq_id = eq["id"]
        assert created_eq_id == eq_id, "Backend phải giữ nguyên UUID do Kiosk cấp"

        # Khởi tạo KioskDataManager & đồng bộ cache từ server
        store = OfflineStore(db_path=os.path.join(tmp_dir, "live.db"))
        api = KioskAPIClient(base_url=live_url)
        dm = KioskDataManager(api_client=api, store=store, hall_code=hall_code, auto_start_worker=False)
        assert dm.refresh_caches_from_server(force=True)

        # NGẮT KẾT NỐI: trỏ sang cổng chết
        api.set_base_url("http://127.0.0.1:39999/api")
        dm.run_sync_cycle()
        assert not dm.is_online, "Phải chuyển sang Offline!"

        # Thực hiện MƯỢN offline + TRẢ offline liên tiếp
        cached_eq = dm.get_equipment_by_epc(test_epc)
        assert cached_eq is not None and cached_eq["status"] == "available"

        borrow_res = dm.borrow_equipments(teacher, [cached_eq], hall_id)
        assert borrow_res.get("offline") is True
        borrow_cid = borrow_res["clientTxId"]

        return_res = dm.return_equipments(teacher, [test_epc])
        assert return_res.get("offline") is True
        return_cid = return_res["returnClientTxId"]
        assert store.count_pending() == 2

        # KHÔI PHỤC KẾT NỐI: trả về Backend thật và chạy Sync
        api.set_base_url(live_url)
        snap = dm.run_sync_cycle()
        print(f"📊 [LIVE E2E] Kết quả Sync: {snap}")
        assert snap["online"] is True
        assert snap["pending"] == 0
        assert snap["conflict"] == 0
        assert snap["synced"] == 2

        # Kiểm tra PostgreSQL đã lưu đủ Transaction COMPLETED với clientTxId & returnClientTxId chuẩn!
        txs = probe.get_transactions()
        matched = [t for t in txs if t.get("clientTxId") == borrow_cid]
        assert len(matched) == 1, f"Không tìm thấy transaction clientTxId={borrow_cid} trong PostgreSQL!"
        pg_tx = matched[0]
        assert pg_tx["status"] == "completed"
        assert pg_tx["returnClientTxId"] == return_cid
        assert pg_tx["items"][0]["itemStatus"] == "returned"

        # Kiểm chứng Idempotency trực tiếp lên Backend: gửi lại CÙNG borrow clientTxId & return clientTxId
        replay_b = probe.borrow_equipments(teacher["id"], [created_eq_id], hall_id, client_tx_id=borrow_cid)
        assert replay_b["id"] == pg_tx["id"], "Replay borrow phải trả về đúng transaction cũ!"
        replay_r = probe.return_equipments(teacher["id"], [test_epc], client_tx_id=return_cid)
        assert replay_r["id"] == pg_tx["id"], "Replay return phải trả về đúng transaction cũ!"

        print("✅ [LIVE E2E] Kiểm thử E2E Offline -> Online Sync trên PostgreSQL THÀNH CÔNG 100%!")
    finally:
        # Dọn dẹp dữ liệu test khỏi PostgreSQL
        if created_eq_id:
            try:
                probe.delete_equipment(created_eq_id)
            except Exception:
                pass
        if created_teacher_id:
            try:
                probe.delete_teacher(created_teacher_id, hard=True)
            except Exception:
                pass
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestOfflineSyncArchitecture)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
    run_live_backend_e2e_test()
