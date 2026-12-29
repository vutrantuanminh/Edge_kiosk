#!/usr/bin/env python3
"""
Giao diện Giả Lập Phần Cứng & Backend cho Edge Kiosk (Test không cần thiết bị thật / DB thật).
Chạy:
    python3 kiosk/tests/run_kiosk_simulator.py
"""

import os
import sys
import uuid
import shutil
import tempfile
import threading
from typing import Dict, Any, List, Optional

KIOSK_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QGroupBox
)
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QFont

from core.api_client import BackendAPIError, NetworkConnectionError
from core.offline_store import OfflineStore, utc_now_iso
from core.data_manager import KioskDataManager
from ui.kiosk_app import KioskUI


class SimulatorBackend:
    """Mock Backend trong RAM giả lập đầy đủ API NestJS + PostgreSQL."""

    def __init__(self):
        self.base_url = "http://simulator-backend:3000/api"
        self.online = True
        self._lock = threading.RLock()
        self.reset_data()

    def reset_data(self):
        with self._lock:
            self.halls = [
                {"id": "hall-d9", "code": "D9", "name": "Giảng đường D9", "location": "Tòa D9"}
            ]
            self.managers = [
                {
                    "id": "mgr-cb001",
                    "managerCode": "CB001",
                    "status": "active",
                    "fullName": "Quản Lý Tòa D9",
                    "rfidCardEpc": "EPC-MGR-001",
                    "lectureHallId": "hall-d9",
                    "lectureHall": {"id": "hall-d9", "code": "D9", "name": "Giảng đường D9"},
                }
            ]
            self.teachers = [
                {
                    "id": "11111111-1111-4111-8111-111111111111",
                    "employeeCode": "GV001",
                    "name": "Nguyễn Văn A",
                    "role": "teacher",
                    "status": "active",
                },
                {
                    "id": "22222222-2222-4222-8222-222222222222",
                    "employeeCode": "GV002",
                    "name": "Trần Thị B",
                    "role": "teacher",
                    "status": "active",
                },
            ]
            self.equipments: Dict[str, Dict[str, Any]] = {
                "eq-1": {
                    "id": "eq-1",
                    "epc": "EPC-MICRO-001",
                    "name": "Micro #1",
                    "type": "Microphone",
                    "room": "101",
                    "lectureHallId": "hall-d9",
                    "status": "borrowed",
                },
                "eq-2": {
                    "id": "eq-2",
                    "epc": "EPC-HDMI-001",
                    "name": "HDMI Cable #1",
                    "type": "HDMI",
                    "room": "101",
                    "lectureHallId": "hall-d9",
                    "status": "borrowed",
                },
                "eq-3": {
                    "id": "eq-3",
                    "epc": "EPC-REMOTE-001",
                    "name": "Remote #1",
                    "type": "Remote",
                    "room": "102",
                    "lectureHallId": "hall-d9",
                    "status": "borrowed",
                },
                "eq-4": {
                    "id": "eq-4",
                    "epc": "EPC-MICRO-002",
                    "name": "Micro #2",
                    "type": "Microphone",
                    "room": "201",
                    "lectureHallId": "hall-d9",
                    "status": "available",
                },
                "eq-5": {
                    "id": "eq-5",
                    "epc": "EPC-HDMI-002",
                    "name": "HDMI Cable #2",
                    "type": "HDMI",
                    "room": "202",
                    "lectureHallId": "hall-d9",
                    "status": "available",
                },
                "eq-6": {
                    "id": "eq-6",
                    "epc": "EPC-ADAPTER-001",
                    "name": "Adapter #1",
                    "type": "Adapter",
                    "room": "203",
                    "lectureHallId": "hall-d9",
                    "status": "available",
                },
                "eq-7": {
                    "id": "eq-7",
                    "epc": "EPC-MICRO-003",
                    "name": "Micro #3 (Mẫu sự cố)",
                    "type": "Microphone",
                    "room": "105",
                    "lectureHallId": "hall-d9",
                    "status": "damaged",
                    "reportedBy": "Lê Văn C (GV003)",
                    "reportedAt": "2026-12-14T08:30:00.000Z",
                    "reportReason": "Mất tín hiệu âm thanh",
                },
            }

            # Giao dich dang muon san cua GV002 de test ngay phien TRA
            tx_gv002 = {
                "id": "tx-active-gv002",
                "teacherId": "22222222-2222-4222-8222-222222222222",
                "teacher": dict(self.teachers[1]),
                "lectureHallId": "hall-d9",
                "status": "active",
                "createdAt": utc_now_iso(),
                "items": [
                    {"id": "it-1", "equipmentId": "eq-1", "itemStatus": "borrowed", "equipment": dict(self.equipments["eq-1"])},
                    {"id": "it-2", "equipmentId": "eq-2", "itemStatus": "borrowed", "equipment": dict(self.equipments["eq-2"])},
                    {"id": "it-3", "equipmentId": "eq-3", "itemStatus": "borrowed", "equipment": dict(self.equipments["eq-3"])},
                ],
            }
            self.active_txs: Dict[str, Dict[str, Any]] = {
                "22222222-2222-4222-8222-222222222222": tx_gv002
            }
            self.history_txs: List[Dict[str, Any]] = [tx_gv002]
            self.committed_cids: Dict[str, Dict[str, Any]] = {}

    def _ensure_online(self):
        if not self.online:
            raise NetworkConnectionError("Simulator đang ở chế độ Offline")

    def check_health(self) -> bool:
        return self.online

    def try_rediscover_backend(self) -> Optional[str]:
        return self.base_url if self.online else None

    def get_lecture_hall_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        self._ensure_online()
        for h in self.halls:
            if h["code"].upper() == code.strip().upper():
                return dict(h)
        return None

    def get_managers(self) -> List[Dict[str, Any]]:
        self._ensure_online()
        return [dict(m) for m in self.managers]

    def get_manager_by_rfid(self, epc: str) -> Optional[Dict[str, Any]]:
        self._ensure_online()
        for m in self.managers:
            if (m.get("rfidCardEpc") or "").upper() == epc.strip().upper():
                return dict(m)
        return None

    def get_teachers(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        self._ensure_online()
        return [dict(t) for t in self.teachers if not status or t.get("status") == status]

    def get_teacher_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        self._ensure_online()
        for t in self.teachers:
            if t["employeeCode"].upper() == code.strip().upper():
                return dict(t)
        return None

    def get_all_equipments(self) -> List[Dict[str, Any]]:
        self._ensure_online()
        with self._lock:
            return [dict(v) for v in self.equipments.values()]

    def get_equipment_by_epc(self, epc: str) -> Optional[Dict[str, Any]]:
        self._ensure_online()
        with self._lock:
            for eq in self.equipments.values():
                if eq["epc"].upper() == epc.strip().upper():
                    return dict(eq)
            return None

    def get_active_transactions(self) -> List[Dict[str, Any]]:
        self._ensure_online()
        with self._lock:
            return [dict(tx) for tx in self.active_txs.values()]

    def get_active_borrow(self, teacher_id: str) -> Optional[Dict[str, Any]]:
        self._ensure_online()
        with self._lock:
            tx = self.active_txs.get(teacher_id)
            return dict(tx) if tx else None

    def get_transactions(self, limit=None) -> List[Dict[str, Any]]:
        self._ensure_online()
        with self._lock:
            return list(reversed(self.history_txs))[:limit]

    def borrow_equipments(
        self,
        teacher_id: str,
        equipment_ids: List[str],
        lecture_hall_id: Optional[str] = None,
        client_tx_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._ensure_online()
        with self._lock:
            if client_tx_id and client_tx_id in self.committed_cids:
                return self.committed_cids[client_tx_id]
            if teacher_id in self.active_txs:
                raise BackendAPIError("Giáo viên đang có lượt mượn chưa hoàn trả.", 400)
            teacher = next((t for t in self.teachers if t["id"] == teacher_id), None)
            items = []
            for eid in equipment_ids:
                eq = self.equipments.get(eid)
                if not eq or eq["status"] != "available":
                    raise BackendAPIError("Thiết bị không sẵn sàng.", 400)
                eq["status"] = "borrowed"
                items.append({"id": str(uuid.uuid4()), "equipmentId": eid, "itemStatus": "borrowed", "equipment": dict(eq)})

            tx = {
                "id": str(uuid.uuid4()),
                "clientTxId": client_tx_id,
                "teacherId": teacher_id,
                "teacher": dict(teacher) if teacher else {},
                "lectureHallId": lecture_hall_id or "hall-d9",
                "status": "active",
                "createdAt": occurred_at or utc_now_iso(),
                "items": items,
            }
            self.active_txs[teacher_id] = tx
            self.history_txs.append(tx)
            if client_tx_id:
                self.committed_cids[client_tx_id] = tx
            return tx

    def return_equipments(
        self,
        teacher_id: str,
        scanned_epc_list: List[str],
        client_tx_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
        incidents=None,
        lecture_hall_id=None,
        borrow_ref=None,
    ) -> Dict[str, Any]:
        self._ensure_online()
        with self._lock:
            if client_tx_id and client_tx_id in self.committed_cids:
                return self.committed_cids[client_tx_id]
            tx = self.active_txs.get(teacher_id)
            if not tx:
                raise BackendAPIError("Không tìm thấy phiên mượn đang hoạt động.", 404)
            scanned_set = {e.strip().upper() for e in scanned_epc_list if e.strip()}
            if lecture_hall_id and tx.get("lectureHallId") != lecture_hall_id:
                raise BackendAPIError("Sai giảng đường.", 400)
            if borrow_ref and borrow_ref not in (tx.get("id"), tx.get("clientTxId")):
                raise BackendAPIError("Phiếu mượn đã thay đổi.", 400)
            reports = {inc["epc"].strip().upper(): inc for inc in incidents or []}
            expected = {it["equipment"]["epc"].upper() for it in tx["items"]}
            if (scanned_set.intersection(reports) or not reports.keys() <= expected or
                    not expected.intersection(scanned_set | reports.keys())):
                raise BackendAPIError("Kiểm tra lại thiết bị trả.", 400)
            self.active_txs.pop(teacher_id)
            for it in tx["items"]:
                epc = it["equipment"]["epc"].upper()
                if epc in scanned_set:
                    it["itemStatus"] = "returned"
                    status = "available"
                elif epc in reports:
                    status = reports[epc]["status"]
                    it["itemStatus"] = status
                else:
                    it["itemStatus"] = "missing"
                    status = "lost"
                self.equipments[it["equipmentId"]]["status"] = status
                it["equipment"]["status"] = status
            tx["status"] = "completed"
            tx["returnClientTxId"] = client_tx_id
            tx["completedAt"] = occurred_at or utc_now_iso()
            if client_tx_id:
                self.committed_cids[client_tx_id] = tx
            return tx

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
        self._ensure_online()
        with self._lock:
            eid = eq_id or str(uuid.uuid4())
            eq = {
                "id": eid,
                "epc": epc.strip().upper(),
                "name": name,
                "type": eq_type,
                "room": room,
                "lectureHallId": lecture_hall_id or "hall-d9",
                "createdByManagerId": created_by_manager_id,
                "notes": notes,
                "status": "available",
            }
            self.equipments[eid] = eq
            return dict(eq)

    def update_equipment(self, equipment_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        self._ensure_online()
        with self._lock:
            eq = self.equipments.get(equipment_id)
            if not eq:
                raise BackendAPIError("Không tìm thấy thiết bị.", 404)
            eq.update(data)
            eq["updatedAt"] = utc_now_iso()
            return dict(eq)

    def delete_equipment(self, equipment_id: str) -> Dict[str, Any]:
        self._ensure_online()
        with self._lock:
            if equipment_id not in self.equipments:
                raise BackendAPIError("Không tìm thấy thiết bị.", 404)
            self.equipments.pop(equipment_id)
            return {"success": True}

    def replay_request(self, method: str, endpoint: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        self._ensure_online()
        payload = payload or {}
        if method == "POST" and endpoint == "/transactions/borrow":
            return self.borrow_equipments(
                payload["teacherId"], payload["equipmentIds"], payload.get("lectureHallId"),
                payload.get("clientTxId"), payload.get("occurredAt"),
            )
        if method == "POST" and endpoint == "/transactions/return":
            return self.return_equipments(
                payload["teacherId"], payload["scannedEpcList"],
                payload.get("clientTxId"), payload.get("occurredAt"),
                payload.get("incidents"), payload.get("lectureHallId"), payload.get("borrowRef"),
            )
        if method == "POST" and endpoint == "/equipments":
            return self.create_equipment(
                payload["epc"], payload["name"], payload["type"],
                payload.get("lectureHallId"), payload.get("createdByManagerId"),
                payload.get("room"), payload.get("notes"), payload.get("id"),
            )
        if method == "PATCH" and endpoint.startswith("/equipments/"):
            return self.update_equipment(endpoint.split("/")[-1], payload)
        if method == "DELETE" and endpoint.startswith("/equipments/"):
            return self.delete_equipment(endpoint.split("/")[-1])
        raise BackendAPIError(f"Unsupported replay {method} {endpoint}", 400)


class SimulatorControlPanel(QWidget):
    """Bảng điều khiển giả lập Camera, Thẻ RFID và Trạng thái Mạng đặt cạnh Kiosk."""

    def __init__(self, kiosk: KioskUI, backend: SimulatorBackend):
        super().__init__()
        self.kiosk = kiosk
        self.backend = backend
        self.setWindowTitle("Bảng Giả Lập Thiết Bị (Test Simulator)")
        self.setMinimumWidth(360)
        self.setStyleSheet("QWidget { background-color: #f8fafc; font-family: Arial; color: #1f2937; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        title = QLabel("GIẢ LẬP PHẦN CỨNG KIOSK")
        title.setFont(QFont("Arial", 13, QFont.Bold))
        title.setStyleSheet("color: #1d4ed8;")
        root.addWidget(title)

        # 1. Gia lap Quet khuon mat
        face_box = QGroupBox("1. Giả lập Camera / Khuôn mặt")
        face_box.setFont(QFont("Arial", 10, QFont.Bold))
        f_layout = QVBoxLayout(face_box)
        f_layout.setSpacing(6)

        btn_gv1 = QPushButton("Nhận diện: Nguyễn Văn A (GV001) -> MƯỢN")
        btn_gv1.setMinimumHeight(38)
        btn_gv1.setStyleSheet("background-color: #dcfce7; color: #166534; border: 1px solid #86efac; border-radius: 5px; font-weight: bold;")
        btn_gv1.clicked.connect(lambda: self._sim_face("GV001"))
        f_layout.addWidget(btn_gv1)

        btn_gv2 = QPushButton("Nhận diện: Trần Thị B (GV002) -> TRẢ (3 món)")
        btn_gv2.setMinimumHeight(38)
        btn_gv2.setStyleSheet("background-color: #dbeafe; color: #1e40af; border: 1px solid #93c5fd; border-radius: 5px; font-weight: bold;")
        btn_gv2.clicked.connect(lambda: self._sim_face("GV002"))
        f_layout.addWidget(btn_gv2)

        btn_fail = QPushButton("Giả lập: Không nhận diện được mặt")
        btn_fail.setMinimumHeight(34)
        btn_fail.setStyleSheet("background-color: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; border-radius: 5px;")
        btn_fail.clicked.connect(self.kiosk.on_face_scan_failed)
        f_layout.addWidget(btn_fail)
        root.addWidget(face_box)

        # 2. Gia lap Quet the RFID
        rfid_box = QGroupBox("2. Giả lập Đầu đọc RFID (PN532)")
        rfid_box.setFont(QFont("Arial", 10, QFont.Bold))
        r_layout = QVBoxLayout(rfid_box)
        r_layout.setSpacing(5)

        btn_mgr = QPushButton("Thẻ Master Quản lý (CB001 - EPC-MGR-001)")
        btn_mgr.setMinimumHeight(38)
        btn_mgr.setStyleSheet("background-color: #fef3c7; color: #92400e; border: 1px solid #fcd34d; border-radius: 5px; font-weight: bold;")
        btn_mgr.clicked.connect(lambda: self.kiosk.rfid_service.trigger_tag("EPC-MGR-001"))
        r_layout.addWidget(btn_mgr)

        self.eq_buttons_layout = QVBoxLayout()
        self.eq_buttons_layout.setSpacing(4)
        r_layout.addLayout(self.eq_buttons_layout)
        root.addWidget(rfid_box)

        # 3. Gia lap Mang & Reset
        sys_box = QGroupBox("3. Mạng & Dữ liệu mẫu")
        sys_box.setFont(QFont("Arial", 10, QFont.Bold))
        s_layout = QHBoxLayout(sys_box)
        s_layout.setSpacing(8)

        self.btn_net = QPushButton("Mạng: ONLINE (Nhấn để ngắt)")
        self.btn_net.setMinimumHeight(38)
        self.btn_net.clicked.connect(self._toggle_network)
        s_layout.addWidget(self.btn_net)

        btn_reset = QPushButton("Reset dữ liệu")
        btn_reset.setMinimumHeight(38)
        btn_reset.setStyleSheet("background-color: #e5e7eb; border: 1px solid #9ca3af; border-radius: 5px; padding: 0 10px;")
        btn_reset.clicked.connect(self._reset_all)
        s_layout.addWidget(btn_reset)
        root.addWidget(sys_box)

        root.addStretch(1)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._refresh_panel)
        self._refresh_timer.start(1000)
        self._refresh_panel()

    def _sim_face(self, code: str):
        t = next((x for x in self.backend.teachers if x["employeeCode"] == code), None)
        if t:
            self.kiosk.on_teacher_detected(dict(t))

    def _toggle_network(self):
        self.backend.online = not self.backend.online
        self.kiosk.data_manager.run_sync_cycle()
        self._refresh_panel()

    def _reset_all(self):
        self.backend.reset_data()
        self.backend.online = True
        self.kiosk.data_manager.refresh_caches_from_server(force=True)
        self.kiosk.reset_to_ready()
        self._refresh_panel()

    def _refresh_panel(self):
        if self.backend.online:
            self.btn_net.setText("Mạng: ONLINE (Nhấn để ngắt)")
            self.btn_net.setStyleSheet("background-color: #dcfce7; color: #166534; border: 1px solid #86efac; border-radius: 5px; font-weight: bold;")
        else:
            self.btn_net.setText("Mạng: OFFLINE (Nhấn để nối lại)")
            self.btn_net.setStyleSheet("background-color: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; border-radius: 5px; font-weight: bold;")

        while self.eq_buttons_layout.count() > 0:
            item = self.eq_buttons_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        st_label = {"available": "Sẵn sàng", "borrowed": "Đang mượn", "damaged": "Hỏng", "lost": "Mất"}
        for eq in self.backend.equipments.values():
            epc = eq["epc"]
            st = eq.get("status", "available")
            btn = QPushButton(f"Quẹt: {eq['name']} ({epc}) [{st_label.get(st, st)}]")
            btn.setMinimumHeight(32)
            btn.setStyleSheet("background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 4px; text-align: left; padding: 0 8px;")
            btn.clicked.connect(lambda _c=False, _epc=epc: self.kiosk.rfid_service.trigger_tag(_epc))
            self.eq_buttons_layout.addWidget(btn)


def main():
    tmp_dir = tempfile.mkdtemp(prefix="kiosk_sim_")
    db_path = os.path.join(tmp_dir, "sim_offline.db")
    try:
        app = QApplication(sys.argv)
        app.setFont(QFont("Arial", 11))

        backend = SimulatorBackend()
        store = OfflineStore(db_path=db_path)
        dm = KioskDataManager(api_client=backend, store=store, hall_code="D9", auto_start_worker=False)
        dm.refresh_caches_from_server(force=True)

        kiosk = KioskUI(api_client=backend, offline_store=store, data_manager=dm, simulation_dir=tmp_dir)
        kiosk.move(20, 40)
        kiosk.show()

        panel = SimulatorControlPanel(kiosk, backend)
        panel.move(1060, 40)
        panel.show()

        sys.exit(app.exec_())
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
