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

AI_SRC = os.path.join(KIOSK_ROOT, "ai_module", "src")
if AI_SRC not in sys.path:
    sys.path.insert(0, AI_SRC)

IOT_SRC = os.path.join(KIOSK_ROOT, "iot_core", "src")
if IOT_SRC not in sys.path:
    sys.path.insert(0, IOT_SRC)

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QVBoxLayout, QWidget,
    QHBoxLayout, QFrame, QPushButton, QLineEdit, QComboBox,
    QTextEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QStackedWidget
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QObject
from PyQt5.QtGui import QImage, QPixmap, QFont, QColor

from config import (
    SCAN_TIMEOUT, RECOGNITION_TOLERANCE, DEMO_TAGS,
    FRAME_WIDTH, FRAME_HEIGHT, CAMERA_INDEX, KIOSK_HALL_CODE,
    USE_CSI_CAMERA, get_jetson_csi_pipeline, IS_JETSON
)
from api_client import KioskAPIClient, BackendAPIError
from offline_store import OfflineStore, OfflineBusinessError
from data_manager import KioskDataManager
from face_engine import FaceEngine
from rfid_service import RFIDService

try:
    import face_recognition
    HAS_FACE_RECOGNITION = True
except ImportError:
    HAS_FACE_RECOGNITION = False


