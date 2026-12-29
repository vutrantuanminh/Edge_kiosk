"""
HE THONG KIOSK MUON TRA THIET BI - JETSON NANO (TOUCHSCREEN + PARALLEL FLOW)
- Giao dien sang, don gian, font Arial, khong icon, toi uu man hinh cam ung 1024x600.
- Xu ly song song dong thoi Quet Khuon Mat (Camera) va Quet The RFID (PN532).
- Tu dong suy luan nghiep vu MUON (chua co phieu) hoac TRA (dang co phieu).
- Tich hop bo dem Offline SQLite WAL (KioskDataManager) va dong bo nen FIFO.
"""

import sys
import os
import re
import cv2
import time
import threading
import numpy as np
from typing import Optional, List, Dict, Any

# Dam bao import duoc cac module tu kiosk root
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
KIOSK_ROOT = os.path.dirname(CURRENT_DIR)
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QVBoxLayout, QWidget,
    QHBoxLayout, QFrame, QPushButton, QComboBox, QLineEdit, QSizePolicy,
    QTextEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QStackedWidget, QScrollArea, QDialog
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QObject, QLibraryInfo
from PyQt5.QtGui import QImage, QPixmap, QFont

# Tránh xung đột plugin Qt 'xcb' do opencv-python ghi đè QT_QPA_PLATFORM_PLUGIN_PATH
_qt_plugin_path = QLibraryInfo.location(QLibraryInfo.PluginsPath)
if _qt_plugin_path and os.path.isdir(_qt_plugin_path):
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _qt_plugin_path

from core.config import (
    SCAN_TIMEOUT, RECOGNITION_TOLERANCE, DEMO_TAGS,
    FRAME_WIDTH, FRAME_HEIGHT, CAMERA_INDEX, KIOSK_HALL_CODE,
    USE_CSI_CAMERA, get_jetson_csi_pipeline, IS_JETSON
)
from core.api_client import KioskAPIClient, BackendAPIError
from core.offline_store import OfflineStore, OfflineBusinessError
from core.data_manager import KioskDataManager
from ai.face_engine import FaceEngine
from iot.rfid_service import RFIDService

try:
    import face_recognition
    HAS_FACE_RECOGNITION = True
except ImportError:
    HAS_FACE_RECOGNITION = False


SESSION_TIMEOUT_SEC = 25
RESULT_DISPLAY_SEC = 5.0
MIN_FACE_WIDTH_PX = 80  # Chong nhan nham nguoi di ngang qua phia sau


EQUIPMENT_STATUS = {
    "available": "Sẵn sàng", "borrowed": "Đang mượn", "damaged": "Hỏng",
    "maintenance": "Bảo trì", "lost": "Mất",
}
TRANSACTION_STATUS = {"active": "Đang mượn", "completed": "Hoàn tất", "cancelled": "Đã hủy"}


class ManagerTable(QTableWidget):
    """Giữ các cột trong khung và xuống dòng khi nội dung dài."""
    def __init__(self, headers, widths):
        super().__init__(0, len(headers))
        self.widths = widths
        self.setHorizontalHeaderLabels(headers)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.horizontalHeader().setMinimumSectionSize(30)
        self.verticalHeader().hide()
        self.verticalHeader().setMinimumSectionSize(46)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setVerticalScrollMode(QTableWidget.ScrollPerPixel)
        self.setWordWrap(True)
        self.setTextElideMode(Qt.ElideNone)
        self.setSelectionBehavior(QTableWidget.SelectRows)
        self.setSelectionMode(QTableWidget.SingleSelection)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setFont(QFont("Arial", 10))
        self.setStyleSheet("""
            QTableWidget {
                background-color: white; alternate-background-color: #f6f8f7;
                border: 1px solid #d1d5db; gridline-color: #e2e8e5;
            }
            QTableWidget::item { padding: 6px; }
            QTableWidget::item:selected { background-color: #dbeafe; color: #1e3a8a; }
            QHeaderView::section {
                background-color: #e8efec; color: #23443f; padding: 8px;
                border: 1px solid #d1d5db; font-weight: bold;
            }
        """)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        total = self.viewport().width()
        remaining = total
        for index, percent in enumerate(self.widths):
            width = total * percent // 100 if index < len(self.widths) - 1 else remaining
            self.setColumnWidth(index, width)
            remaining -= width
        self.resizeRowsToContents()

    def set_rows(self, rows):
        self.setUpdatesEnabled(False)
        self.clearSelection()
        self.clearContents()
        self.setRowCount(len(rows))
        for row, (record, values) in enumerate(rows):
            for col, value in enumerate(values):
                text = str(value or "-")
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                if col == 0:
                    item.setData(Qt.UserRole, record)
                self.setItem(row, col, item)
        self.resizeRowsToContents()
        self.scrollToTop()
        self.setUpdatesEnabled(True)

    def selected_record(self):
        item = self.item(self.currentRow(), 0)
        return item.data(Qt.UserRole) if item and item.isSelected() else None


class SyncSignalBridge(QObject):
    """Cau noi phat tin hieu trang thai mang, hang doi va worker nền ve Qt Main Thread."""
    status_changed = pyqtSignal(dict)
    teacher_lookup_done = pyqtSignal(int, dict, object, str)  # (seq, teacher, active_tx, error_msg)
    tx_finished = pyqtSignal(bool, str, object, str, object)  # (ok, mode, res, err_msg, resolved_hall)


class KioskState:
    UNIFIED_READY = 0
    TRANSACTION_RESULT = 1
    MANAGER_MODE = 2
    MANAGER_EQUIPMENT_LIST = 3
    MANAGER_ADD_EQUIPMENT = 4
    MANAGER_EDIT_EQUIPMENT = 5
    MANAGER_VIEW_HISTORY = 6
    MANAGER_INCIDENTS = 7


# ==============================================================================
# LUONG CAMERA & NHAN DIEN KHUON MAT (CHAY SONG SONG ON-DEMAND)
# ==============================================================================
class CameraThread(QThread):
    frame_ready = pyqtSignal(QImage)
    teacher_detected = pyqtSignal(dict)
    face_failed = pyqtSignal()
    face_presence_changed = pyqtSignal(bool)

    def __init__(self, face_engine: FaceEngine, data_manager: Optional[KioskDataManager] = None):
        super().__init__()
        self.face_engine = face_engine
        self.data_manager = data_manager
        self.running = True
        self.capture_enabled = threading.Event()
        self.capture_enabled.set()
        self.ai_enabled = True
        self.last_ai_time = 0.0
        self.last_detect_time = 0.0
        self.face_seen_start = 0.0
        self.cached_box = None
        self.last_presence = False

    def set_ai_enabled(self, enabled: bool):
        self.ai_enabled = enabled
        if enabled:
            self.face_seen_start = 0.0
            self.last_ai_time = 0.0
            self.last_presence = False
        else:
            self.face_seen_start = 0.0
            self.cached_box = None
            self.last_presence = False

    def resume_face_scan(self):
        self.face_seen_start = 0.0
        self.last_ai_time = 0.0
        self.cached_box = None
        self.last_presence = False
        self.ai_enabled = True
        if not self.face_engine.is_loaded:
            online = self.data_manager.is_online if self.data_manager else True
            self.face_engine.load_known_teachers(sync_with_backend=online)

    def warmup_ai(self):
        """Nap truoc mo hinh ResNet dlib vao RAM khi khoi dong."""
        if HAS_FACE_RECOGNITION:
            try:
                dummy_img = np.zeros((150, 150, 3), dtype=np.uint8)
                _ = face_recognition.face_encodings(dummy_img, [(0, 150, 150, 0)], num_jitters=1)
            except Exception:
                pass

    def pause_capture(self):
        self.set_ai_enabled(False)
        self.capture_enabled.clear()

    def resume_capture(self):
        self.resume_face_scan()
        self.capture_enabled.set()

    def _open_camera(self):
        cap = None
        if USE_CSI_CAMERA:
            try:
                pipeline = get_jetson_csi_pipeline()
                cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
            except Exception:
                pass

        if cap is None or not cap.isOpened():
            cap = cv2.VideoCapture(CAMERA_INDEX)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
            cap.set(cv2.CAP_PROP_FPS, 30)

        if (cap is None or not cap.isOpened()) and IS_JETSON and not USE_CSI_CAMERA:
            try:
                pipeline = get_jetson_csi_pipeline()
                cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
            except Exception:
                pass

        return cap

    def run(self):
        cap = None
        # Frame nen sang toi gian neu chua cam camera
        dummy_frame = np.zeros((FRAME_HEIGHT, FRAME_WIDTH, 3), dtype=np.uint8)
        dummy_frame[:] = (238, 241, 245)
        cv2.putText(
            dummy_frame,
            "CAMERA STANDBY",
            (205, 245),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (100, 116, 139),
            2,
        )

        threading.Thread(target=self.warmup_ai, daemon=True).start()

        while self.running:
            if not self.capture_enabled.is_set():
                if cap is not None:
                    cap.release()
                    cap = None
                self.capture_enabled.wait()
                continue

            if cap is None:
                cap = self._open_camera()
                if not self.capture_enabled.is_set():
                    continue
            ret, frame = cap.read() if (cap is not None and cap.isOpened()) else (False, dummy_frame.copy())
            if not ret or frame is None:
                frame = dummy_frame.copy()

            now = time.time()

            if self.ai_enabled and HAS_FACE_RECOGNITION and ret:
                # Chay HOG phat hien mat tren anh thu nho moi 0.2s de tiet kiem CPU Jetson
                if (now - self.last_detect_time) >= 0.2:
                    self.last_detect_time = now
                    small_frame = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5)
                    rgb_small = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
                    small_locs = face_recognition.face_locations(
                        rgb_small, number_of_times_to_upsample=0, model="hog"
                    )

                    valid_box = None
                    if len(small_locs) > 0:
                        # Chon khuon mat lon nhat trong khung hinh
                        largest = max(small_locs, key=lambda loc: (loc[1] - loc[3]) * (loc[2] - loc[0]))
                        top, right, bottom, left = largest
                        box = (top * 2, right * 2, bottom * 2, left * 2)
                        if (box[1] - box[3]) >= MIN_FACE_WIDTH_PX:
                            valid_box = box

                    self.cached_box = valid_box
                    has_face = valid_box is not None
                    if has_face != self.last_presence:
                        self.last_presence = has_face
                        self.face_presence_changed.emit(has_face)

                    if valid_box is not None:
                        if self.face_seen_start == 0.0:
                            self.face_seen_start = now

                        if (now - self.last_ai_time) >= 0.4:
                            self.last_ai_time = now
                            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                            encodings = face_recognition.face_encodings(
                                rgb_frame, [valid_box], num_jitters=1
                            )
                            if len(encodings) > 0:
                                matched, dist = self.face_engine.match_face(
                                    encodings[0], RECOGNITION_TOLERANCE
                                )
                                if matched:
                                    print(f"[AI] Khop: {matched.get('name')} (d={dist:.3f})")
                                    self.ai_enabled = False
                                    self.cached_box = valid_box
                                    self.teacher_detected.emit(matched)

                        if self.ai_enabled and self.face_seen_start > 0 and (now - self.face_seen_start > SCAN_TIMEOUT):
                            print("[AI] Het thoi gian quet mat")
                            self.ai_enabled = False
                            self.face_failed.emit()
                    else:
                        self.face_seen_start = 0.0
                        if self.last_presence:
                            self.last_presence = False
                            self.face_presence_changed.emit(False)

                # Ve khung don gian quanh khuon mat khi dang quet
                if self.cached_box is not None:
                    t, r, b, l = self.cached_box
                    cv2.rectangle(frame, (l, t), (r, b), (37, 99, 235), 2)

            elif not self.ai_enabled and self.cached_box is not None:
                # Khung xanh la khi da khoa danh tinh giao vien
                t, r, b, l = self.cached_box
                cv2.rectangle(frame, (l, t), (r, b), (22, 163, 74), 2)

            rgb_img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb_img.shape
            qt_img = QImage(rgb_img.data, w, h, ch * w, QImage.Format_RGB888)
            scaled_img = qt_img.scaled(480, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.frame_ready.emit(scaled_img)

            time.sleep(0.02)

        if cap is not None:
            cap.release()

    def stop(self):
        self.running = False
        self.capture_enabled.set()
        self.wait()


# ==============================================================================
# LUONG DAU DOC RFID PN532
# ==============================================================================
class RFIDThread(QThread):
    tag_detected = pyqtSignal(str)

    def __init__(self, rfid_service: RFIDService):
        super().__init__()
        self.rfid_service = rfid_service

    def run(self):
        self.rfid_service.start(callback=self.on_tag)
        while self.rfid_service.running:
            time.sleep(0.1)

    def on_tag(self, tag: str):
        self.tag_detected.emit(tag)

    def stop(self):
        self.rfid_service.stop()
        self.wait()


# ==============================================================================
# GIAO DIEN CHINH KIOSK (LIGHT THEME, TOUCHSCREEN, SONG SONG MAT + RFID)
# ==============================================================================
class KioskUI(QMainWindow):
    def __init__(
        self,
        api_client: Optional[KioskAPIClient] = None,
        offline_store: Optional[OfflineStore] = None,
        data_manager: Optional[KioskDataManager] = None,
        simulation_dir: Optional[str] = None,
    ):
        super().__init__()
        self.setWindowTitle("Kiosk Muon Tra Thiet Bi")
        self.setGeometry(0, 0, 1024, 600)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f4f6f9;
            }
            QWidget {
                font-family: Arial, sans-serif;
                color: #1f2937;
            }
        """)

        # Khoi tao API Client, SQLite OfflineStore & DataManager
        self.api_client = api_client or KioskAPIClient()
        self.offline_store = offline_store or OfflineStore()
        self.data_manager = data_manager or KioskDataManager(
            api_client=self.api_client,
            store=self.offline_store,
            hall_code=KIOSK_HALL_CODE,
            auto_start_worker=False,
        )
        self.sync_bridge = SyncSignalBridge(self)
        self.sync_bridge.status_changed.connect(self.on_sync_status_changed)
        self.sync_bridge.teacher_lookup_done.connect(self._on_teacher_lookup_done)
        self.sync_bridge.tx_finished.connect(self._on_tx_finished)
        self.data_manager.add_status_listener(lambda snap: self.sync_bridge.status_changed.emit(snap))

        self.simulation = simulation_dir is not None
        self.demo_keys = self.simulation or os.environ.get("KIOSK_DEMO_KEYS") == "1"
        self.face_engine = (FaceEngine(api_client=self.api_client, data_dir=simulation_dir)
                            if self.simulation else FaceEngine(api_client=self.api_client))
        self.face_engine.load_known_teachers(sync_with_backend=self.data_manager.is_online)
        self.rfid_service = RFIDService()

        # Trang thai phien lam viec song song
        self.state = KioskState.UNIFIED_READY
        self.current_teacher: Optional[Dict[str, Any]] = None
        self.face_failed = False
        self._offline_mode_uncertain = False
        self._wrong_return_hall_msg = ""
        self.auto_mode = ""  # "", "MUON", "TRA"
        self.scanned_equipments: List[Dict[str, Any]] = []
        self.expected_borrow_items: List[Dict[str, Any]] = []
        self.reported_incidents: Dict[str, Dict[str, Any]] = {}
        self._return_item_source: Dict[str, str] = {}
        self._incident_list_data: List[Dict[str, Any]] = []
        self._history_data: List[Dict[str, Any]] = []
        self._face_lookup_seq = 0
        self._tx_in_flight = False
        self._wrong_return_hall_msg = ""
        self._face_reload_lock = threading.Lock()

        # Trang thai Quan ly toa nha
        self.current_manager: Optional[Dict[str, Any]] = None
        self.current_hall_id: Optional[str] = None
        self.current_hall_code = KIOSK_HALL_CODE.upper()
        self.current_hall_name = KIOSK_HALL_CODE
        self.new_eq_epc: Optional[str] = None
        self._equip_list_data: List[Dict[str, Any]] = []
        self._edit_eq_id = ""
        self._edit_eq_epc = ""
        self._came_from_equip_list = False
        self.test_teacher_index = 0

        # Timer tu dong reset phien khi khong thao tac / sau ket qua
        self.session_timer = QTimer(self)
        self.session_timer.setSingleShot(True)
        self.session_timer.timeout.connect(self.on_session_timeout)

        # Timer cap nhat trang thai & hot-reload face DB khi online
        self.health_timer = QTimer(self)
        self.health_timer.timeout.connect(self.check_backend_connection)
        self.health_timer.start(5000)

        self.initUI()
        self.resolve_hall_info()

        self.data_manager.start_sync_worker()

        self.camera_thread = CameraThread(self.face_engine, self.data_manager)
        self.camera_thread.frame_ready.connect(self.update_video_feed)
        self.camera_thread.teacher_detected.connect(self.on_teacher_detected)
        self.camera_thread.face_failed.connect(self.on_face_scan_failed)
        self.camera_thread.face_presence_changed.connect(self.on_face_presence_changed)
        if not self.simulation:
            self.camera_thread.start()

        self.rfid_thread = RFIDThread(self.rfid_service)
        self.rfid_thread.tag_detected.connect(self.on_rfid_scanned)
        self.rfid_thread.start()

        self.check_backend_connection()
        self.refresh_unified_view()

    # ==========================================================================
    # XAY DUNG GIAO DIEN CO BAN, SANG MAU, TOI UU CAM UNG
    # ==========================================================================
    def initUI(self):
        self.central = QWidget(self)
        self.setCentralWidget(self.central)

        root = QVBoxLayout(self.central)
        root.setContentsMargins(14, 10, 14, 12)
        root.setSpacing(10)

        # Header don gian
        header = QHBoxLayout()
        header.setSpacing(10)

        self.app_title = QLabel(f"Kiosk Thiết Bị - {self.current_hall_code}")
        self.app_title.setFont(QFont("Arial", 15, QFont.Bold))
        self.app_title.setStyleSheet("color: #111827;")

        self.db_status_badge = QLabel("Đang kiểm tra...")
        self.db_status_badge.setFont(QFont("Arial", 10, QFont.Bold))
        self.db_status_badge.setStyleSheet(
            "background-color: #e5e7eb; color: #374151; padding: 5px 12px; border-radius: 4px; border: 1px solid #d1d5db;"
        )

        header.addWidget(self.app_title)
        header.addStretch(1)
        header.addWidget(self.db_status_badge)
        root.addLayout(header)

        # Than chinh: Cot Trai (Camera + Log ngan) | Cot Phai (Stacked Views)
        body = QHBoxLayout()
        body.setSpacing(14)

        # -- COT TRAI: CAMERA --
        self.camera_card = QFrame()
        self.camera_card.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }"
        )
        cam_layout = QVBoxLayout(self.camera_card)
        cam_layout.setContentsMargins(8, 8, 8, 8)
        cam_layout.setSpacing(6)

        cam_header = QLabel("Camera nhận diện")
        cam_header.setFont(QFont("Arial", 11, QFont.Bold))
        cam_header.setStyleSheet("color: #374151; border: none;")
        cam_layout.addWidget(cam_header)

        self.video_label = QLabel()
        self.video_label.setFixedSize(480, 360)
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setStyleSheet("background-color: #e5e7eb; border: 1px solid #d1d5db; border-radius: 4px;")
        cam_layout.addWidget(self.video_label)

        self.lbl_face_hint = QLabel("Nhìn vào camera để định danh.")
        self.lbl_face_hint.setWordWrap(True)
        self.lbl_face_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_face_hint.setFont(QFont("Arial", 11))
        self.lbl_face_hint.setStyleSheet("color: #374151; border: none; padding: 2px 0;")
        cam_layout.addWidget(self.lbl_face_hint)

        self.status_bar = QLabel("Sẵn sàng.")
        self.status_bar.setFont(QFont("Arial", 10))
        self.status_bar.setWordWrap(True)
        self.status_bar.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status_bar.setStyleSheet(
            "background-color: #ffffff; color: #374151; border: 1px solid #d1d5db; border-radius: 6px; padding: 8px 10px;"
        )
        body.addWidget(self.camera_card, stretch=5, alignment=Qt.AlignTop)

        # -- COT PHAI: STACK CAC MAN HINH NGHIEP VU --
        self.right_stack = QStackedWidget()
        # Các bảng quản lý chiếm toàn màn hình, không ép trang mượn trả rộng theo.
        self.right_stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.right_stack.setMinimumWidth(390)
        body.addWidget(self.right_stack, stretch=5)

        self._build_unified_page()
        self._build_result_page()
        self._build_manager_menu_page()
        self._build_manager_list_page()
        self._build_manager_add_page()
        self._build_manager_edit_page()
        self._build_manager_history_page()
        self._build_manager_incidents_page()

        root.addLayout(body, stretch=1)
        root.addWidget(self.status_bar)

    def _btn_style(self, kind: str = "secondary") -> str:
        if kind == "primary":
            return """
                QPushButton {
                    background-color: #1d4ed8; color: #ffffff;
                    border: 1px solid #1e40af; border-radius: 6px; padding: 8px 14px;
                }
                QPushButton:hover { background-color: #1e40af; }
                QPushButton:disabled { background-color: #d1d5db; color: #6b7280; border-color: #d1d5db; }
            """
        if kind == "success":
            return """
                QPushButton {
                    background-color: #15803d; color: #ffffff;
                    border: 1px solid #166534; border-radius: 6px; padding: 8px 14px;
                }
                QPushButton:hover { background-color: #166534; }
                QPushButton:disabled { background-color: #d1d5db; color: #6b7280; border-color: #d1d5db; }
            """
        if kind == "danger":
            return """
                QPushButton {
                    background-color: #ffffff; color: #b91c1c;
                    border: 1px solid #dc2626; border-radius: 6px; padding: 8px 12px;
                }
                QPushButton:hover { background-color: #fef2f2; }
                QPushButton:disabled { background-color: #f3f4f6; color: #9ca3af; border-color: #d1d5db; }
            """
        return """
            QPushButton {
                background-color: #ffffff; color: #1f2937;
                border: 1px solid #9ca3af; border-radius: 6px; padding: 8px 12px;
            }
            QPushButton:hover { background-color: #f3f4f6; }
            QPushButton:disabled { background-color: #f3f4f6; color: #9ca3af; border-color: #d1d5db; }
        """

    def _input_style(self) -> str:
        return """
            QComboBox {
                background-color: #ffffff; color: #111827;
                border: 1px solid #9ca3af; border-radius: 4px; padding: 7px 10px;
            }
            QComboBox:focus { border: 1px solid #1d4ed8; }
        """

    # 1. MAN HINH SONG SONG CHINH (UNIFIED_READY)
    def _build_unified_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Khung 1: Thong tin Giao vien & Che do tu dong
        self.teacher_card = QFrame()
        self.teacher_card.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }"
        )
        t_layout = QVBoxLayout(self.teacher_card)
        t_layout.setContentsMargins(12, 10, 12, 10)
        t_layout.setSpacing(6)

        top_row = QHBoxLayout()
        lbl_sec1 = QLabel("Giảng viên")
        lbl_sec1.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_sec1.setStyleSheet("color: #6b7280; border: none;")

        self.lbl_mode_badge = QLabel("Chờ nhận diện")
        self.lbl_mode_badge.setFont(QFont("Arial", 10, QFont.Bold))
        self.lbl_mode_badge.setStyleSheet(
            "background-color: #f3f4f6; color: #4b5563; padding: 3px 10px; border-radius: 4px; border: 1px solid #d1d5db;"
        )
        top_row.addWidget(lbl_sec1)
        top_row.addStretch(1)
        top_row.addWidget(self.lbl_mode_badge)
        t_layout.addLayout(top_row)

        info_row = QHBoxLayout()
        info_text = QVBoxLayout()
        info_text.setSpacing(2)

        self.lbl_teacher_name = QLabel("Chưa xác định")
        self.lbl_teacher_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_teacher_name.setFont(QFont("Arial", 14, QFont.Bold))
        self.lbl_teacher_name.setStyleSheet("color: #111827; border: none;")

        self.lbl_teacher_code = QLabel("Đứng trước camera để quét mặt")
        self.lbl_teacher_code.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_teacher_code.setFont(QFont("Arial", 10))
        self.lbl_teacher_code.setStyleSheet("color: #4b5563; border: none;")

        info_text.addWidget(self.lbl_teacher_name)
        info_text.addWidget(self.lbl_teacher_code)
        info_row.addLayout(info_text, stretch=1)

        self.btn_toggle_mode = QPushButton("Đổi sang Trả")
        self.btn_toggle_mode.setFont(QFont("Arial", 10, QFont.Bold))
        self.btn_toggle_mode.setMinimumHeight(40)
        self.btn_toggle_mode.setStyleSheet(self._btn_style("secondary"))
        self.btn_toggle_mode.clicked.connect(self.toggle_offline_mode)
        self.btn_toggle_mode.setVisible(False)
        info_row.addWidget(self.btn_toggle_mode)

        self.btn_retry_face = QPushButton("Quét lại mặt")
        self.btn_retry_face.setFont(QFont("Arial", 10, QFont.Bold))
        self.btn_retry_face.setMinimumHeight(40)
        self.btn_retry_face.setStyleSheet(self._btn_style("secondary"))
        self.btn_retry_face.clicked.connect(self.retry_face_only)
        info_row.addWidget(self.btn_retry_face)

        t_layout.addLayout(info_row)
        layout.addWidget(self.teacher_card)

        # Khung 2: Danh sach Thiet bi RFID (song song)
        rfid_card = QFrame()
        rfid_card.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }"
        )
        r_layout = QVBoxLayout(rfid_card)
        r_layout.setContentsMargins(12, 10, 12, 10)
        r_layout.setSpacing(8)

        r_header = QHBoxLayout()
        self.lbl_rfid_title = QLabel("Thiết bị RFID")
        self.lbl_rfid_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_rfid_title.setFont(QFont("Arial", 11, QFont.Bold))
        self.lbl_rfid_title.setStyleSheet("color: #111827; border: none;")
        r_header.addWidget(self.lbl_rfid_title, 1)

        self.btn_remove_last = QPushButton("Bỏ món cuối")
        self.btn_remove_last.setFont(QFont("Arial", 10))
        self.btn_remove_last.setMinimumHeight(36)
        self.btn_remove_last.setStyleSheet(self._btn_style("secondary"))
        self.btn_remove_last.clicked.connect(self.remove_last_equipment)
        r_header.addWidget(self.btn_remove_last)

        self.btn_clear_session = QPushButton("Hủy phiên")
        self.btn_clear_session.setFont(QFont("Arial", 10))
        self.btn_clear_session.setMinimumHeight(36)
        self.btn_clear_session.setStyleSheet(self._btn_style("danger"))
        self.btn_clear_session.clicked.connect(self.reset_to_ready)
        r_header.addWidget(self.btn_clear_session)

        r_layout.addLayout(r_header)

        self.items_stack = QStackedWidget()

        self.items_text = QTextEdit()
        self.items_text.setReadOnly(True)
        self.items_text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items_text.setFont(QFont("Arial", 11))
        self.items_text.setStyleSheet(
            "QTextEdit { background-color: #f9fafb; color: #1f2937; border: 1px solid #e5e7eb; border-radius: 4px; padding: 8px; }"
        )
        self.items_stack.addWidget(self.items_text)

        self.return_scroll = QScrollArea()
        self.return_scroll.setWidgetResizable(True)
        self.return_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.return_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.return_scroll.setStyleSheet(
            "QScrollArea { background-color: #f9fafb; border: 1px solid #e5e7eb; border-radius: 4px; }"
            "QScrollBar:vertical { width: 18px; }"
        )
        self.return_list_container = QWidget()
        self.return_list_container.setStyleSheet("background-color: #f9fafb;")
        self.return_list_layout = QVBoxLayout(self.return_list_container)
        self.return_list_layout.setContentsMargins(6, 6, 6, 6)
        self.return_list_layout.setSpacing(6)
        self.return_list_layout.addStretch(1)
        self.return_scroll.setWidget(self.return_list_container)
        self.items_stack.addWidget(self.return_scroll)

        r_layout.addWidget(self.items_stack, stretch=1)

        layout.addWidget(rfid_card, stretch=1)

        # Nut Xac Nhan chinh
        self.btn_confirm = QPushButton("Chờ nhận diện khuôn mặt")
        self.btn_confirm.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.btn_confirm.setFont(QFont("Arial", 13, QFont.Bold))
        self.btn_confirm.setMinimumHeight(52)
        self.btn_confirm.setStyleSheet(self._btn_style("primary"))
        self.btn_confirm.clicked.connect(self.submit_transaction)
        layout.addWidget(self.btn_confirm)

        self.right_stack.addWidget(page)

    # 2. MAN HINH KET QUA GIAO DICH
    def _build_result_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        card = QFrame()
        card.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 20, 20, 20)
        c_layout.setSpacing(10)

        self.lbl_result_title = QLabel("Hoàn tất")
        self.lbl_result_title.setFont(QFont("Arial", 16, QFont.Bold))
        self.lbl_result_title.setStyleSheet("color: #15803d; border: none;")
        self.lbl_result_title.setWordWrap(True)

        self.lbl_result_body = QLabel("")
        self.lbl_result_body.setFont(QFont("Arial", 12))
        self.lbl_result_body.setStyleSheet("color: #1f2937; border: none;")
        self.lbl_result_body.setWordWrap(True)

        c_layout.addWidget(self.lbl_result_title)
        c_layout.addWidget(self.lbl_result_body)
        c_layout.addStretch(1)
        layout.addWidget(card, stretch=1)

        btn_done = QPushButton("Hoàn tất")
        btn_done.setFont(QFont("Arial", 13, QFont.Bold))
        btn_done.setMinimumHeight(52)
        btn_done.setStyleSheet(self._btn_style("primary"))
        btn_done.clicked.connect(self.reset_to_ready)
        layout.addWidget(btn_done)

        self.right_stack.addWidget(page)

    # 3. MENU QUAN LY TOA NHA
    def _build_manager_menu_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        card = QFrame()
        card.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(16, 16, 16, 16)
        c_layout.setSpacing(10)

        title = QLabel("Quản lý tòa nhà")
        title.setFont(QFont("Arial", 15, QFont.Bold))
        title.setStyleSheet("color: #111827; border: none;")
        c_layout.addWidget(title)

        self.lbl_manager_info = QLabel("")
        self.lbl_manager_info.setFont(QFont("Arial", 11))
        self.lbl_manager_info.setStyleSheet("color: #4b5563; border: none;")
        self.lbl_manager_info.setWordWrap(True)
        c_layout.addWidget(self.lbl_manager_info)
        c_layout.addSpacing(8)

        btn_eq = QPushButton("Quản lý thiết bị")
        btn_eq.setFont(QFont("Arial", 12, QFont.Bold))
        btn_eq.setMinimumHeight(52)
        btn_eq.setStyleSheet(self._btn_style("primary"))
        btn_eq.clicked.connect(self.open_manager_equipment_list)
        c_layout.addWidget(btn_eq)

        btn_hist = QPushButton("Xem lịch sử mượn trả")
        btn_hist.setFont(QFont("Arial", 12, QFont.Bold))
        btn_hist.setMinimumHeight(52)
        btn_hist.setStyleSheet(self._btn_style("secondary"))
        btn_hist.clicked.connect(self.open_manager_history)
        c_layout.addWidget(btn_hist)

        btn_incidents = QPushButton("Thiết bị gặp sự cố (Hỏng / Mất)")
        btn_incidents.setFont(QFont("Arial", 12, QFont.Bold))
        btn_incidents.setMinimumHeight(52)
        btn_incidents.setStyleSheet(
            "QPushButton { background-color: #fef2f2; color: #b91c1c; border: 1px solid #fca5a5; border-radius: 6px; padding: 8px 14px; }"
            "QPushButton:pressed { background-color: #fee2e2; }"
        )
        btn_incidents.clicked.connect(self.open_manager_incidents)
        c_layout.addWidget(btn_incidents)

        c_layout.addStretch(1)
        layout.addWidget(card, stretch=1)

        btn_exit = QPushButton("Thoát chế độ quản lý")
        btn_exit.setFont(QFont("Arial", 12, QFont.Bold))
        btn_exit.setMinimumHeight(48)
        btn_exit.setStyleSheet(self._btn_style("danger"))
        btn_exit.clicked.connect(self.reset_to_ready)
        layout.addWidget(btn_exit)

        self.right_stack.addWidget(page)

    def _manager_table_page(self, title, headers, widths, filters, actions):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setFont(QFont("Arial", 13, QFont.Bold))
        layout.addWidget(heading)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        search = QLineEdit()
        search.setPlaceholderText("Tìm theo tên, mã hoặc nội dung")
        search.setClearButtonEnabled(True)
        search.setMinimumHeight(40)
        search.setStyleSheet("QLineEdit { background: white; border: 1px solid #9ca3af; border-radius: 4px; padding: 6px; }")
        controls.addWidget(search, 2)
        for combo, options in filters:
            combo.addItems(options)
            combo.setMinimumHeight(40)
            combo.setStyleSheet(self._input_style())
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(10)
            controls.addWidget(combo, 1)
        layout.addLayout(controls)

        table = ManagerTable(headers, widths)
        layout.addWidget(table, 1)
        buttons = QHBoxLayout()
        for text, kind, action in [("Quay lại", "secondary", self.open_manager_menu)] + actions:
            button = QPushButton(text)
            button.setFont(QFont("Arial", 11, QFont.Bold))
            button.setMinimumHeight(44)
            button.setStyleSheet(self._btn_style(kind))
            button.clicked.connect(action)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.right_stack.addWidget(page)
        return table, search

    def _build_manager_list_page(self):
        self.combo_list_filter_status = QComboBox()
        self.combo_list_filter_type = QComboBox()
        self.combo_list_sort = QComboBox()
        self.equip_table, self.equip_search = self._manager_table_page(
            "Danh sách thiết bị",
            ["Tên thiết bị", "Loại", "Phòng", "Trạng thái", "Mã RFID"],
            [28, 17, 12, 15, 28],
            [
                (self.combo_list_filter_status, ["Tất cả trạng thái"] + list(EQUIPMENT_STATUS.values())),
                (self.combo_list_filter_type, ["Tất cả loại"]),
                (self.combo_list_sort, ["Tên A-Z", "Tên Z-A", "Trạng thái", "Loại thiết bị", "Phòng"]),
            ],
            [
                ("Thêm", "success", self.open_manager_add_equipment),
                ("Sửa", "primary", self.open_manager_edit_equipment),
                ("Xóa", "danger", self.delete_selected_equipment),
                ("Làm mới", "secondary", self.load_equipment_list),
            ],
        )
        self.equip_search.textChanged.connect(self._filter_equipment_list)
        for combo in (self.combo_list_filter_status, self.combo_list_filter_type, self.combo_list_sort):
            combo.currentIndexChanged.connect(self._filter_equipment_list)

    # 5. THEM THIET BI MOI
    def _build_manager_add_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        card = QFrame()
        card.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 14, 14, 14)
        c_layout.setSpacing(8)

        title = QLabel("Thêm thiết bị mới")
        title.setFont(QFont("Arial", 13, QFont.Bold))
        title.setStyleSheet("color: #111827; border: none;")
        c_layout.addWidget(title)

        self.lbl_eq_epc = QLabel("Quẹt thẻ RFID mới qua đầu đọc.")
        self.lbl_eq_epc.setFont(QFont("Arial", 11, QFont.Bold))
        self.lbl_eq_epc.setStyleSheet("color: #1d4ed8; border: none;")
        self.lbl_eq_epc.setWordWrap(True)
        c_layout.addWidget(self.lbl_eq_epc)

        lbl_name = QLabel("Tên thiết bị (tự động tạo theo loại & phòng):")
        lbl_name.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_name.setStyleSheet("color: #374151; border: none;")
        c_layout.addWidget(lbl_name)

        self.lbl_add_name_preview = QLabel("Microphone #1")
        self.lbl_add_name_preview.setFont(QFont("Arial", 12, QFont.Bold))
        self.lbl_add_name_preview.setStyleSheet(
            "background-color: #f3f4f6; color: #111827; border: 1px solid #d1d5db; border-radius: 4px; padding: 8px 10px;"
        )
        c_layout.addWidget(self.lbl_add_name_preview)

        row = QHBoxLayout()
        col1 = QVBoxLayout()
        lbl_t = QLabel("Loại:")
        lbl_t.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_t.setStyleSheet("color: #374151; border: none;")
        col1.addWidget(lbl_t)
        self.combo_eq_type = QComboBox()
        self.combo_eq_type.addItems(["Microphone", "Remote", "HDMI Cable", "Adapter", "Pointer", "Khác"])
        self.combo_eq_type.setFont(QFont("Arial", 11))
        self.combo_eq_type.setStyleSheet(self._input_style())
        self.combo_eq_type.currentIndexChanged.connect(self._update_add_name_preview)
        col1.addWidget(self.combo_eq_type)
        row.addLayout(col1)

        col2 = QVBoxLayout()
        lbl_r = QLabel("Phòng:")
        lbl_r.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_r.setStyleSheet("color: #374151; border: none;")
        col2.addWidget(lbl_r)
        self.combo_eq_room = QComboBox()
        self.combo_eq_room.addItems(["Dùng chung", "101", "102", "103", "104", "105", "201", "202", "203", "204", "205", "301", "302", "303", "304", "305"])
        self.combo_eq_room.setFont(QFont("Arial", 11))
        self.combo_eq_room.setStyleSheet(self._input_style())
        self.combo_eq_room.currentIndexChanged.connect(self._update_add_name_preview)
        col2.addWidget(self.combo_eq_room)
        row.addLayout(col2)
        c_layout.addLayout(row)

        c_layout.addStretch(1)
        layout.addWidget(card, stretch=1)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Hủy")
        btn_cancel.setFont(QFont("Arial", 11, QFont.Bold))
        btn_cancel.setMinimumHeight(46)
        btn_cancel.setStyleSheet(self._btn_style("secondary"))
        btn_cancel.clicked.connect(self.cancel_add_or_edit)
        btn_row.addWidget(btn_cancel)

        btn_save = QPushButton("Lưu thiết bị")
        btn_save.setFont(QFont("Arial", 11, QFont.Bold))
        btn_save.setMinimumHeight(46)
        btn_save.setStyleSheet(self._btn_style("success"))
        btn_save.clicked.connect(self.save_new_equipment)
        btn_row.addWidget(btn_save)
        layout.addLayout(btn_row)

        self.right_stack.addWidget(page)

    # 6. SUA THIET BI
    def _build_manager_edit_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        card = QFrame()
        card.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 14, 14, 14)
        c_layout.setSpacing(8)

        title = QLabel("Sửa thiết bị")
        title.setFont(QFont("Arial", 13, QFont.Bold))
        title.setStyleSheet("color: #111827; border: none;")
        c_layout.addWidget(title)

        self.lbl_edit_epc = QLabel("EPC: -")
        self.lbl_edit_epc.setWordWrap(True)
        self.lbl_edit_epc.setFont(QFont("Arial", 10, QFont.Bold))
        self.lbl_edit_epc.setStyleSheet("color: #4b5563; border: none;")
        c_layout.addWidget(self.lbl_edit_epc)

        lbl_en = QLabel("Tên thiết bị:")
        lbl_en.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_en.setStyleSheet("color: #374151; border: none;")
        c_layout.addWidget(lbl_en)

        self.lbl_edit_name = QLabel("-")
        self.lbl_edit_name.setWordWrap(True)
        self.lbl_edit_name.setFont(QFont("Arial", 12, QFont.Bold))
        self.lbl_edit_name.setStyleSheet(
            "background-color: #f3f4f6; color: #111827; border: 1px solid #d1d5db; border-radius: 4px; padding: 8px 10px;"
        )
        c_layout.addWidget(self.lbl_edit_name)

        row = QHBoxLayout()
        col1 = QVBoxLayout()
        lbl_t = QLabel("Loại:")
        lbl_t.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_t.setStyleSheet("color: #374151; border: none;")
        col1.addWidget(lbl_t)
        self.combo_edit_type = QComboBox()
        self.combo_edit_type.addItems(["Microphone", "Remote", "HDMI Cable", "Adapter", "Pointer", "Khác"])
        self.combo_edit_type.setFont(QFont("Arial", 11))
        self.combo_edit_type.setStyleSheet(self._input_style())
        col1.addWidget(self.combo_edit_type)
        row.addLayout(col1)

        col2 = QVBoxLayout()
        lbl_r = QLabel("Phòng:")
        lbl_r.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_r.setStyleSheet("color: #374151; border: none;")
        col2.addWidget(lbl_r)
        self.combo_edit_room = QComboBox()
        self.combo_edit_room.addItems(["Dùng chung", "101", "102", "103", "104", "105", "201", "202", "203", "204", "205", "301", "302", "303", "304", "305"])
        self.combo_edit_room.setFont(QFont("Arial", 11))
        self.combo_edit_room.setStyleSheet(self._input_style())
        col2.addWidget(self.combo_edit_room)
        row.addLayout(col2)
        c_layout.addLayout(row)

        lbl_st = QLabel("Trạng thái:")
        lbl_st.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_st.setStyleSheet("color: #374151; border: none;")
        c_layout.addWidget(lbl_st)
        self.combo_edit_status = QComboBox()
        self.combo_edit_status.addItems(["Sẵn sàng", "Hỏng", "Bảo trì", "Mất"])
        self.combo_edit_status.setFont(QFont("Arial", 11))
        self.combo_edit_status.setStyleSheet(self._input_style())
        c_layout.addWidget(self.combo_edit_status)

        c_layout.addStretch(1)
        layout.addWidget(card, stretch=1)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Hủy")
        btn_cancel.setFont(QFont("Arial", 11, QFont.Bold))
        btn_cancel.setMinimumHeight(46)
        btn_cancel.setStyleSheet(self._btn_style("secondary"))
        btn_cancel.clicked.connect(self.cancel_add_or_edit)
        btn_row.addWidget(btn_cancel)

        btn_save = QPushButton("Lưu thay đổi")
        btn_save.setFont(QFont("Arial", 11, QFont.Bold))
        btn_save.setMinimumHeight(46)
        btn_save.setStyleSheet(self._btn_style("primary"))
        btn_save.clicked.connect(self.save_edit_equipment)
        btn_row.addWidget(btn_save)
        layout.addLayout(btn_row)

        self.right_stack.addWidget(page)

    def _build_manager_history_page(self):
        self.history_status = QComboBox()
        self.history_sort = QComboBox()
        self.history_table, self.history_search = self._manager_table_page(
            "Lịch sử mượn trả",
            ["Thời gian mượn", "Giảng viên", "Thiết bị", "Trạng thái"],
            [19, 25, 38, 18],
            [
                (self.history_status, ["Tất cả trạng thái"] + list(TRANSACTION_STATUS.values())),
                (self.history_sort, ["Mới nhất trước", "Cũ nhất trước", "Theo giảng viên"]),
            ],
            [("Làm mới", "primary", self.load_manager_history)],
        )
        self.history_search.textChanged.connect(self._filter_history)
        self.history_status.currentIndexChanged.connect(self._filter_history)
        self.history_sort.currentIndexChanged.connect(self._filter_history)

    def _build_manager_incidents_page(self):
        self.combo_inc_filter_status = QComboBox()
        self.combo_inc_filter_type = QComboBox()
        self.combo_inc_sort = QComboBox()
        self.incident_table, self.incident_search = self._manager_table_page(
            "Thiết bị gặp sự cố",
            ["Thiết bị", "Tình trạng", "Người báo", "Thời gian", "Ghi chú"],
            [26, 12, 19, 18, 25],
            [
                (self.combo_inc_filter_status, ["Tất cả sự cố", "Hỏng", "Mất"]),
                (self.combo_inc_filter_type, ["Tất cả loại"]),
                (self.combo_inc_sort, ["Mới nhất trước", "Cũ nhất trước", "Theo tình trạng", "Theo tên"]),
            ],
            [
                ("Đã sửa / Sẵn sàng", "success", self.resolve_selected_incident),
                ("Làm mới", "primary", self.load_manager_incidents),
            ],
        )
        self.incident_search.textChanged.connect(self._filter_incidents)
        for combo in (self.combo_inc_filter_status, self.combo_inc_filter_type, self.combo_inc_sort):
            combo.currentIndexChanged.connect(self._filter_incidents)

    # ==========================================================================
    # DONG BO MANG VA TRANG THAI
    # ==========================================================================
    def resolve_hall_info(self):
        try:
            hall = self.data_manager.get_lecture_hall_by_code(KIOSK_HALL_CODE)
            if hall:
                self.current_hall_id = hall.get("id")
                self.current_hall_code = (hall.get("code") or KIOSK_HALL_CODE).upper()
                self.current_hall_name = hall.get("name", KIOSK_HALL_CODE)
                self.app_title.setText(f"Kiosk Thiết Bị - {self.current_hall_name} ({self.current_hall_code})")
        except Exception as e:
            print(f"[Kiosk] Hall info error: {e}")

    def on_sync_status_changed(self, snap: dict):
        if snap.get("online") and not self.current_hall_id:
            self.resolve_hall_info()
        self.update_status_badge(snap)

    def update_status_badge(self, snap: dict):
        online = bool(snap.get("online", False))
        syncing = bool(snap.get("syncing", False))
        pending = int(snap.get("pending", 0))
        conflict = int(snap.get("conflict", 0))

        if online and pending == 0 and conflict == 0:
            self.db_status_badge.setText("Máy chủ: Sẵn sàng")
            self.db_status_badge.setStyleSheet(
                "background-color: #dcfce7; color: #166534; padding: 5px 12px; border-radius: 4px; border: 1px solid #86efac;"
            )
        elif online and pending > 0:
            label = "Đang đồng bộ" if syncing else "Chờ đồng bộ"
            self.db_status_badge.setText(f"{label}: {pending}")
            self.db_status_badge.setStyleSheet(
                "background-color: #dbeafe; color: #1e40af; padding: 5px 12px; border-radius: 4px; border: 1px solid #93c5fd;"
            )
        elif online and conflict > 0:
            self.db_status_badge.setText(f"Lỗi đồng bộ: {conflict}")
            self.db_status_badge.setStyleSheet(
                "background-color: #fee2e2; color: #991b1b; padding: 5px 12px; border-radius: 4px; border: 1px solid #fca5a5;"
            )
        elif not online and pending > 0:
            self.db_status_badge.setText(f"Offline - Đang đệm: {pending}")
            self.db_status_badge.setStyleSheet(
                "background-color: #fef3c7; color: #92400e; padding: 5px 12px; border-radius: 4px; border: 1px solid #fcd34d;"
            )
        else:
            self.db_status_badge.setText("Offline - Bộ đệm sẵn sàng")
            self.db_status_badge.setStyleSheet(
                "background-color: #fef3c7; color: #92400e; padding: 5px 12px; border-radius: 4px; border: 1px solid #fcd34d;"
            )

    def check_backend_connection(self):
        snap = self.data_manager.get_status_snapshot()
        self.update_status_badge(snap)
        if snap.get("online") and not self.simulation:
            # Chạy check_and_reload_if_updated ở background thread để không chặn Qt Main Thread
            if self._face_reload_lock.acquire(blocking=False):
                def _bg_check_face_db():
                    try:
                        self.face_engine.check_and_reload_if_updated()
                    except Exception:
                        pass
                    finally:
                        self._face_reload_lock.release()

                threading.Thread(target=_bg_check_face_db, daemon=True).start()

    def update_video_feed(self, img: QImage):
        if self.current_manager is None:
            self.video_label.setPixmap(QPixmap.fromImage(img))

    # ==========================================================================
    # LUONG SONG SONG: QUET MAT + QUET RFID + TU DONG MUON / TRA
    # ==========================================================================
    def on_face_presence_changed(self, has_face: bool):
        if self.state != KioskState.UNIFIED_READY or self.current_teacher is not None:
            return
        if has_face and not self.face_failed:
            self.lbl_face_hint.setText("Đang kiểm tra khuôn mặt...")
            self.lbl_face_hint.setStyleSheet("color: #1d4ed8; border: none; padding: 2px 0;")
        elif not self.face_failed:
            self.lbl_face_hint.setText("Nhìn vào camera để định danh.")
            self.lbl_face_hint.setStyleSheet("color: #374151; border: none; padding: 2px 0;")

    def on_teacher_detected(self, teacher: dict):
        if self.state != KioskState.UNIFIED_READY:
            return

        self.current_teacher = teacher
        self.face_failed = False
        self._offline_mode_uncertain = False
        self._wrong_return_hall_msg = ""
        self.auto_mode = ""
        self.expected_borrow_items = []
        self.camera_thread.set_ai_enabled(False)

        self._face_lookup_seq += 1
        seq = self._face_lookup_seq
        teacher_snapshot = dict(teacher)

        self.status_bar.setText("Đã nhận diện khuôn mặt. Đang kiểm tra trạng thái mượn/trả...")
        self.refresh_unified_view()
        self._arm_session_timeout()

        def _lookup_worker():
            active_tx = None
            err_msg = ""
            try:
                tid = str(teacher_snapshot.get("id", "")).strip()
                uuid_pattern = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
                code = teacher_snapshot.get("employeeCode")
                db_t = self.data_manager.get_teacher_by_code(code) if code else None
                if not db_t or db_t.get("status") != "active":
                    raise OfflineBusinessError("Giảng viên chưa được đồng bộ hoặc tài khoản đã bị khóa.")
                if re.match(uuid_pattern, tid, re.IGNORECASE) and tid != db_t.get("id"):
                    raise OfflineBusinessError("Dữ liệu khuôn mặt cần đồng bộ lại.")
                tid = db_t["id"]
                teacher_snapshot.update(db_t)
                if tid and re.match(uuid_pattern, tid, re.IGNORECASE):
                    active_tx = self.data_manager.get_active_borrow(tid)
                else:
                    err_msg = "Không xác định được mã định danh giáo viên."
            except Exception as ex:
                err_msg = str(ex)
                active_tx = None

            self.sync_bridge.teacher_lookup_done.emit(seq, teacher_snapshot, active_tx, err_msg)

        threading.Thread(target=_lookup_worker, daemon=True).start()

    def _on_teacher_lookup_done(self, seq: int, teacher_snapshot: dict, active_tx: object, err_msg: str):
        # Bỏ qua kết quả cũ nếu người dùng đã hủy phiên, quét lại mặt hoặc vào chế độ quản lý
        if seq != self._face_lookup_seq or self.state != KioskState.UNIFIED_READY or self.current_teacher is None:
            return

        if err_msg:
            self.current_teacher = None
            self.auto_mode = ""
            self.refresh_unified_view()
            self.status_bar.setText(err_msg)
            self.camera_thread.set_ai_enabled(True)
            return
        if teacher_snapshot.get("id"):
            self.current_teacher["id"] = teacher_snapshot["id"]

        self.expected_borrow_items = []
        self._wrong_return_hall_msg = ""
        if isinstance(active_tx, dict) and active_tx.get("items"):
            self._offline_mode_uncertain = False
            self.auto_mode = "TRA"
            for it in active_tx["items"]:
                eq = it.get("equipment")
                if eq:
                    self.expected_borrow_items.append(eq)
            tx_hall_info = active_tx.get("lectureHall") or {}
            tx_hall_id = active_tx.get("lectureHallId") or tx_hall_info.get("id")
            tx_hall_code = (tx_hall_info.get("code") or "").strip().upper()
            wrong_hall = False
            if self.current_hall_id and tx_hall_id and str(tx_hall_id) != str(self.current_hall_id):
                wrong_hall = True
            elif self.current_hall_code and tx_hall_code and tx_hall_code != self.current_hall_code:
                wrong_hall = True
            if wrong_hall:
                tx_hall_name = tx_hall_info.get("name") or tx_hall_code or "giảng đường khác"
                tx_hall_label = f"{tx_hall_name} ({tx_hall_code})" if tx_hall_code and tx_hall_code not in tx_hall_name else tx_hall_name
                self._wrong_return_hall_msg = f"Phiếu mượn thuộc {tx_hall_label} — vui lòng trả tại tòa nhà đó."
                self.status_bar.setText(self._wrong_return_hall_msg)
            else:
                self.status_bar.setText("Đã nhận diện. Chế độ: Trả thiết bị.")
        else:
            self.auto_mode = "MUON"
            self._offline_mode_uncertain = not self.data_manager.is_online
            self._reconcile_buffered_equipments_for_borrow()
            if err_msg and "Không xác định" in err_msg:
                self.status_bar.setText(err_msg)
            elif self._offline_mode_uncertain:
                self.status_bar.setText(
                    "Offline: Chưa có dữ liệu mượn. Mặc định Mượn — chạm 'Đổi sang Trả' nếu cần."
                )

        self.refresh_unified_view()
        self._arm_session_timeout()

    def toggle_offline_mode(self):
        """Cho phép chuyển tay giữa Mượn và Trả khi offline chưa có dữ liệu đối soát."""
        if self.state != KioskState.UNIFIED_READY or not self.current_teacher or self._tx_in_flight:
            return
        if self.auto_mode == "MUON":
            self.auto_mode = "TRA"
            self.status_bar.setText("Đã chuyển sang chế độ Trả thiết bị (Offline).")
        else:
            self.auto_mode = "MUON"
            self._reconcile_buffered_equipments_for_borrow()
        self.refresh_unified_view()
        self._arm_session_timeout()

    def _is_same_hall_equipment(self, eq: Dict[str, Any]) -> bool:
        """Kiểm tra thiết bị có thuộc giảng đường hiện tại của Kiosk không."""
        eq_hall_id = eq.get("lectureHallId") or (eq.get("lectureHall") or {}).get("id")
        if self.current_hall_id and eq_hall_id:
            return str(eq_hall_id) == str(self.current_hall_id)
        eq_hall_code = ((eq.get("lectureHall") or {}).get("code") or "").strip().upper()
        if self.current_hall_code and eq_hall_code:
            return eq_hall_code == self.current_hall_code
        return True

    def _reconcile_buffered_equipments_for_borrow(self):
        """Loc lai cac mon da quet truoc khi mat xong neu che do la MUON."""
        valid = []
        rejected_status = []
        rejected_hall = []
        for eq in self.scanned_equipments:
            st = eq.get("status")
            label = eq.get("name") or eq.get("epc")
            if st != "available":
                rejected_status.append(label)
            elif not self._is_same_hall_equipment(eq):
                rejected_hall.append(label)
            else:
                valid.append(eq)
        self.scanned_equipments = valid
        msgs = []
        if rejected_status:
            msgs.append(f"không sẵn sàng: {', '.join(rejected_status)}")
        if rejected_hall:
            msgs.append(f"khác giảng đường {self.current_hall_code}: {', '.join(rejected_hall)}")
        if msgs:
            self.status_bar.setText(f"Đã bỏ thiết bị {'; '.join(msgs)}.")
        else:
            self.status_bar.setText("Đã nhận diện. Chế độ: Mượn thiết bị.")

    def on_face_scan_failed(self):
        if self.state != KioskState.UNIFIED_READY or self.current_teacher is not None:
            return
        self.face_failed = True
        self.camera_thread.set_ai_enabled(False)
        self.lbl_face_hint.setText("Không nhận diện được. Chạm 'Quét lại mặt'.")
        self.lbl_face_hint.setStyleSheet("color: #b91c1c; border: none; padding: 2px 0;")
        self.status_bar.setText("Không nhận diện được khuôn mặt.")
        self.refresh_unified_view()
        self._arm_session_timeout()

    def retry_face_only(self):
        """Quet lai khuon mat nhung GIU NGUYEN danh sach thiet bi RFID da quet."""
        if self.state != KioskState.UNIFIED_READY or self._tx_in_flight:
            return
        self._face_lookup_seq += 1
        self.current_teacher = None
        self.face_failed = False
        self._offline_mode_uncertain = False
        self._wrong_return_hall_msg = ""
        self.auto_mode = ""
        self.expected_borrow_items = []
        self.camera_thread.resume_face_scan()
        self.lbl_face_hint.setText("Nhìn vào camera để định danh.")
        self.lbl_face_hint.setStyleSheet("color: #374151; border: none; padding: 2px 0;")
        self.status_bar.setText("Mời quét lại khuôn mặt.")
        self.refresh_unified_view()
        if self.scanned_equipments:
            self._arm_session_timeout()
        else:
            self.session_timer.stop()

    def remove_last_equipment(self):
        if self.state != KioskState.UNIFIED_READY or not self.scanned_equipments:
            return
        popped = self.scanned_equipments.pop()
        popped_epc = (popped.get("epc") or "").upper()
        if popped_epc:
            self._return_item_source.pop(popped_epc, None)
        self.status_bar.setText(f"Đã bỏ: {popped.get('name', popped.get('epc'))}.")
        self.refresh_unified_view()
        self._arm_session_timeout()

    def on_rfid_scanned(self, epc_or_uid: str):
        epc = epc_or_uid.strip().upper()
        if not epc:
            return
        print(f"[RFID] {epc} (state={self.state})")

        # 1. MAN HINH CHINH SONG SONG
        if self.state == KioskState.UNIFIED_READY:
            if self._tx_in_flight:
                return
            # Uu tien kiem tra nhanh The Quan Ly trong cache cuc bo truoc (<1ms)
            cached_mgr = self.offline_store.get_manager_by_rfid(epc)
            if cached_mgr:
                try:
                    mgr = self.data_manager.get_manager_by_rfid(epc)
                except BackendAPIError as exc:
                    self.status_bar.setText(str(exc))
                    return
                if mgr:
                    self._enter_manager_mode(mgr)
                    return

            try:
                eq = self.data_manager.get_equipment_by_epc(epc)
            except Exception as e:
                self.status_bar.setText(f"Lỗi tra cứu thẻ: {e}")
                return

            if not eq:
                # Thu kiem tra xem co phai the Quan ly moi cap nhat tren server khong
                try:
                    mgr = self.data_manager.get_manager_by_rfid(epc)
                    if mgr:
                        self._enter_manager_mode(mgr)
                        return
                except Exception:
                    pass
                self.status_bar.setText(f"Thẻ {epc} chưa đăng ký.")
                return

            if any((item.get("epc") or "").upper() == epc for item in self.scanned_equipments):
                self.status_bar.setText(f"Thẻ {epc} đã có trong danh sách.")
                return

            if self.current_teacher is not None and self.auto_mode == "MUON":
                st = eq.get("status")
                if st == "borrowed":
                    self.status_bar.setText(f"'{eq.get('name')}' đang được người khác mượn.")
                    return
                if st in ("damaged", "maintenance", "lost"):
                    self.status_bar.setText(f"'{eq.get('name')}' đang ở trạng thái {st}.")
                    return
                if not self._is_same_hall_equipment(eq):
                    self.status_bar.setText(f"'{eq.get('name')}' không thuộc giảng đường {self.current_hall_code}.")
                    return

            self.scanned_equipments.append(eq)
            self._return_item_source[epc] = "rfid"
            self.reported_incidents.pop(epc, None)
            self.status_bar.setText(f"Đã nhận: {eq.get('name')} ({epc}).")
            self.refresh_unified_view()
            self._arm_session_timeout()
            return

        # 2. QUAN LY: NHAP THIET BI MOI
        if self.state == KioskState.MANAGER_ADD_EQUIPMENT:
            try:
                existing = self.data_manager.get_equipment_by_epc(epc)
                if existing:
                    self.status_bar.setText(f"Thẻ {epc} đã gắn cho '{existing.get('name')}'.")
                    return
                self.new_eq_epc = epc
                self.lbl_eq_epc.setText(f"Mã thẻ RFID: {epc}")
                self.lbl_eq_epc.setStyleSheet("color: #15803d; border: none;")
                self.status_bar.setText(f"Đã nhận thẻ {epc}.")
            except Exception as e:
                self.status_bar.setText(f"Lỗi kiểm tra thẻ: {e}")
            return

        # 3. QUAN LY: TIM NHANH TRONG DANH SACH
        if self.state == KioskState.MANAGER_EQUIPMENT_LIST:
            for row in range(self.equip_table.rowCount()):
                item = self.equip_table.item(row, 0)
                eq = item.data(Qt.UserRole)
                if (eq.get("epc") or "").strip().upper() == epc:
                    self.equip_table.setCurrentCell(row, 0)
                    self.equip_table.scrollToItem(item)
                    self.status_bar.setText(f"Tìm thấy: {eq.get('name')} ({epc}).")
                    return
            self.status_bar.setText(f"Không tìm thấy thẻ {epc} trong tòa nhà này.")

    def _enter_manager_mode(self, mgr: dict):
        hall_info = mgr.get("lectureHall") or {}
        mgr_hall_code = (hall_info.get("code") or "").upper()
        if mgr.get("status") != "active" or not mgr_hall_code:
            self.status_bar.setText("Thẻ quản lý đã bị khóa hoặc chưa được gán giảng đường.")
            return
        if mgr_hall_code != self.current_hall_code:
            self.status_bar.setText(f"Thẻ quản lý thuộc tòa {mgr_hall_code}, không phải {self.current_hall_code}.")
            return

        self.session_timer.stop()
        self._face_lookup_seq += 1
        self.current_teacher = None
        self.scanned_equipments = []
        self.expected_borrow_items = []
        self.reported_incidents = {}
        self._return_item_source = {}
        self.auto_mode = ""
        self.face_failed = False
        self._offline_mode_uncertain = False

        self.current_manager = mgr
        self.camera_thread.pause_capture()
        self.camera_card.hide()
        self.video_label.clear()
        for search in (self.equip_search, self.incident_search, self.history_search):
            search.blockSignals(True)
            search.clear()
            search.blockSignals(False)
        for combo in (self.combo_list_filter_status, self.combo_list_filter_type, self.combo_list_sort,
                      self.combo_inc_filter_status, self.combo_inc_filter_type, self.combo_inc_sort,
                      self.history_status, self.history_sort):
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self.open_manager_menu()
        self.status_bar.setText(f"Quản lý: {mgr.get('fullName', '')} ({mgr.get('managerCode', '')}).")

    def refresh_unified_view(self):
        # Cap nhat the Giao vien & Mode
        if self.current_teacher:
            name = self.current_teacher.get("name", "")
            code = self.current_teacher.get("employeeCode", "")
            self.lbl_teacher_name.setText(name)
            self.lbl_teacher_code.setText(f"Mã cán bộ: {code}")

            self.lbl_face_hint.setText(f"Đã nhận diện: {name}")
            self.lbl_face_hint.setStyleSheet("color: #15803d; border: none; padding: 2px 0;")

            if self.auto_mode == "MUON":
                self.lbl_mode_badge.setText("Tự động: MƯỢN")
                self.lbl_mode_badge.setStyleSheet(
                    "background-color: #dcfce7; color: #166534; padding: 3px 10px; border-radius: 4px; border: 1px solid #86efac;"
                )
                self.lbl_rfid_title.setText(f"Thiết bị mượn ({len(self.scanned_equipments)})")
            elif self.auto_mode == "TRA":
                if self._wrong_return_hall_msg:
                    self.lbl_mode_badge.setText("Sai tòa nhà trả")
                    self.lbl_mode_badge.setStyleSheet(
                        "background-color: #fee2e2; color: #991b1b; padding: 3px 10px; border-radius: 4px; border: 1px solid #fca5a5;"
                    )
                else:
                    self.lbl_mode_badge.setText("Tự động: TRẢ")
                    self.lbl_mode_badge.setStyleSheet(
                        "background-color: #dbeafe; color: #1e40af; padding: 3px 10px; border-radius: 4px; border: 1px solid #93c5fd;"
                    )
                self.lbl_rfid_title.setText(f"Đã chọn trả: {len(self.scanned_equipments)}")
            else:
                self.lbl_mode_badge.setText("Đang kiểm tra...")
                self.lbl_mode_badge.setStyleSheet(
                    "background-color: #f3f4f6; color: #4b5563; padding: 3px 10px; border-radius: 4px; border: 1px solid #d1d5db;"
                )
                self.lbl_rfid_title.setText(f"Thiết bị đã quét ({len(self.scanned_equipments)})")
            show_toggle = self._offline_mode_uncertain and self.auto_mode in ("MUON", "TRA")
            self.btn_toggle_mode.setVisible(show_toggle)
            if show_toggle:
                self.btn_toggle_mode.setText("Đổi sang Trả" if self.auto_mode == "MUON" else "Đổi sang Mượn")
                self.btn_toggle_mode.setEnabled(not self._tx_in_flight)
            self.btn_retry_face.setEnabled(not self._tx_in_flight)
        elif self.face_failed:
            self.btn_toggle_mode.setVisible(False)
            self.lbl_teacher_name.setText("Chưa nhận diện được")
            self.lbl_teacher_code.setText("Chạm 'Quét lại mặt' để thử lại.")
            self.lbl_mode_badge.setText("Lỗi nhận diện")
            self.lbl_mode_badge.setStyleSheet(
                "background-color: #fee2e2; color: #991b1b; padding: 3px 10px; border-radius: 4px; border: 1px solid #fca5a5;"
            )
            self.lbl_rfid_title.setText(f"Thiết bị đã quét ({len(self.scanned_equipments)})")
            self.btn_retry_face.setEnabled(True)
        else:
            self.btn_toggle_mode.setVisible(False)
            self.lbl_teacher_name.setText("Chưa xác định")
            self.lbl_teacher_code.setText("Đứng trước camera để quét mặt")
            self.lbl_mode_badge.setText("Chờ nhận diện")
            self.lbl_mode_badge.setStyleSheet(
                "background-color: #f3f4f6; color: #4b5563; padding: 3px 10px; border-radius: 4px; border: 1px solid #d1d5db;"
            )
            self.lbl_rfid_title.setText(f"Thiết bị đã quét ({len(self.scanned_equipments)})")
            self.btn_retry_face.setEnabled(False)

        # Cap nhat danh sach thiet bi
        if self.auto_mode == "TRA" and self.expected_borrow_items:
            self.items_stack.setCurrentIndex(1)
            self._rebuild_return_list()
        else:
            self.items_stack.setCurrentIndex(0)
            lines: List[str] = []
            if not self.scanned_equipments:
                lines.append("Đưa thiết bị qua đầu đọc RFID.")
                if not self.current_teacher:
                    lines.append("Có thể quét mặt và thẻ RFID cùng lúc.")
            else:
                for idx, eq in enumerate(self.scanned_equipments, 1):
                    room = f" - P{eq.get('room')}" if eq.get("room") else ""
                    lines.append(f"{idx}. {eq.get('name')}{room} ({eq.get('epc')})")
                if not self.current_teacher:
                    lines.append("")
                    lines.append("Đang giữ danh sách, chờ nhận diện khuôn mặt.")
            self.items_text.setPlainText("\n".join(lines))

        # Nut thao tac
        has_items = len(self.scanned_equipments) > 0
        has_incidents = (self.auto_mode == "TRA") and (len(self.reported_incidents) > 0)
        has_any = (self.current_teacher is not None) or has_items or has_incidents or self.face_failed
        self.btn_remove_last.setEnabled(has_items and not self._tx_in_flight)
        self.btn_clear_session.setEnabled(has_any and not self._tx_in_flight)

        if self._tx_in_flight:
            self.btn_confirm.setText("Đang xử lý giao dịch...")
            self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(False)
        elif self.current_teacher and self.auto_mode == "TRA" and self._wrong_return_hall_msg:
            self.btn_confirm.setText("Vui lòng trả đúng tòa đã mượn")
            self.btn_confirm.setStyleSheet(self._btn_style("danger"))
            self.btn_confirm.setEnabled(False)
        elif self.current_teacher and self.auto_mode in ("MUON", "TRA") and (has_items or has_incidents):
            if self.auto_mode == "MUON":
                self.btn_confirm.setText(f"Xác nhận Mượn ({len(self.scanned_equipments)})")
                self.btn_confirm.setStyleSheet(self._btn_style("success"))
            else:
                if has_items and has_incidents:
                    btn_lbl = f"Trả ({len(self.scanned_equipments)}) và báo sự cố ({len(self.reported_incidents)})"
                elif has_incidents:
                    btn_lbl = f"Xác nhận Báo sự cố ({len(self.reported_incidents)})"
                else:
                    btn_lbl = f"Xác nhận Trả ({len(self.scanned_equipments)})"
                self.btn_confirm.setText(btn_lbl)
                self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(True)
        elif self.current_teacher and self.auto_mode == "":
            self.btn_confirm.setText("Đang kiểm tra trạng thái...")
            self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(False)
        elif self.current_teacher and not (has_items or has_incidents):
            action = "mượn" if self.auto_mode == "MUON" else "trả"
            self.btn_confirm.setText(
                "Quét RFID hoặc chạm ✓ để trả" if self.auto_mode == "TRA" else f"Đưa thiết bị cần {action} vào đầu đọc"
            )
            self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(False)
        elif has_items:
            self.btn_confirm.setText("Chờ nhận diện khuôn mặt để xác nhận")
            self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(False)
        else:
            self.btn_confirm.setText("Chờ quét mặt và thiết bị")
            self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(False)

        self.right_stack.setCurrentIndex(KioskState.UNIFIED_READY)

    def _rebuild_return_list(self):
        while self.return_list_layout.count() > 0:
            item = self.return_list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()

        scanned_epcs = {(eq.get("epc") or "").upper() for eq in self.scanned_equipments}
        expected_epcs = {(exp.get("epc") or "").upper() for exp in self.expected_borrow_items}

        hint_lbl = QLabel("✓ Trả thiết bị     ! Báo hỏng hoặc mất")
        hint_lbl.setFont(QFont("Arial", 10))
        hint_lbl.setStyleSheet("color: #4b5563; border: none; padding: 2px;")
        hint_lbl.setWordWrap(True)
        hint_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.return_list_layout.addWidget(hint_lbl)

        for exp in self.expected_borrow_items:
            epc = (exp.get("epc") or "").upper()
            room = f" - P{exp.get('room')}" if exp.get("room") else ""
            is_returned = epc in scanned_epcs
            incident = self.reported_incidents.get(epc)
            if is_returned:
                status = "Đã quét RFID" if self._return_item_source.get(epc) == "rfid" else "Đã chọn trả"
                border, background, color = "#16a34a", "#ecfdf3", "#166534"
            elif incident:
                status = "Báo hỏng" if incident.get("status") == "damaged" else "Báo mất"
                border, background, color = "#dc2626", "#fff1f1", "#991b1b"
            else:
                status = "Chưa trả"
                border, background, color = "#d1d5db", "#ffffff", "#4b5563"

            row = QFrame()
            row.setStyleSheet(f"QFrame {{ background: {background}; border: 1px solid {border}; border-radius: 6px; }}")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(8, 6, 8, 6)
            row_layout.setSpacing(6)
            info = QVBoxLayout()
            info.setSpacing(2)
            name = QLabel(f"{exp.get('name') or 'Thiết bị'}{room}")
            name.setFont(QFont("Arial", 11, QFont.Bold))
            # Mã RFID có thể dài 64 ký tự liên tiếp, cho phép ngắt tại từng nhóm.
            display_epc = "\u200b".join(epc[i:i + 8] for i in range(0, len(epc), 8))
            detail = QLabel(f"{status} · {display_epc}")
            detail.setFont(QFont("Arial", 10))
            for label in (name, detail):
                label.setTextFormat(Qt.PlainText)
                label.setWordWrap(True)
                label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                label.setStyleSheet(f"color: {color}; border: none; background: transparent;")
                info.addWidget(label)
            row_layout.addLayout(info, stretch=1)

            tick = QPushButton("✓")
            alert = QPushButton("!")
            for button, fg, bg, selected in (
                (tick, "#15803d", "#f0fdf4", is_returned),
                (alert, "#b91c1c", "#fff1f1", bool(incident)),
            ):
                button.setFixedSize(44, 44)
                button.setFont(QFont("Arial", 17, QFont.Bold))
                button.setCursor(Qt.PointingHandCursor)
                button.setEnabled(not self._tx_in_flight and not self._wrong_return_hall_msg)
                button.setStyleSheet(
                    f"QPushButton {{ color: {'white' if selected else fg}; "
                    f"background: {fg if selected else bg}; border: 2px solid {fg}; border-radius: 6px; }}"
                    f"QPushButton:pressed {{ background: {fg}; color: white; }}"
                    "QPushButton:disabled { background: #f3f4f6; color: #9ca3af; border-color: #d1d5db; }"
                )
                row_layout.addWidget(button)
            tick.setToolTip("Bỏ chọn trả" if is_returned else "Đánh dấu đã trả")
            alert.setToolTip("Sửa báo cáo sự cố" if incident else "Báo hỏng hoặc mất")
            tick.clicked.connect(lambda checked=False, eq=exp: self._toggle_return_tick(eq))
            alert.clicked.connect(lambda checked=False, eq=exp: self._open_incident_popup(eq))
            self.return_list_layout.addWidget(row)
            # Tính chiều cao từ phần còn lại sau khi dành chỗ cho hai nút.
            margins = self.return_list_layout.contentsMargins()
            row_width = self.return_scroll.viewport().width() - margins.left() - margins.right()
            info_width = max(100, row_width - 2 * 44 - 2 * row_layout.spacing() - 18)
            text_height = name.heightForWidth(info_width) + detail.heightForWidth(info_width)
            row.setMinimumHeight(max(58, text_height + info.spacing() + 14))

        wrong = [eq for eq in self.scanned_equipments if (eq.get("epc") or "").upper() not in expected_epcs]
        if wrong:
            w_text = ", ".join([f"{w.get('name')} ({w.get('epc')})" for w in wrong])
            w_lbl = QLabel(f"Ngoài lượt mượn: {w_text}")
            w_lbl.setFont(QFont("Arial", 9, QFont.Bold))
            w_lbl.setStyleSheet("color: #b45309; border: none; padding: 4px 2px;")
            w_lbl.setWordWrap(True)
            w_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.return_list_layout.addWidget(w_lbl)

        self.return_list_layout.addStretch(1)

    def _toggle_return_tick(self, eq: Dict[str, Any]):
        if self.state != KioskState.UNIFIED_READY or self._tx_in_flight or self.auto_mode != "TRA":
            return
        epc = (eq.get("epc") or "").upper()
        if not epc:
            return

        existing_idx = next(
            (i for i, item in enumerate(self.scanned_equipments) if (item.get("epc") or "").upper() == epc),
            -1,
        )
        if existing_idx >= 0:
            self.scanned_equipments.pop(existing_idx)
            self._return_item_source.pop(epc, None)
            self.status_bar.setText(f"Đã bỏ chọn trả: {eq.get('name')} ({epc}).")
        else:
            self.scanned_equipments.append(dict(eq))
            self._return_item_source[epc] = "tick"
            self.reported_incidents.pop(epc, None)
            self.status_bar.setText(f"Đã đánh dấu trả: {eq.get('name')} ({epc}).")

        self.refresh_unified_view()
        self._arm_session_timeout()

    def _open_incident_popup(self, eq: Dict[str, Any]):
        if self.state != KioskState.UNIFIED_READY or self._tx_in_flight or self.auto_mode != "TRA":
            return
        epc = (eq.get("epc") or "").upper()
        if not epc:
            return

        self.session_timer.stop()
        dlg = QDialog(self)
        dlg.setWindowTitle("Báo sự cố thiết bị")
        dlg.setFixedWidth(440)
        dlg.setStyleSheet("QDialog { background-color: #ffffff; }")

        v = QVBoxLayout(dlg)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)

        lbl_title = QLabel("Báo cáo thiết bị gặp sự cố")
        lbl_title.setFont(QFont("Arial", 14, QFont.Bold))
        lbl_title.setStyleSheet("color: #111827;")
        v.addWidget(lbl_title)

        room = f" - P{eq.get('room')}" if eq.get("room") else ""
        lbl_eq = QLabel(f"Thiết bị: {eq.get('name', 'Thiết bị')}{room}\nMã thẻ RFID: {epc}")
        lbl_eq.setTextFormat(Qt.PlainText)
        lbl_eq.setWordWrap(True)
        lbl_eq.setFont(QFont("Arial", 11))
        lbl_eq.setStyleSheet("color: #374151;")
        v.addWidget(lbl_eq)

        existing_inc = self.reported_incidents.get(epc)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_damaged = QPushButton("Báo hỏng")
        btn_damaged.setFont(QFont("Arial", 11, QFont.Bold))
        btn_damaged.setMinimumHeight(46)
        btn_damaged.setStyleSheet(self._btn_style("danger"))

        btn_lost = QPushButton("Báo mất")
        btn_lost.setFont(QFont("Arial", 11, QFont.Bold))
        btn_lost.setMinimumHeight(46)
        btn_lost.setStyleSheet(
            "QPushButton { background-color: #d97706; color: #ffffff; border: 1px solid #b45309; border-radius: 6px; padding: 8px 14px; }"
            "QPushButton:pressed { background-color: #b45309; }"
        )

        btn_row.addWidget(btn_damaged)
        btn_row.addWidget(btn_lost)
        v.addLayout(btn_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        if existing_inc is not None:
            btn_clear = QPushButton("Hủy báo sự cố")
            btn_clear.setFont(QFont("Arial", 10, QFont.Bold))
            btn_clear.setMinimumHeight(40)
            btn_clear.setStyleSheet(self._btn_style("secondary"))
            action_row.addWidget(btn_clear)
        else:
            btn_clear = None

        btn_cancel = QPushButton("Đóng")
        btn_cancel.setFont(QFont("Arial", 10, QFont.Bold))
        btn_cancel.setMinimumHeight(40)
        btn_cancel.setStyleSheet(self._btn_style("secondary"))
        action_row.addWidget(btn_cancel)
        v.addLayout(action_row)

        choice = {"action": None}

        def _pick(act: str):
            choice["action"] = act
            dlg.accept()

        btn_damaged.clicked.connect(lambda: _pick("damaged"))
        btn_lost.clicked.connect(lambda: _pick("lost"))
        if btn_clear is not None:
            btn_clear.clicked.connect(lambda: _pick("clear"))
        btn_cancel.clicked.connect(dlg.reject)

        dlg.exec_()
        dlg.deleteLater()

        act = choice["action"]
        if act in ("damaged", "lost"):
            reason = "Báo hỏng khi trả" if act == "damaged" else "Báo mất khi trả"
            self.reported_incidents[epc] = {
                "equipment": dict(eq),
                "status": act,
                "reason": reason,
            }
            self.scanned_equipments = [
                item for item in self.scanned_equipments if (item.get("epc") or "").upper() != epc
            ]
            self._return_item_source.pop(epc, None)
            self.status_bar.setText(f"Đã ghi nhận báo {'hỏng' if act == 'damaged' else 'mất'}: {eq.get('name')} ({epc}).")
            self.refresh_unified_view()
        elif act == "clear":
            self.reported_incidents.pop(epc, None)
            self.status_bar.setText(f"Đã hủy báo sự cố: {eq.get('name')} ({epc}).")
            self.refresh_unified_view()

        self._arm_session_timeout()

    # ==========================================================================
    # XAC NHAN GIAO DICH (MUON / TRA TU DONG + OFFLINE FALLBACK)
    # ==========================================================================
    def get_valid_teacher_id(self) -> Optional[str]:
        if not self.current_teacher:
            return None
        tid = str(self.current_teacher.get("id", "")).strip()
        uuid_pattern = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
        if re.match(uuid_pattern, tid, re.IGNORECASE):
            return tid

        code = self.current_teacher.get("employeeCode")
        if code:
            try:
                db_t = self.data_manager.get_teacher_by_code(code)
                if db_t and db_t.get("id"):
                    self.current_teacher["id"] = db_t["id"]
                    return db_t["id"]
            except Exception as ex:
                print(f"[Kiosk] UUID lookup error ({code}): {ex}")
        return None

    def submit_transaction(self):
        if self.state != KioskState.UNIFIED_READY or self._tx_in_flight:
            return
        has_incidents = (self.auto_mode == "TRA") and (len(self.reported_incidents) > 0)
        if not self.current_teacher or (not self.scanned_equipments and not has_incidents):
            return
        if self.auto_mode not in ("MUON", "TRA"):
            return
        if self.auto_mode == "TRA" and self._wrong_return_hall_msg:
            self.status_bar.setText(self._wrong_return_hall_msg)
            return

        tid = str(self.current_teacher.get("id", "")).strip()
        uuid_pattern = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
        if not re.match(uuid_pattern, tid, re.IGNORECASE):
            self.status_bar.setText("Không xác định được mã định danh giáo viên.")
            return

        # Cảnh báo xác nhận nếu còn thiết bị chưa trả (chưa quét/tích và chưa báo sự cố)
        if self.auto_mode == "TRA" and self.expected_borrow_items:
            scanned_epcs = {(eq.get("epc") or "").upper() for eq in self.scanned_equipments}
            handled_epcs = scanned_epcs | set(self.reported_incidents.keys())
            missing_items = [
                exp for exp in self.expected_borrow_items
                if (exp.get("epc") or "").upper() not in handled_epcs
            ]
            if missing_items:
                self.session_timer.stop()
                preview = ", ".join([m.get("name") or m.get("epc") or "TB" for m in missing_items[:4]])
                if len(missing_items) > 4:
                    preview += f" và {len(missing_items) - 4} món khác"
                msg = QMessageBox(self)
                msg.setWindowTitle("Xác nhận trả thiếu thiết bị")
                msg.setIcon(QMessageBox.Warning)
                msg.setText(
                    f"Bạn đang trả thiếu {len(missing_items)} thiết bị ({preview}).\n"
                    "Xác nhận vẫn hoàn tất trả phần đã chọn?"
                )
                btn_yes = msg.addButton("Vẫn trả", QMessageBox.AcceptRole)
                btn_no = msg.addButton("Chọn tiếp", QMessageBox.RejectRole)
                msg.setDefaultButton(btn_no)
                msg.exec_()
                if msg.clickedButton() != btn_yes:
                    self._arm_session_timeout()
                    return

        self._tx_in_flight = True
        self.session_timer.stop()
        self.status_bar.setText("Đang xử lý giao dịch...")
        self.refresh_unified_view()

        teacher_snap = dict(self.current_teacher)
        equipments_snap = list(self.scanned_equipments)
        incidents_snap = dict(self.reported_incidents)
        mode_snap = self.auto_mode
        hall_id_snap = self.current_hall_id

        def _tx_worker():
            resolved_hall = None
            try:
                target_hall_id = hall_id_snap
                if not target_hall_id:
                    hall = self.data_manager.get_lecture_hall_by_code(KIOSK_HALL_CODE)
                    if hall and hall.get("id"):
                        resolved_hall = hall
                        target_hall_id = hall.get("id")

                if mode_snap == "MUON" and not target_hall_id:
                    self.sync_bridge.tx_finished.emit(
                        False,
                        mode_snap,
                        None,
                        "Không xác định được phòng học (Hall ID). Kiểm tra kết nối mạng và KIOSK_HALL_CODE.",
                        resolved_hall,
                    )
                    return

                if mode_snap == "MUON":
                    res = self.data_manager.borrow_equipments(
                        teacher=teacher_snap,
                        equipments=equipments_snap,
                        lecture_hall_id=target_hall_id,
                    )
                    self.sync_bridge.tx_finished.emit(True, mode_snap, res, "", resolved_hall)
                else:
                    epcs = [eq.get("epc") for eq in equipments_snap if eq.get("epc")]
                    reporter_name = (teacher_snap.get("name") or "").strip()
                    reporter_code = (teacher_snap.get("employeeCode") or "").strip()
                    reporter = (
                        f"{reporter_name} ({reporter_code})".strip()
                        if reporter_code
                        else (reporter_name or "Giảng viên")
                    )
                    incidents_payload = []
                    for inc in incidents_snap.values():
                        eq_obj = inc.get("equipment") or {}
                        inc_epc = (eq_obj.get("epc") or "").strip().upper()
                        if not inc_epc:
                            continue
                        inc_status = inc.get("status", "damaged")
                        incidents_payload.append(
                            {
                                "epc": inc_epc,
                                "status": inc_status,
                                "reportedBy": reporter,
                                "reason": inc.get("reason")
                                or ("Báo mất khi trả" if inc_status == "lost" else "Báo hỏng khi trả"),
                            }
                        )
                    res = self.data_manager.return_equipments(
                        teacher=teacher_snap,
                        scanned_epc_list=epcs,
                        allow_empty=bool(incidents_payload),
                        incidents=incidents_payload,
                        lecture_hall_id=target_hall_id,
                    )
                    self.sync_bridge.tx_finished.emit(True, mode_snap, res, "", resolved_hall)
            except (OfflineBusinessError, BackendAPIError) as e:
                self.sync_bridge.tx_finished.emit(False, mode_snap, None, str(e), resolved_hall)
            except Exception as e:
                self.sync_bridge.tx_finished.emit(False, mode_snap, None, f"Lỗi: {e}", resolved_hall)

        threading.Thread(target=_tx_worker, daemon=True).start()

    def _on_tx_finished(self, ok: bool, mode: str, res: object, err_msg: str, resolved_hall: object):
        self._tx_in_flight = False
        if isinstance(resolved_hall, dict) and resolved_hall.get("id"):
            self.current_hall_id = resolved_hall.get("id")
            self.current_hall_code = (resolved_hall.get("code") or KIOSK_HALL_CODE).upper()
            self.current_hall_name = resolved_hall.get("name", KIOSK_HALL_CODE)
            self.app_title.setText(f"Kiosk Thiết Bị - {self.current_hall_name} ({self.current_hall_code})")

        if not ok:
            self.refresh_unified_view()
            self.status_bar.setText(err_msg or "Giao dịch thất bại.")
            self._arm_session_timeout()
            return

        teacher_name = (self.current_teacher or {}).get("name", "")
        res_dict = res if isinstance(res, dict) else {}
        is_offline = bool(res_dict.get("offline"))

        if mode == "MUON":
            title = "Mượn thành công (Offline)" if is_offline else "Mượn thiết bị thành công"
            body = f"Giáo viên: {teacher_name}\nSố lượng: {len(self.scanned_equipments)} thiết bị."
            if is_offline:
                body += "\nĐã lưu bộ đệm cục bộ, sẽ tự đồng bộ khi có mạng."
            self._show_result_screen(title, body, is_error=False)
        else:
            returned_count = 0
            reported_count = 0
            missing_count = 0
            wrong_count = 0
            for it in res_dict.get("items") or []:
                st = (it.get("itemStatus") or "").upper()
                if st == "RETURNED":
                    returned_count += 1
                elif st in ("DAMAGED", "LOST"):
                    reported_count += 1
                elif st == "MISSING":
                    missing_count += 1
                elif st == "WRONG":
                    wrong_count += 1

            reported_count = max(reported_count, int(res_dict.get("reportedIncidentsCount") or 0))
            title = "Trả hoàn tất (Offline)" if is_offline else "Trả thiết bị hoàn tất"
            lines = [
                f"Giáo viên: {teacher_name}",
                f"Đã trả: {returned_count} thiết bị.",
            ]
            if reported_count > 0:
                lines.append(f"Báo sự cố (hỏng / mất): {reported_count} thiết bị.")
            if missing_count > 0:
                lines.append(f"Còn thiếu: {missing_count} thiết bị.")
            if wrong_count > 0:
                lines.append(f"Ngoài lượt mượn: {wrong_count} thiết bị.")
            if is_offline:
                lines.append("Đã lưu bộ đệm cục bộ, sẽ tự đồng bộ khi có mạng.")
            self._show_result_screen(title, "\n".join(lines), is_error=False)

    def _show_result_screen(self, title: str, body: str, is_error: bool = False):
        self.state = KioskState.TRANSACTION_RESULT
        self.camera_thread.set_ai_enabled(False)
        self.lbl_result_title.setText(title)
        color = "#b91c1c" if is_error else "#15803d"
        self.lbl_result_title.setStyleSheet(f"color: {color}; border: none;")
        self.lbl_result_body.setText(body)
        self.right_stack.setCurrentIndex(KioskState.TRANSACTION_RESULT)
        self.status_bar.setText("Giao dịch hoàn tất.")
        self.session_timer.start(int(RESULT_DISPLAY_SEC * 1000))

    # ==========================================================================
    # QUAN LY TOA NHA (TOUCH CRUD)
    # ==========================================================================
    def open_manager_menu(self):
        self.state = KioskState.MANAGER_MODE
        if self.current_manager:
            hall = self.current_manager.get("lectureHall") or {}
            hall_name = hall.get("name") or self.current_hall_name
            self.lbl_manager_info.setText(
                f"Cán bộ: {self.current_manager.get('fullName', '')} ({self.current_manager.get('managerCode', '')}) - Tòa {hall_name}"
            )
        self.right_stack.setCurrentIndex(KioskState.MANAGER_MODE)
        self.session_timer.start(60 * 1000)

    def open_manager_equipment_list(self):
        self.state = KioskState.MANAGER_EQUIPMENT_LIST
        self.right_stack.setCurrentIndex(KioskState.MANAGER_EQUIPMENT_LIST)
        self.load_equipment_list()

    def _manager_hall_rows(self, records):
        hall_id = (self.current_manager or {}).get("lectureHallId") or self.current_hall_id
        if not hall_id:
            return []
        return [
            row for row in records
            if (row.get("lectureHallId") or (row.get("lectureHall") or {}).get("id")) == hall_id
        ]

    def _set_type_options(self, combo, items):
        selected = combo.currentText()
        types = sorted({item["type"] for item in items if item.get("type")}, key=str.casefold)
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(["Tất cả loại"] + types)
        combo.setCurrentIndex(max(0, combo.findText(selected)))
        combo.blockSignals(False)

    def _filter_equipment_rows(self, data, status, kind, query):
        for eq in data:
            if status.currentIndex() and EQUIPMENT_STATUS.get(eq.get("status")) != status.currentText():
                continue
            if kind.currentIndex() and eq.get("type") != kind.currentText():
                continue
            if query and not any(query in str(eq.get(field) or "").casefold()
                                 for field in ("name", "epc", "room", "type", "reportedBy", "reportReason", "notes")):
                continue
            yield eq

    def _show_manager_rows(self, table, rows, unit):
        table.set_rows(rows)
        note = " (Offline)" if self.data_manager.should_use_local_store() else ""
        self.status_bar.setText(f"Hiển thị {len(rows)} {unit}.{note}")
        self.session_timer.start(90000)

    def load_equipment_list(self):
        try:
            self._equip_list_data = self._manager_hall_rows(self.data_manager.get_all_equipments())
            self._set_type_options(self.combo_list_filter_type, self._equip_list_data)
            self._filter_equipment_list()
        except Exception as e:
            self._equip_list_data = []
            self.equip_table.set_rows([])
            self.status_bar.setText(f"Lỗi tải danh sách: {e}")

    def _filter_equipment_list(self):
        items = list(self._filter_equipment_rows(
            self._equip_list_data, self.combo_list_filter_status, self.combo_list_filter_type,
            self.equip_search.text().strip().casefold(),
        ))
        sort_index = self.combo_list_sort.currentIndex()
        field = ["name", "name", "status", "type", "room"][sort_index]
        items.sort(key=lambda eq: str(eq.get(field) or "").casefold(), reverse=sort_index == 1)
        rows = [(eq, [eq.get("name"), eq.get("type"), eq.get("room") or "Dùng chung",
                      EQUIPMENT_STATUS.get(eq.get("status"), "-"), eq.get("epc")]) for eq in items]
        self._show_manager_rows(self.equip_table, rows, "thiết bị")

    def _get_selected_equip(self):
        return self.equip_table.selected_record()

    def _update_add_name_preview(self):
        eq_type = self.combo_eq_type.currentText()
        room = self.combo_eq_room.currentText()
        same_count = sum(1 for e in self._equip_list_data if (e.get("type") or "").lower() == eq_type.lower())
        seq = same_count + 1
        if room and room != "Dùng chung":
            self.lbl_add_name_preview.setText(f"{eq_type} #{seq} - P{room}")
        else:
            self.lbl_add_name_preview.setText(f"{eq_type} #{seq}")

    def open_manager_add_equipment(self):
        self._came_from_equip_list = True
        self.state = KioskState.MANAGER_ADD_EQUIPMENT
        self.new_eq_epc = None
        self.combo_eq_type.setCurrentIndex(0)
        self.combo_eq_room.setCurrentIndex(0)
        self._update_add_name_preview()
        self.lbl_eq_epc.setText("Quẹt thẻ RFID mới qua đầu đọc.")
        self.lbl_eq_epc.setStyleSheet("color: #1d4ed8; border: none;")
        self.right_stack.setCurrentIndex(KioskState.MANAGER_ADD_EQUIPMENT)
        self.session_timer.start(90 * 1000)

    def open_manager_edit_equipment(self):
        eq = self._get_selected_equip()
        if not eq:
            self.status_bar.setText("Chọn một thiết bị trong bảng trước khi sửa.")
            return
        if eq.get("status") == "borrowed":
            self.status_bar.setText("Thiết bị đang được mượn. Vui lòng trả trước khi sửa.")
            return
        self._came_from_equip_list = True
        self._edit_eq_id = eq.get("id", "")
        self._edit_eq_epc = eq.get("epc", "")
        self.lbl_edit_epc.setText(f"EPC: {self._edit_eq_epc}")
        self.lbl_edit_name.setText(eq.get("name", ""))
        eq_type = eq.get("type") or "Khác"
        if self.combo_edit_type.findText(eq_type) < 0:
            self.combo_edit_type.addItem(eq_type)
        self.combo_edit_type.setCurrentText(eq_type)
        room_val = eq.get("room") or "Dùng chung"
        if self.combo_edit_room.findText(room_val) < 0:
            self.combo_edit_room.addItem(room_val)
        self.combo_edit_room.setCurrentText(room_val)
        st_rev = {"available": "Sẵn sàng", "damaged": "Hỏng", "maintenance": "Bảo trì", "lost": "Mất"}
        st_idx = self.combo_edit_status.findText(st_rev.get(eq.get("status", "available"), "Sẵn sàng"))
        self.combo_edit_status.setCurrentIndex(st_idx if st_idx >= 0 else 0)
        self.state = KioskState.MANAGER_EDIT_EQUIPMENT
        self.right_stack.setCurrentIndex(KioskState.MANAGER_EDIT_EQUIPMENT)
        self.session_timer.start(90 * 1000)

    def cancel_add_or_edit(self):
        if self._came_from_equip_list:
            self._came_from_equip_list = False
            self.open_manager_equipment_list()
        else:
            self.open_manager_menu()

    def save_new_equipment(self):
        if not self.new_eq_epc:
            self.status_bar.setText("Chưa quẹt thẻ RFID.")
            return
        eq_type = self.combo_eq_type.currentText()
        room_sel = self.combo_eq_room.currentText()
        room = None if room_sel == "Dùng chung" else room_sel
        self._update_add_name_preview()
        name = self.lbl_add_name_preview.text().strip()
        hall_id = (self.current_manager or {}).get("lectureHallId") or self.current_hall_id
        mgr_id = (self.current_manager or {}).get("id")
        try:
            res = self.data_manager.create_equipment(
                epc=self.new_eq_epc,
                name=name,
                eq_type=eq_type,
                lecture_hall_id=hall_id,
                created_by_manager_id=mgr_id,
                room=room,
            )
            note = " (Offline)" if isinstance(res, dict) and res.get("offline") else ""
            self.status_bar.setText(f"Đã lưu '{name}'.{note}")
            self.new_eq_epc = None
            self.combo_eq_type.setCurrentIndex(0)
            self.combo_eq_room.setCurrentIndex(0)
            self._update_add_name_preview()
            self.lbl_eq_epc.setText("Đã lưu. Quẹt thẻ tiếp theo nếu cần.")
            self.session_timer.start(90 * 1000)
        except Exception as e:
            self.status_bar.setText(f"Lỗi lưu thiết bị: {e}")

    def save_edit_equipment(self):
        name = self.lbl_edit_name.text().strip()
        st_map = {"Sẵn sàng": "available", "Hỏng": "damaged", "Bảo trì": "maintenance", "Mất": "lost"}
        room_sel = self.combo_edit_room.currentText()
        room = None if room_sel == "Dùng chung" else room_sel
        new_status = st_map.get(self.combo_edit_status.currentText(), "available")
        data: Dict[str, Any] = {
            "name": name,
            "type": self.combo_edit_type.currentText(),
            "room": room,
            "status": new_status,
        }
        if new_status == "available":
            data["reportedBy"] = None
            data["reportedAt"] = None
            data["reportReason"] = None
        try:
            res = self.data_manager.update_equipment(self._edit_eq_id, data)
            note = " (Offline)" if isinstance(res, dict) and res.get("offline") else ""
            self.status_bar.setText(f"Đã cập nhật '{name}'.{note}")
            self.open_manager_equipment_list()
        except Exception as e:
            self.status_bar.setText(f"Lỗi cập nhật: {e}")

    def delete_selected_equipment(self):
        eq = self._get_selected_equip()
        if not eq:
            self.status_bar.setText("Chọn một thiết bị trong bảng trước khi xóa.")
            return
        eq_name = eq.get("name", "")
        reply = QMessageBox.question(
            self,
            "Xác nhận xóa",
            f"Xóa thiết bị '{eq_name}' ({eq.get('epc', '')})?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            res = self.data_manager.delete_equipment(eq.get("id", ""))
            note = " (Offline)" if isinstance(res, dict) and res.get("offline") else ""
            self.status_bar.setText(f"Đã xóa '{eq_name}'.{note}")
            self.load_equipment_list()
        except Exception as e:
            self.status_bar.setText(f"Lỗi xóa thiết bị: {e}")

    def open_manager_history(self):
        self.state = KioskState.MANAGER_VIEW_HISTORY
        self.right_stack.setCurrentIndex(KioskState.MANAGER_VIEW_HISTORY)
        self.load_manager_history()

    def load_manager_history(self):
        try:
            self._history_data = self._manager_hall_rows(self.data_manager.get_transactions())
            self._filter_history()
        except Exception as e:
            self._history_data = []
            self.history_table.set_rows([])
            self.status_bar.setText(f"Lỗi tải lịch sử: {e}")

    def _filter_history(self):
        rows = []
        query = self.history_search.text().strip().casefold()
        for tx in self._history_data:
            status = TRANSACTION_STATUS.get(tx.get("status"), tx.get("status") or "-")
            if self.history_status.currentIndex() and status != self.history_status.currentText():
                continue
            teacher = tx.get("teacher") or {}
            name = teacher.get("name") or "Chưa rõ"
            code = teacher.get("employeeCode") or ""
            teacher_label = f"{name}\n{code}" if code else name
            items = []
            for item in tx.get("items") or []:
                eq = item.get("equipment") or {}
                label = eq.get("name") or eq.get("epc") or "Thiết bị"
                if item.get("itemStatus") in ("damaged", "lost", "missing", "wrong"):
                    detail = {"damaged": "Hỏng", "lost": "Mất", "missing": "Trả thiếu", "wrong": "Sai thiết bị"}
                    label += f" ({detail[item['itemStatus']]})"
                items.append(label)
            created = (tx.get("createdAt") or "")[:16].replace("T", " ")
            if tx.get("offline"):
                status += "\nOffline"
            values = [created or "-", teacher_label, "\n".join(items) or "—", status]
            if query and query not in " ".join(values).casefold() and query not in str(tx.get("id") or "").casefold():
                continue
            rows.append((tx, values))
        order = self.history_sort.currentIndex()
        rows.sort(key=lambda row: row[1][1 if order == 2 else 0].casefold(), reverse=order == 0)
        self._show_manager_rows(self.history_table, rows, "giao dịch")

    def open_manager_incidents(self):
        self.state = KioskState.MANAGER_INCIDENTS
        self.right_stack.setCurrentIndex(KioskState.MANAGER_INCIDENTS)
        self.load_manager_incidents()

    def load_manager_incidents(self):
        try:
            items = self._manager_hall_rows(self.data_manager.get_all_equipments())
            self._incident_list_data = [eq for eq in items if eq.get("status") in ("damaged", "lost")]
            self._set_type_options(self.combo_inc_filter_type, self._incident_list_data)
            self._filter_incidents()
        except Exception as e:
            self._incident_list_data = []
            self.incident_table.set_rows([])
            self.status_bar.setText(f"Lỗi tải danh sách sự cố: {e}")

    def _filter_incidents(self):
        incidents = list(self._filter_equipment_rows(
            self._incident_list_data, self.combo_inc_filter_status, self.combo_inc_filter_type,
            self.incident_search.text().strip().casefold(),
        ))
        rows = []
        for eq in incidents:
            name = f"{eq.get('name') or 'Thiết bị'}\n{eq.get('epc') or ''}"
            raw_time = eq.get("reportedAt") or eq.get("updatedAt") or ""
            values = [name, EQUIPMENT_STATUS[eq["status"]], eq.get("reportedBy"),
                      str(raw_time)[:16].replace("T", " "), eq.get("reportReason") or eq.get("notes")]
            rows.append((eq, values))
        order = self.combo_inc_sort.currentIndex()
        sort_column = [3, 3, 1, 0][order]
        rows.sort(key=lambda row: row[1][sort_column].casefold(), reverse=order == 0)
        self._show_manager_rows(self.incident_table, rows, "thiết bị gặp sự cố")

    def resolve_selected_incident(self):
        eq = self.incident_table.selected_record()
        if eq is None:
            self.status_bar.setText("Chọn một thiết bị gặp sự cố trong bảng trước.")
            return
        eq_name = eq.get("name", "")
        reply = QMessageBox.question(
            self,
            "Xác nhận khắc phục",
            f"Đánh dấu thiết bị '{eq_name}' ({eq.get('epc', '')}) đã sửa / sẵn sàng sử dụng lại?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            res = self.data_manager.update_equipment(
                eq.get("id", ""),
                {
                    "status": "available",
                    "reportedBy": None,
                    "reportedAt": None,
                    "reportReason": None,
                },
            )
            note = " (Offline)" if isinstance(res, dict) and res.get("offline") else ""
            self.status_bar.setText(f"Đã chuyển '{eq_name}' về Sẵn sàng.{note}")
            self.load_manager_incidents()
        except Exception as e:
            self.status_bar.setText(f"Lỗi cập nhật trạng thái: {e}")

    # ==========================================================================
    # RESET PHIEN & PHIM TEST
    # ==========================================================================
    def _arm_session_timeout(self):
        self.session_timer.start(SESSION_TIMEOUT_SEC * 1000)

    def on_session_timeout(self):
        self.reset_to_ready()

    def reset_to_ready(self):
        self.session_timer.stop()
        self._face_lookup_seq += 1
        self._tx_in_flight = False
        self.state = KioskState.UNIFIED_READY
        self.current_teacher = None
        self.current_manager = None
        self.face_failed = False
        self._offline_mode_uncertain = False
        self._wrong_return_hall_msg = ""
        self.auto_mode = ""
        self.scanned_equipments = []
        self.expected_borrow_items = []
        self.reported_incidents = {}
        self._return_item_source = {}
        self._incident_list_data = []
        self._history_data = []
        for table in (self.equip_table, self.incident_table, self.history_table):
            table.set_rows([])
        self.new_eq_epc = None
        self._came_from_equip_list = False
        self._equip_list_data = []
        self._edit_eq_id = ""
        self._edit_eq_epc = ""

        self.lbl_face_hint.setText("Nhìn vào camera để định danh.")
        self.lbl_face_hint.setStyleSheet("color: #374151; border: none; padding: 2px 0;")
        self.status_bar.setText("Sẵn sàng.")
        self.refresh_unified_view()
        self.camera_card.show()
        self.camera_thread.resume_capture()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            if self.state != KioskState.UNIFIED_READY:
                self.reset_to_ready()
            else:
                self.close()
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self.state == KioskState.UNIFIED_READY:
            if self.btn_confirm.isEnabled():
                self.submit_transaction()
        elif not self.demo_keys:
            super().keyPressEvent(event)
        elif key == Qt.Key_M:
            target_key = "EPC-MGR-001"
            try:
                for m in self.data_manager.get_managers():
                    h_code = ((m.get("lectureHall") or {}).get("code") or "").upper()
                    if h_code == self.current_hall_code and m.get("rfidCardEpc"):
                        target_key = m.get("rfidCardEpc")
                        break
            except Exception:
                pass
            self.rfid_service.trigger_tag(target_key)
        elif key == Qt.Key_T and self.state == KioskState.UNIFIED_READY:
            teachers = self.face_engine.known_teachers or self.data_manager.get_teachers()
            if teachers:
                t = teachers[self.test_teacher_index % len(teachers)]
                self.test_teacher_index += 1
                self.on_teacher_detected(t)
        elif key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4, Qt.Key_5, Qt.Key_6, Qt.Key_7, Qt.Key_8, Qt.Key_9):
            key_char = chr(key)
            if key_char in DEMO_TAGS:
                self.rfid_service.trigger_tag(DEMO_TAGS[key_char]["epc"])

    def closeEvent(self, event):
        try:
            self.data_manager.stop_sync_worker()
            self.camera_thread.stop()
            self.rfid_thread.stop()
        except Exception:
            pass
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Arial", 11))
    window = KioskUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