SESSION_TIMEOUT_SEC = 25
RESULT_DISPLAY_SEC = 5.0
MIN_FACE_WIDTH_PX = 80  # Chong nhan nham nguoi di ngang qua phia sau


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

    def run(self):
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
            scaled_img = qt_img.scaled(520, 390, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.frame_ready.emit(scaled_img)

            time.sleep(0.02)

        if cap is not None and cap.isOpened():
            cap.release()

    def stop(self):
        self.running = False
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
    def __init__(self):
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
        self.api_client = KioskAPIClient()
        self.offline_store = OfflineStore()
        self.data_manager = KioskDataManager(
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

        self.face_engine = FaceEngine(api_client=self.api_client)
        self.face_engine.load_known_teachers(sync_with_backend=self.data_manager.is_online)
        self.rfid_service = RFIDService()

        # Trang thai phien lam viec song song
        self.state = KioskState.UNIFIED_READY
        self.current_teacher: Optional[Dict[str, Any]] = None
        self.face_failed = False
        self._offline_mode_uncertain = False
        self.auto_mode = ""  # "", "MUON", "TRA"
        self.scanned_equipments: List[Dict[str, Any]] = []
        self.expected_borrow_items: List[Dict[str, Any]] = []
        self._face_lookup_seq = 0
        self._tx_in_flight = False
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
        left_col = QVBoxLayout()
        left_col.setSpacing(8)

        cam_card = QFrame()
        cam_card.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }"
        )
        cam_layout = QVBoxLayout(cam_card)
        cam_layout.setContentsMargins(8, 8, 8, 8)
        cam_layout.setSpacing(6)

        cam_header = QLabel("Camera nhận diện")
        cam_header.setFont(QFont("Arial", 11, QFont.Bold))
        cam_header.setStyleSheet("color: #374151; border: none;")
        cam_layout.addWidget(cam_header)

        self.video_label = QLabel()
        self.video_label.setFixedSize(520, 390)
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setStyleSheet("background-color: #e5e7eb; border: 1px solid #d1d5db; border-radius: 4px;")
        cam_layout.addWidget(self.video_label)

        self.lbl_face_hint = QLabel("Nhìn vào camera để định danh.")
        self.lbl_face_hint.setFont(QFont("Arial", 11))
        self.lbl_face_hint.setStyleSheet("color: #374151; border: none; padding: 2px 0;")
        cam_layout.addWidget(self.lbl_face_hint)

        left_col.addWidget(cam_card)

        self.status_bar = QLabel("Sẵn sàng.")
        self.status_bar.setFont(QFont("Arial", 10))
        self.status_bar.setWordWrap(True)
        self.status_bar.setStyleSheet(
            "background-color: #ffffff; color: #374151; border: 1px solid #d1d5db; border-radius: 6px; padding: 8px 10px;"
        )
        left_col.addWidget(self.status_bar)
        left_col.addStretch(1)

        body.addLayout(left_col, stretch=5)

        # -- COT PHAI: STACK CAC MAN HINH NGHIEP VU --
        self.right_stack = QStackedWidget()
        body.addWidget(self.right_stack, stretch=5)

        self._build_unified_page()
        self._build_result_page()
        self._build_manager_menu_page()
        self._build_manager_list_page()
        self._build_manager_add_page()
        self._build_manager_edit_page()
        self._build_manager_history_page()

        root.addLayout(body)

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
            QLineEdit, QComboBox {
                background-color: #ffffff; color: #111827;
                border: 1px solid #9ca3af; border-radius: 4px; padding: 7px 10px;
            }
            QLineEdit:focus, QComboBox:focus { border: 1px solid #1d4ed8; }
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
        self.lbl_teacher_name.setFont(QFont("Arial", 14, QFont.Bold))
        self.lbl_teacher_name.setStyleSheet("color: #111827; border: none;")

        self.lbl_teacher_code = QLabel("Đứng trước camera để quét mặt")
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
        self.lbl_rfid_title.setFont(QFont("Arial", 11, QFont.Bold))
        self.lbl_rfid_title.setStyleSheet("color: #111827; border: none;")
        r_header.addWidget(self.lbl_rfid_title)
        r_header.addStretch(1)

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

        self.items_text = QTextEdit()
        self.items_text.setReadOnly(True)
        self.items_text.setFont(QFont("Arial", 11))
        self.items_text.setStyleSheet(
            "QTextEdit { background-color: #f9fafb; color: #1f2937; border: 1px solid #e5e7eb; border-radius: 4px; padding: 8px; }"
        )
        r_layout.addWidget(self.items_text, stretch=1)

        layout.addWidget(rfid_card, stretch=1)

        # Nut Xac Nhan chinh
        self.btn_confirm = QPushButton("Chờ nhận diện khuôn mặt")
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

        c_layout.addStretch(1)
        layout.addWidget(card, stretch=1)

        btn_exit = QPushButton("Thoát chế độ quản lý")
        btn_exit.setFont(QFont("Arial", 12, QFont.Bold))
        btn_exit.setMinimumHeight(48)
        btn_exit.setStyleSheet(self._btn_style("danger"))
        btn_exit.clicked.connect(self.reset_to_ready)
        layout.addWidget(btn_exit)

        self.right_stack.addWidget(page)

    # 4. DANH SACH THIET BI (CRUD)
    def _build_manager_list_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        card = QFrame()
        card.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(12, 12, 12, 12)
        c_layout.setSpacing(8)

        title = QLabel("Danh sách thiết bị")
        title.setFont(QFont("Arial", 13, QFont.Bold))
        title.setStyleSheet("color: #111827; border: none;")
        c_layout.addWidget(title)

        self.equip_table = QTableWidget()
        self.equip_table.setColumnCount(5)
        self.equip_table.setHorizontalHeaderLabels(["Tên", "Loại", "Phòng", "Trạng thái", "EPC"])
        self.equip_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.equip_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.equip_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.equip_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.equip_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.equip_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.equip_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.equip_table.setAlternatingRowColors(True)
        self.equip_table.setStyleSheet("""
            QTableWidget {
                background-color: #ffffff; color: #1f2937;
                border: 1px solid #d1d5db; gridline-color: #e5e7eb; font-size: 11px;
            }
            QTableWidget::item:selected { background-color: #dbeafe; color: #1e3a8a; }
            QHeaderView::section {
                background-color: #f3f4f6; color: #374151; padding: 5px;
                border: 1px solid #d1d5db; font-weight: bold; font-size: 11px;
            }
        """)
        c_layout.addWidget(self.equip_table, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        btn_add = QPushButton("Thêm")
        btn_add.setFont(QFont("Arial", 10, QFont.Bold))
        btn_add.setMinimumHeight(40)
        btn_add.setStyleSheet(self._btn_style("success"))
        btn_add.clicked.connect(self.open_manager_add_equipment)
        btn_row.addWidget(btn_add)

        btn_edit = QPushButton("Sửa")
        btn_edit.setFont(QFont("Arial", 10, QFont.Bold))
        btn_edit.setMinimumHeight(40)
        btn_edit.setStyleSheet(self._btn_style("primary"))
        btn_edit.clicked.connect(self.open_manager_edit_equipment)
        btn_row.addWidget(btn_edit)

        btn_del = QPushButton("Xóa")
        btn_del.setFont(QFont("Arial", 10, QFont.Bold))
        btn_del.setMinimumHeight(40)
        btn_del.setStyleSheet(self._btn_style("danger"))
        btn_del.clicked.connect(self.delete_selected_equipment)
        btn_row.addWidget(btn_del)

        btn_ref = QPushButton("Làm mới")
        btn_ref.setFont(QFont("Arial", 10))
        btn_ref.setMinimumHeight(40)
        btn_ref.setStyleSheet(self._btn_style("secondary"))
        btn_ref.clicked.connect(self.load_equipment_list)
        btn_row.addWidget(btn_ref)

        c_layout.addLayout(btn_row)
        layout.addWidget(card, stretch=1)

        btn_back = QPushButton("Quay lại")
        btn_back.setFont(QFont("Arial", 11, QFont.Bold))
        btn_back.setMinimumHeight(44)
        btn_back.setStyleSheet(self._btn_style("secondary"))
        btn_back.clicked.connect(self.open_manager_menu)
        layout.addWidget(btn_back)

        self.right_stack.addWidget(page)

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

        lbl_name = QLabel("Tên thiết bị:")
        lbl_name.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_name.setStyleSheet("color: #374151; border: none;")
        c_layout.addWidget(lbl_name)

        self.input_eq_name = QLineEdit()
        self.input_eq_name.setPlaceholderText("VD: Micro P101")
        self.input_eq_name.setFont(QFont("Arial", 11))
        self.input_eq_name.setStyleSheet(self._input_style())
        c_layout.addWidget(self.input_eq_name)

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
        col1.addWidget(self.combo_eq_type)
        row.addLayout(col1)

        col2 = QVBoxLayout()
        lbl_r = QLabel("Phòng:")
        lbl_r.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_r.setStyleSheet("color: #374151; border: none;")
        col2.addWidget(lbl_r)
        self.input_eq_room = QLineEdit()
        self.input_eq_room.setPlaceholderText("VD: 101")
        self.input_eq_room.setFont(QFont("Arial", 11))
        self.input_eq_room.setStyleSheet(self._input_style())
        col2.addWidget(self.input_eq_room)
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
        self.lbl_edit_epc.setFont(QFont("Arial", 10, QFont.Bold))
        self.lbl_edit_epc.setStyleSheet("color: #4b5563; border: none;")
        c_layout.addWidget(self.lbl_edit_epc)

        lbl_en = QLabel("Tên thiết bị:")
        lbl_en.setFont(QFont("Arial", 10, QFont.Bold))
        lbl_en.setStyleSheet("color: #374151; border: none;")
        c_layout.addWidget(lbl_en)

        self.input_edit_name = QLineEdit()
        self.input_edit_name.setFont(QFont("Arial", 11))
        self.input_edit_name.setStyleSheet(self._input_style())
        c_layout.addWidget(self.input_edit_name)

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
        self.input_edit_room = QLineEdit()
        self.input_edit_room.setFont(QFont("Arial", 11))
        self.input_edit_room.setStyleSheet(self._input_style())
        col2.addWidget(self.input_edit_room)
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

        btn_save = QPushButton("Lưu thay đổi")
        btn_save.setFont(QFont("Arial", 11, QFont.Bold))
        btn_save.setMinimumHeight(46)
        btn_save.setStyleSheet(self._btn_style("primary"))
        btn_save.clicked.connect(self.save_edit_equipment)
        btn_row.addWidget(btn_save)
        layout.addLayout(btn_row)

        self.right_stack.addWidget(page)

    # 7. LICH SU MUON TRA
    def _build_manager_history_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        card = QFrame()
        card.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #d1d5db; border-radius: 6px; }")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(12, 12, 12, 12)
        c_layout.setSpacing(8)

        title = QLabel("Lịch sử mượn trả")
        title.setFont(QFont("Arial", 13, QFont.Bold))
        title.setStyleSheet("color: #111827; border: none;")
        c_layout.addWidget(title)

        self.history_text = QTextEdit()
        self.history_text.setReadOnly(True)
        self.history_text.setFont(QFont("Arial", 10))
        self.history_text.setStyleSheet(
            "QTextEdit { background-color: #f9fafb; color: #1f2937; border: 1px solid #d1d5db; border-radius: 4px; padding: 8px; }"
        )
        c_layout.addWidget(self.history_text, stretch=1)

        layout.addWidget(card, stretch=1)

        btn_row = QHBoxLayout()
        btn_back = QPushButton("Quay lại")
        btn_back.setFont(QFont("Arial", 11, QFont.Bold))
        btn_back.setMinimumHeight(44)
        btn_back.setStyleSheet(self._btn_style("secondary"))
        btn_back.clicked.connect(self.open_manager_menu)
        btn_row.addWidget(btn_back)

        btn_ref = QPushButton("Làm mới")
        btn_ref.setFont(QFont("Arial", 11, QFont.Bold))
        btn_ref.setMinimumHeight(44)
        btn_ref.setStyleSheet(self._btn_style("primary"))
        btn_ref.clicked.connect(self.load_manager_history)
        btn_row.addWidget(btn_ref)
        layout.addLayout(btn_row)

        self.right_stack.addWidget(page)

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
        if snap.get("online"):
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
                if not re.match(uuid_pattern, tid, re.IGNORECASE):
                    code = teacher_snapshot.get("employeeCode")
                    if code:
                        db_t = self.data_manager.get_teacher_by_code(code)
                        if db_t and db_t.get("id"):
                            tid = db_t["id"]
                            teacher_snapshot["id"] = tid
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

        if teacher_snapshot.get("id"):
            self.current_teacher["id"] = teacher_snapshot["id"]

        self.expected_borrow_items = []
        if isinstance(active_tx, dict) and active_tx.get("items"):
            self._offline_mode_uncertain = False
            self.auto_mode = "TRA"
            for it in active_tx["items"]:
                eq = it.get("equipment")
                if eq:
                    self.expected_borrow_items.append(eq)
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

    def _reconcile_buffered_equipments_for_borrow(self):
        """Loc lai cac mon da quet truoc khi mat xong neu che do la MUON."""
        valid = []
        rejected = []
        for eq in self.scanned_equipments:
            st = eq.get("status")
            if st == "available":
                valid.append(eq)
            else:
                rejected.append(eq.get("name") or eq.get("epc"))
        self.scanned_equipments = valid
        if rejected:
            self.status_bar.setText(f"Đã bỏ thiết bị không sẵn sàng: {', '.join(rejected)}.")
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
                self._enter_manager_mode(cached_mgr)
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

            self.scanned_equipments.append(eq)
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
                self.input_eq_name.setFocus()
            except Exception as e:
                self.status_bar.setText(f"Lỗi kiểm tra thẻ: {e}")
            return

        # 3. QUAN LY: TIM NHANH TRONG DANH SACH
        if self.state == KioskState.MANAGER_EQUIPMENT_LIST:
            for row_idx, eq in enumerate(self._equip_list_data):
                if (eq.get("epc") or "").strip().upper() == epc:
                    self.equip_table.selectRow(row_idx)
                    self.equip_table.scrollToItem(self.equip_table.item(row_idx, 0))
                    self.status_bar.setText(f"Tìm thấy: {eq.get('name')} ({epc}).")
                    return
            self.status_bar.setText(f"Không tìm thấy thẻ {epc} trong tòa nhà này.")

    def _enter_manager_mode(self, mgr: dict):
        hall_info = mgr.get("lectureHall") or {}
        mgr_hall_code = (hall_info.get("code") or "").upper()
        if mgr_hall_code and mgr_hall_code != self.current_hall_code:
            self.status_bar.setText(f"Thẻ quản lý thuộc tòa {mgr_hall_code}, không phải {self.current_hall_code}.")
            return

        self.session_timer.stop()
        self._face_lookup_seq += 1
        self.camera_thread.set_ai_enabled(False)
        self.current_teacher = None
        self.scanned_equipments = []
        self.expected_borrow_items = []
        self.auto_mode = ""
        self.face_failed = False
        self._offline_mode_uncertain = False

        self.current_manager = mgr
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
                self.lbl_mode_badge.setText("Tự động: TRẢ")
                self.lbl_mode_badge.setStyleSheet(
                    "background-color: #dbeafe; color: #1e40af; padding: 3px 10px; border-radius: 4px; border: 1px solid #93c5fd;"
                )
                self.lbl_rfid_title.setText(f"Đối soát trả ({len(self.scanned_equipments)})")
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
        lines: List[str] = []
        if self.auto_mode == "TRA" and self.expected_borrow_items:
            scanned_epcs = {(eq.get("epc") or "").upper() for eq in self.scanned_equipments}
            expected_epcs = {(exp.get("epc") or "").upper() for exp in self.expected_borrow_items}
            lines.append("Danh sách cần trả:")
            for exp in self.expected_borrow_items:
                epc = (exp.get("epc") or "").upper()
                tag = "[ĐÃ QUÉT]" if epc in scanned_epcs else "[CHƯA TRẢ]"
                room = f" - P{exp.get('room')}" if exp.get("room") else ""
                lines.append(f"{tag} {exp.get('name')}{room} ({epc})")

            wrong = [eq for eq in self.scanned_equipments if (eq.get("epc") or "").upper() not in expected_epcs]
            if wrong:
                lines.append("")
                lines.append("Ngoài lượt mượn:")
                for w in wrong:
                    lines.append(f"[NGOÀI DS] {w.get('name')} ({w.get('epc')})")
        else:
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
        has_any = (self.current_teacher is not None) or has_items or self.face_failed
        self.btn_remove_last.setEnabled(has_items and not self._tx_in_flight)
        self.btn_clear_session.setEnabled(has_any and not self._tx_in_flight)

        if self._tx_in_flight:
            self.btn_confirm.setText("Đang xử lý giao dịch...")
            self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(False)
        elif self.current_teacher and self.auto_mode in ("MUON", "TRA") and has_items:
            if self.auto_mode == "MUON":
                self.btn_confirm.setText(f"Xác nhận Mượn ({len(self.scanned_equipments)})")
                self.btn_confirm.setStyleSheet(self._btn_style("success"))
            else:
                self.btn_confirm.setText(f"Xác nhận Trả ({len(self.scanned_equipments)})")
                self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(True)
        elif self.current_teacher and self.auto_mode == "":
            self.btn_confirm.setText("Đang kiểm tra trạng thái...")
            self.btn_confirm.setStyleSheet(self._btn_style("primary"))
            self.btn_confirm.setEnabled(False)
        elif self.current_teacher and not has_items:
            action = "mượn" if self.auto_mode == "MUON" else "trả"
            self.btn_confirm.setText(f"Đưa thiết bị cần {action} vào đầu đọc")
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
        if not self.current_teacher or not self.scanned_equipments:
            return
        if self.auto_mode not in ("MUON", "TRA"):
            return

        tid = str(self.current_teacher.get("id", "")).strip()
        uuid_pattern = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
        if not re.match(uuid_pattern, tid, re.IGNORECASE):
            self.status_bar.setText("Không xác định được mã định danh giáo viên.")
            return

        # Cảnh báo xác nhận nếu trả thiếu thiết bị so với danh sách đang mượn
        if self.auto_mode == "TRA" and self.expected_borrow_items:
            scanned_epcs = {(eq.get("epc") or "").upper() for eq in self.scanned_equipments}
            missing_items = [
                exp for exp in self.expected_borrow_items
                if (exp.get("epc") or "").upper() not in scanned_epcs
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
                    "Xác nhận vẫn hoàn tất trả phần đã quét?"
                )
                btn_yes = msg.addButton("Vẫn trả", QMessageBox.AcceptRole)
                btn_no = msg.addButton("Quét tiếp", QMessageBox.RejectRole)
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
                    res = self.data_manager.return_equipments(
                        teacher=teacher_snap,
                        scanned_epc_list=epcs,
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
            missing_count = 0
            wrong_count = 0
            for it in res_dict.get("items") or []:
                st = (it.get("itemStatus") or "").upper()
                if st == "RETURNED":
                    returned_count += 1
                elif st == "MISSING":
                    missing_count += 1
                elif st == "WRONG":
                    wrong_count += 1

            title = "Trả hoàn tất (Offline)" if is_offline else "Trả thiết bị hoàn tất"
            lines = [
                f"Giáo viên: {teacher_name}",
                f"Đã trả: {returned_count} thiết bị.",
            ]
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
        self.session_timer.start(90 * 1000)

    def load_equipment_list(self):
        hall_id = (self.current_manager or {}).get("lectureHallId") or self.current_hall_id
        try:
            all_equips = self.data_manager.get_all_equipments()
            equips = [e for e in all_equips if e.get("lectureHallId") == hall_id] if hall_id else all_equips
            self._equip_list_data = equips

            STATUS_MAP = {
                "available": "Sẵn sàng",
                "borrowed": "Đang mượn",
                "damaged": "Hỏng",
                "maintenance": "Bảo trì",
                "lost": "Mất",
            }
            STATUS_COLOR = {
                "available": "#15803d",
                "borrowed": "#b45309",
                "damaged": "#b91c1c",
                "maintenance": "#c2410c",
                "lost": "#6d28d9",
            }

            self.equip_table.setRowCount(0)
            for row_idx, eq in enumerate(equips):
                self.equip_table.insertRow(row_idx)
                st_raw = eq.get("status", "")
                st_item = QTableWidgetItem(STATUS_MAP.get(st_raw, st_raw))
                st_item.setForeground(QColor(STATUS_COLOR.get(st_raw, "#374151")))

                cols = [
                    QTableWidgetItem(eq.get("name", "")),
                    QTableWidgetItem(eq.get("type", "")),
                    QTableWidgetItem(eq.get("room") or "-"),
                    st_item,
                    QTableWidgetItem(eq.get("epc", "")),
                ]
                for c, itm in enumerate(cols):
                    self.equip_table.setItem(row_idx, c, itm)

            note = " (Offline)" if self.data_manager.should_use_local_store() else ""
            self.status_bar.setText(f"Đã tải {len(equips)} thiết bị.{note}")
        except Exception as e:
            self.status_bar.setText(f"Lỗi tải danh sách: {e}")

    def _get_selected_equip(self) -> Optional[Dict[str, Any]]:
        row = self.equip_table.currentRow()
        if row < 0 or row >= len(self._equip_list_data):
            return None
        return self._equip_list_data[row]

    def open_manager_add_equipment(self):
        self._came_from_equip_list = True
        self.state = KioskState.MANAGER_ADD_EQUIPMENT
        self.new_eq_epc = None
        self.input_eq_name.clear()
        self.input_eq_room.clear()
        self.lbl_eq_epc.setText("Quẹt thẻ RFID mới qua đầu đọc.")
        self.lbl_eq_epc.setStyleSheet("color: #1d4ed8; border: none;")
        self.right_stack.setCurrentIndex(KioskState.MANAGER_ADD_EQUIPMENT)
        self.session_timer.start(90 * 1000)

    def open_manager_edit_equipment(self):
        eq = self._get_selected_equip()
        if not eq:
            self.status_bar.setText("Chọn một thiết bị trong bảng trước khi sửa.")
            return
        self._came_from_equip_list = True
        self._edit_eq_id = eq.get("id", "")
        self._edit_eq_epc = eq.get("epc", "")
        self.lbl_edit_epc.setText(f"EPC: {self._edit_eq_epc}")
        self.input_edit_name.setText(eq.get("name", ""))
        idx = self.combo_edit_type.findText(eq.get("type", "Microphone"))
        if idx >= 0:
            self.combo_edit_type.setCurrentIndex(idx)
        self.input_edit_room.setText(eq.get("room") or "")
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
        name = self.input_eq_name.text().strip()
        if not name:
            self.status_bar.setText("Vui lòng nhập tên thiết bị.")
            self.input_eq_name.setFocus()
            return
        eq_type = self.combo_eq_type.currentText()
        room = self.input_eq_room.text().strip() or None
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
            self.input_eq_name.clear()
            self.input_eq_room.clear()
            self.combo_eq_type.setCurrentIndex(0)
            self.lbl_eq_epc.setText("Đã lưu. Quẹt thẻ tiếp theo nếu cần.")
            self.session_timer.start(90 * 1000)
        except Exception as e:
            self.status_bar.setText(f"Lỗi lưu thiết bị: {e}")

    def save_edit_equipment(self):
        name = self.input_edit_name.text().strip()
        if not name:
            self.status_bar.setText("Vui lòng nhập tên thiết bị.")
            self.input_edit_name.setFocus()
            return
        data = {
            "name": name,
            "type": self.combo_edit_type.currentText(),
        }
        room = self.input_edit_room.text().strip() or None
        if room is not None:
            data["room"] = room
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
        self.session_timer.start(60 * 1000)

    def load_manager_history(self):
        try:
            tx_list = self.data_manager.get_transactions()
            if not tx_list:
                self.history_text.setPlainText("Chưa có giao dịch.")
                return
            hall_id = (self.current_manager or {}).get("lectureHallId") or self.current_hall_id
            filtered = [tx for tx in tx_list if tx.get("lectureHallId") == hall_id] if hall_id else tx_list
            if not filtered:
                filtered = tx_list

            lines = []
            for tx in filtered[:20]:
                st = (tx.get("status") or "").upper()
                if tx.get("offline"):
                    st = f"{st} (OFFLINE)"
                t_info = tx.get("teacher") or {}
                t_name = t_info.get("name", "N/A")
                t_code = t_info.get("employeeCode", "")
                created = (tx.get("createdAt") or "")[:16].replace("T", " ")
                items_desc = ", ".join(
                    [it.get("equipment", {}).get("name", "TB") for it in (tx.get("items") or [])]
                )
                lines.append(f"[{created}] [{st}] {t_name} ({t_code}) - {items_desc}")
            self.history_text.setPlainText("\n".join(lines))
        except Exception as e:
            self.history_text.setPlainText(f"Lỗi tải lịch sử: {e}")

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
        self.auto_mode = ""
        self.scanned_equipments = []
        self.expected_borrow_items = []
        self.new_eq_epc = None
        self._came_from_equip_list = False
        self._equip_list_data = []
        self._edit_eq_id = ""
        self._edit_eq_epc = ""

        self.lbl_face_hint.setText("Nhìn vào camera để định danh.")
        self.lbl_face_hint.setStyleSheet("color: #374151; border: none; padding: 2px 0;")
        self.status_bar.setText("Sẵn sàng.")
        self.refresh_unified_view()
        self.camera_thread.resume_face_scan()

    def keyPressEvent(self, event):
        key = event.key()
        focused = QApplication.focusWidget()
        if focused in (
            self.input_eq_name,
            self.input_eq_room,
            self.input_edit_name,
            self.input_edit_room,
        ):
            if key == Qt.Key_Escape:
                self.cancel_add_or_edit()
                return
            if key in (Qt.Key_Return, Qt.Key_Enter):
                if self.state == KioskState.MANAGER_ADD_EQUIPMENT:
                    self.save_new_equipment()
                elif self.state == KioskState.MANAGER_EDIT_EQUIPMENT:
                    self.save_edit_equipment()
                return
            super().keyPressEvent(event)
            return

        if key == Qt.Key_Escape:
            if self.state != KioskState.UNIFIED_READY:
                self.reset_to_ready()
            else:
                self.close()
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self.state == KioskState.UNIFIED_READY:
            if self.btn_confirm.isEnabled():
                self.submit_transaction()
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


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Arial", 11))
    window = KioskUI()
    window.show()
    sys.exit(app.exec_())
