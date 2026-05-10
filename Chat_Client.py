import sys
import socket
import threading
import json
import base64
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
import cv2
import pyaudio
from PIL import Image
import io
import queue
import time
import wave
import pygame
import tempfile
import numpy as np  # <-- Thêm thư viện numpy để vẽ khung hình dự phòng

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTextEdit, QListWidget, QListWidgetItem,
    QFrame, QScrollArea, QFileDialog, QMessageBox, QCheckBox,
    QInputDialog, QDialog, QGridLayout, QAbstractItemView, QStackedWidget,
    QComboBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QObject, QSize
from PyQt6.QtGui import QFont, QPixmap, QImage, QKeyEvent, QColor
from chat_widgets import CreateRoomDialog, ChatArea, EnterTextEdit
from chat_bubbles import MessageBubble, FileBubble, BlockedNoticeBubble
from chat_settings_panel import ChatSettingsPanel
from firebase_service import (
    load_room_history, load_private_history,
    delete_room_history, delete_private_history,
    load_conversation_settings, save_conversation_settings,
    load_unread_state, save_unread_state,
    get_personal_nickname, save_personal_nickname,
    get_user_profile, save_user_profile,
)
from firebase_client import firebase_change_password
from user_profile import UserProfilePanel, _write_settings, pixmap_from_avatar_b64, make_circle_pixmap
from custom_dialogs import (
    show_info, show_warning, show_critical, show_question,
    show_incoming_call, show_exit_confirm
)

if len(sys.argv) < 3:
    _app = QApplication(sys.argv)
    QMessageBox.critical(None, "Error", "Missing login info. Please login first.")
    sys.exit(1)

USER_EMAIL = sys.argv[1]
ID_TOKEN   = sys.argv[2]

# ── Media settings ──
VIDEO_WIDTH    = 640
VIDEO_HEIGHT   = 360
VIDEO_QUALITY  = 75
VIDEO_FPS_DELAY= 0.05
AUDIO_RATE     = 44100
AUDIO_CHANNELS = 1
AUDIO_FORMAT   = pyaudio.paInt16
AUDIO_CHUNK    = 1024

# ── Theme (Dark Mode) ──
BG_MAIN    = "#1c1c1c"
BG_CHAT    = "#252526"
BG_SIDE    = "#1e1e1e"
BG_MSG     = "#2d2d2d"
BG_MSG_ME  = "#A200FF"
FG_TEXT    = "#e0e0e0"
FG_DIM     = "#888888"
ACCENT_BLUE   = "#007ACC"
ACCENT_GREEN  = "#25D366"
ACCENT_RED    = "#E74856"
ACCENT_PURPLE = "#A200FF"
ACCENT_ORANGE = "#f39c12"

APP_DATA_DIR = Path.home() / ".chat_app"
APP_DATA_DIR.mkdir(exist_ok=True)

CHAT_THEME_PRESETS = {
    "Midnight": {
        "panel": "#252526",
        "surface": "#1f1f1f",
        "input": "#2a2a2a",
        "bubble": "#2d2d2d",
    },
    "Ocean": {
        "panel": "#102033",
        "surface": "#0f1a29",
        "input": "#17283d",
        "bubble": "#1a3552",
    },
    "Forest": {
        "panel": "#16261c",
        "surface": "#111b14",
        "input": "#1d2f23",
        "bubble": "#203826",
    },
    "Sand": {
        "panel": "#2b241b",
        "surface": "#201b14",
        "input": "#32291f",
        "bubble": "#3c3124",
    },
    "Ruby": {
        "panel": "#33171e",
        "surface": "#241117",
        "input": "#3c1b24",
        "bubble": "#4a202c",
    },
}

STYLE_MAIN = f"""
    QMainWindow, QWidget {{ background-color: {BG_MAIN}; color: {FG_TEXT}; font-family: 'Segoe UI', Arial; font-size: 10pt; }}
    QScrollBar:vertical {{ background: {BG_SIDE}; width: 6px; border-radius: 3px; }}
    QScrollBar::handle:vertical {{ background: #444; border-radius: 3px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
    QListWidget {{ background: {BG_SIDE}; border: none; outline: none; color: {FG_TEXT}; }}
    QListWidget::item {{ padding: 2px; border-radius: 8px; margin: 2px 4px; border-bottom: 1px solid #2a2a2a; }}
    QListWidget::item:selected {{ background: #2a2a2a; }}
    QListWidget::item:hover {{ background: #333333; }}
    QSplitter::handle {{ background: #333; width: 1px; }}
    QLineEdit {{
        background: {BG_MSG}; color: {FG_TEXT};
        border: none; border-radius: 18px; padding: 8px 16px;
    }}
    QTextEdit {{
        background: {BG_MSG}; color: {FG_TEXT};
        border: none; border-radius: 18px; padding: 10px 15px;
    }}
    QPushButton {{
        background: transparent; color: {FG_TEXT};
        border: none; border-radius: 6px; padding: 6px;
    }}
    QPushButton:hover {{ background: #333333; }}
"""

# ─────────────────────────────────────────────────────────────
#  Network Worker Thread
# ─────────────────────────────────────────────────────────────
class NetworkWorker(QThread):
    message_received = pyqtSignal(dict)
    disconnected     = pyqtSignal()

    def __init__(self, sock):
        super().__init__()
        self.sock = sock
        self._running = True

    def run(self):
        buffer  = ""
        decoder = json.JSONDecoder()
        try:
            while self._running:
                try:
                    data = self.sock.recv(1024 * 1024 * 4)
                    if not data:
                        break
                    buffer += data.decode('utf-8', errors='ignore')
                    while buffer:
                        buffer = buffer.lstrip()
                        try:
                            obj, idx = decoder.raw_decode(buffer)
                            buffer   = buffer[idx:]
                            self.message_received.emit(obj)
                        except ValueError:
                            break
                except Exception as e:
                    print("Receiver error:", e)
                    break
        finally:
            self.disconnected.emit()

    def stop(self):
        self._running = False


# ─────────────────────────────────────────────────────────────
#  TẠO MỚI 100%: QUẢN LÝ VIDEO BẰNG QTHREAD (CHỐNG LỖI)
# ─────────────────────────────────────────────────────────────
class CameraCaptureThread(QThread):
    """Tiến trình Đọc Camera - Tối ưu hóa chống tràn bộ đệm và chống lag mạng"""
    local_frame_signal = pyqtSignal(QPixmap)
    encoded_frame_signal = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._running = True

    def run(self):
        cap = cv2.VideoCapture(0)
        # Nếu cam 0 lỗi, thử cam 1
        if not cap.isOpened():
            cap = cv2.VideoCapture(1)

        # Cố gắng xin camera độ phân giải cao hơn để khung hình sắc nét hơn khi truyền
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, VIDEO_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, VIDEO_HEIGHT)
            cap.set(cv2.CAP_PROP_FPS, 24)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        frame_count = 0
        while self._running:
            ret = False
            frame = None
            
            if cap and cap.isOpened():
                # cap.read() tự động block và chờ lấy frame (không cần time.sleep)
                ret, frame = cap.read()

            # NẾU CAMERA LỖI / BỊ ACC KHÁC CHIẾM -> TẠO KHUNG HÌNH GIẢ
            if not ret or frame is None:
                frame = np.zeros((VIDEO_HEIGHT, VIDEO_WIDTH, 3), dtype=np.uint8)
                frame[:] = (50, 50, 50) # Màu xám đậm
                cv2.putText(frame, "NO CAM", (70, VIDEO_HEIGHT//2), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255,255,255), 2)
                time.sleep(0.05) # Rỗng thì mới sleep một chút để tránh CPU chạy 100%
            else:
                frame = cv2.resize(frame, (VIDEO_WIDTH, VIDEO_HEIGHT))

            # 1. Tạo ảnh hiển thị cho màn hình Local của bạn (Góc nhỏ)
            local_frame = cv2.flip(frame, 1) # Lật ngang như soi gương
            rgb = cv2.cvtColor(local_frame, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            qimg = QImage(rgb.tobytes(), w, h, ch * w, QImage.Format.Format_RGB888).copy()
            self.local_frame_signal.emit(QPixmap.fromImage(qimg))

            # 2. Encode và gửi ảnh đi cho người kia
            # Gửi mỗi 2 frame để giữ hình mượt nhưng vẫn ưu tiên chất lượng ảnh
            frame_count += 1
            if frame_count % 2 == 0:
                ok, enc = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), VIDEO_QUALITY])
                if ok:
                    b64 = base64.b64encode(enc.tobytes()).decode('utf-8')
                    self.encoded_frame_signal.emit(b64)
            
            # ĐÃ XÓA time.sleep() Ở ĐÂY ĐỂ TRÁNH LỖI MSMF
            
        if cap:
            cap.release()

    def stop(self):
        self._running = False
        self.wait()

class VideoDecodeThread(QThread):
    """Tiến trình Giải mã Video - Chống kẹt khung hình khi mạng lag"""
    remote_frame_signal = pyqtSignal(QPixmap)

    def __init__(self, video_queue):
        super().__init__()
        self.queue = video_queue
        self._running = True

    def run(self):
        while self._running:
            try:
                # CHIẾN THUẬT: XÓA CÁC FRAME CŨ BỊ KẸT (Chống đứng hình 10s)
                # Nếu queue đang tồn đọng quá nhiều ảnh do mạng chậm, vứt bớt đi
                if self.queue.qsize() > 2:
                    while self.queue.qsize() > 1:
                        try:
                            self.queue.get_nowait() # Vứt bỏ frame cũ
                        except queue.Empty:
                            break

                # Lấy frame mới nhất
                raw_data = self.queue.get(timeout=0.2)
                
                # Giải mã
                np_data = np.frombuffer(raw_data, np.uint8)
                frame = cv2.imdecode(np_data, cv2.IMREAD_COLOR)
                
                if frame is not None:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    h, w, ch = rgb.shape
                    qimg = QImage(rgb.tobytes(), w, h, ch * w, QImage.Format.Format_RGB888).copy()
                    self.remote_frame_signal.emit(QPixmap.fromImage(qimg))
            except queue.Empty:
                pass
            except Exception as e:
                print("Lỗi giải mã Video Remote:", e)

    def stop(self):
        self._running = False
        self.wait()

# ─────────────────────────────────────────────────────────────
#  Main Client Window
# ─────────────────────────────────────────────────────────────
class SimplifiedClient(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Chat App - Dark")
        self.resize(1200, 750)
        self.setStyleSheet(STYLE_MAIN)
        self.setMinimumSize(900, 500)

        pygame.mixer.init()

        self.sock        = None
        self.username    = USER_EMAIL
        self.connected   = False
        self.net_worker  = None

        self.current_room      = 'General'
        self.private_chat_user = None
        self.current_chat_rendered = []
        self._online_clients = []
        self._unread_private_counts = {}
        self._unread_room_counts = {}
        self._known_private_contacts = set()
        self._known_rooms = {'General'}
        self._shared_chat_state_cache = {}
        self._shared_chat_state_poll = QTimer(self)
        self._shared_chat_state_poll.setInterval(2500)
        self._shared_chat_state_poll.timeout.connect(self._sync_shared_chat_state)

        unread_state = load_unread_state(self.username)
        self._unread_private_counts = {
            key: int(value)
            for key, value in unread_state.get('private', {}).items()
            if int(value) > 0
        }
        self._unread_room_counts = {
            key: int(value)
            for key, value in unread_state.get('rooms', {}).items()
            if int(value) > 0
        }

        self.in_call        = False
        self.call_peer      = None
        self.call_type      = None
        self.is_group_call  = False
        self.call_window    = None
        
        self.call_video_label_remote = None 
        self.call_video_label_local  = None

        # Luồng Video mới (QThread)
        self.cam_thread      = None
        self.vid_dec_thread  = None
        self.video_display_queue = queue.Queue(maxsize=10)

        self.audio_interface     = None
        self.audio_stream_in     = None
        self.audio_stream_out    = None
        self.audio_send_thread   = None
        self.audio_play_thread   = None
        self.audio_play_queue    = queue.Queue(maxsize=50)
        self.call_stop_event     = threading.Event()

        self.is_recording    = False
        self.audio_frames    = []
        self.temp_audio_file = os.path.join(os.path.expanduser('~'), 'temp_voice_msg.wav')
        self.rec_interface   = None
        self.rec_stream      = None
        self.rec_thread      = None

        self.download_folder = os.path.join(os.path.expanduser('~'), 'ChatDownloads')
        os.makedirs(self.download_folder, exist_ok=True)

        self._setup_login_screen()
        self._center_window()

    def _center_window(self):
        screen = QApplication.primaryScreen().geometry()
        self.move((screen.width() - self.width()) // 2,
                  (screen.height() - self.height()) // 2)

    # ── Login Screen ────────────────────────────────────────

    def _setup_login_screen(self):
        self.stacked = QStackedWidget()
        self.setCentralWidget(self.stacked)

        page = QWidget()
        page.setStyleSheet(f"background: {BG_MAIN};")
        outer = QVBoxLayout(page)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setFixedWidth(380)
        card.setStyleSheet(f"QFrame {{ background: #252526; border: 1px solid #333; border-radius: 12px; }}")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(36, 32, 36, 32)
        cl.setSpacing(0)

        title = QLabel("💬  Đăng Nhập")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {ACCENT_PURPLE}; border: none; background: transparent;")
        cl.addWidget(title)

        sub = QLabel("Kết nối tới máy chủ")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; border: none; background: transparent;")
        cl.addWidget(sub)
        cl.addSpacing(24)

        def _field(label_text, default=""):
            lbl = QLabel(label_text)
            lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; border: none; background: transparent; font-weight: bold;")
            cl.addWidget(lbl)
            cl.addSpacing(4)
            entry = QLineEdit(default)
            entry.setFixedHeight(40)
            entry.setStyleSheet("background: #1e1e1e; border: 1px solid #333; border-radius: 8px; padding: 0 12px;")
            cl.addWidget(entry)
            cl.addSpacing(14)
            return entry

        self.host_entry = _field("SERVER HOST", "127.0.0.1")
        self.port_entry = _field("SERVER PORT", "8000")

        self.status_label = QLabel("")
        self.status_label.setStyleSheet(f"color: {ACCENT_RED}; font-size: 9pt; border: none; background: transparent;")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(self.status_label)
        cl.addSpacing(6)

        btn = QPushButton("Tiếp tục")
        btn.setFixedHeight(42)
        btn.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        btn.setStyleSheet(f"QPushButton {{ background: {ACCENT_PURPLE}; color: white; border-radius: 8px; border: none; }} QPushButton:hover {{ background: #8e00e6; }}")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.connect_to_server)
        self.port_entry.returnPressed.connect(self.connect_to_server)
        cl.addWidget(btn)

        user_lbl = QLabel(f"Tài khoản: {self.username}")
        user_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        user_lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; border: none; background: transparent; margin-top: 12px;")
        cl.addWidget(user_lbl)

        outer.addWidget(card)
        self.stacked.addWidget(page)

    def _add_sidebar_item(self, list_widget, name, is_user=True, is_online=False):
        item = QListWidgetItem(list_widget)
        item.setData(Qt.ItemDataRole.UserRole, name)

        widget = QWidget()
        lay = QHBoxLayout(widget)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(12)

        av = QLabel()
        av.setFixedSize(44, 44)
        av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if is_user:
            self._set_avatar_label(av, self._avatar_b64_for_user(name), 44, "🐱")
        else:
            self._set_avatar_label(av, None, 44, "🌐")
        lay.addWidget(av)

        vbox = QVBoxLayout()
        vbox.setContentsMargins(0, 2, 0, 2)
        vbox.setSpacing(0)

        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(6)

        # Get display name (includes personal nickname for users, custom name for rooms)
        display_name = self._get_chat_display_name(name) if is_user else self._get_chat_display_name(name)
        
        name_lbl = QLabel(display_name)
        name_lbl.setStyleSheet(f"color: {FG_TEXT}; font-weight: bold; font-size: 11pt; background: transparent;")
        name_row.addWidget(name_lbl)
        name_row.addStretch(1)

        unread_count = int(self._unread_private_counts.get(name, 0)) if is_user else int(self._unread_room_counts.get(name, 0))
        if unread_count > 0:
            badge = QLabel("99+" if unread_count > 99 else str(unread_count))
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge_width = 18 if unread_count < 10 else 24
            badge.setFixedSize(badge_width, 18)
            badge.setStyleSheet(
                "background: #ff3b30; color: white; border-radius: 9px; "
                "font-size: 7.5pt; font-weight: bold; padding: 0 4px;"
            )
            name_row.addWidget(badge)

        vbox.addLayout(name_row)

        status_lbl = QLabel()
        show_online = self._settings_value("show_online_status", True)
        if is_user:
            if not show_online:
                status_lbl.setText("")
                status_lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent;")
            elif is_online:
                status_lbl.setText("Đang hoạt động  🟢")
                status_lbl.setStyleSheet("color: #25D366; font-size: 8pt; background: transparent;")
            else:
                status_lbl.setText("Đang Offline")
                status_lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent;")
        else:
            status_lbl.setText("Phòng chat nhóm")
            status_lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent;")
        
        vbox.addWidget(status_lbl)
        lay.addLayout(vbox)
        lay.addStretch()

        widget.setStyleSheet("background: transparent;")
        item.setSizeHint(QSize(200, 60))
        list_widget.setItemWidget(item, widget)

    def _rebuild_users_list(self):
        if not hasattr(self, "users_list"):
            return
        self.users_list.clear()
        online_set = {user for user in self._online_clients if user != self.username}
        unread_set = {user for user, count in self._unread_private_counts.items() if int(count) > 0 and user != self.username}
        active_set = {self.private_chat_user} if self.private_chat_user else set()
        all_users = sorted((online_set | unread_set | active_set | self._known_private_contacts), key=lambda u: (-int(self._unread_private_counts.get(u, 0)), u.lower()))
        for user in all_users:
            self._add_sidebar_item(self.users_list, user, is_user=True, is_online=(user in online_set))

    def _rebuild_rooms_list(self):
        if not hasattr(self, "rooms_list"):
            return
        self.rooms_list.clear()
        all_rooms = sorted(self._known_rooms, key=lambda room: (0 if room == 'General' else 1, room.lower()))
        for room in all_rooms:
            self._add_sidebar_item(self.rooms_list, room, is_user=False, is_online=False)

    def _increase_private_unread(self, sender):
        self._known_private_contacts.add(sender)
        if sender == self.private_chat_user:
            return
        self._unread_private_counts[sender] = int(self._unread_private_counts.get(sender, 0)) + 1
        self._persist_unread_state()
        self._rebuild_users_list()

    def _clear_private_unread(self, sender):
        self._known_private_contacts.add(sender)
        if sender in self._unread_private_counts:
            self._unread_private_counts.pop(sender, None)
            self._persist_unread_state()
        self._rebuild_users_list()

    def _increase_room_unread(self, room):
        if not room:
            return
        if room == self.current_room and not self.private_chat_user:
            return
        self._known_rooms.add(room)
        self._unread_room_counts[room] = int(self._unread_room_counts.get(room, 0)) + 1
        self._persist_unread_state()
        self._rebuild_rooms_list()

    def _clear_room_unread(self, room):
        if not room:
            return
        self._known_rooms.add(room)
        if room in self._unread_room_counts:
            self._unread_room_counts.pop(room, None)
            self._persist_unread_state()
        self._rebuild_rooms_list()

    def _persist_unread_state(self):
        save_unread_state(self.username, {
            'private': dict(self._unread_private_counts),
            'rooms': dict(self._unread_room_counts),
        })

    def _play_notification_sound(self):
        if self._settings_value("sound_notification", True):
            QApplication.beep()

    # ── Chat UI Setup ────────────────────

    def _setup_chat_ui(self):
        page = QWidget()
        main = QHBoxLayout(page)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        # ── LEFT: Profile panel + chat list ──────────────────────────────
        left_wrapper = QFrame()
        left_wrapper.setFixedWidth(260)
        left_wrapper.setStyleSheet(f"QFrame {{ background: {BG_SIDE}; border-right: 1px solid #2a2a2a; }}")
        lw_lay = QVBoxLayout(left_wrapper)
        lw_lay.setContentsMargins(0, 0, 0, 0)
        lw_lay.setSpacing(0)

        # User profile panel (avatar + tên + action buttons)
        self.profile_panel = UserProfilePanel(self.username)
        self.profile_panel.profile_changed.connect(self._on_profile_panel_changed)
        lw_lay.addWidget(self.profile_panel)

        # Tabs: Users / Rooms
        tabs_container = QFrame()
        tabs_container.setFixedHeight(44)
        tabs_container.setStyleSheet("background: #1e1e1e; border-bottom: 1px solid #2a2a2a;")
        tab_lay = QHBoxLayout(tabs_container)
        tab_lay.setContentsMargins(0, 0, 0, 0)
        tab_lay.setSpacing(0)

        def create_tab_btn(icon):
            btn = QPushButton(icon)
            btn.setFont(QFont("Segoe UI Emoji", 15))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            return btn

        self.btn_tab_users = create_tab_btn("💬")
        self.btn_tab_rooms = create_tab_btn("👥")

        tab_lay.addWidget(self.btn_tab_users)
        tab_lay.addWidget(self.btn_tab_rooms)
        lw_lay.addWidget(tabs_container)

        self.sidebar_stack = QStackedWidget()
        lw_lay.addWidget(self.sidebar_stack, 1)

        self.users_list = QListWidget()
        self.users_list.itemClicked.connect(self._on_user_double_click)
        self.sidebar_stack.addWidget(self.users_list)

        page_rooms = QWidget()
        pr_lay = QVBoxLayout(page_rooms)
        pr_lay.setContentsMargins(0,0,0,0)
        pr_lay.setSpacing(0)
        self.rooms_list = QListWidget()
        self.rooms_list.itemClicked.connect(self._on_room_clicked)
        pr_lay.addWidget(self.rooms_list, 1)
        
        cr_btn = QPushButton("➕ Tạo phòng mới")
        cr_btn.setFixedHeight(40)
        cr_btn.setStyleSheet(f"QPushButton {{ background: #2a2a2a; color: {ACCENT_PURPLE}; font-weight: bold; border-radius: 8px; margin: 10px; }} QPushButton:hover {{ background: #333; }}")
        cr_btn.clicked.connect(self.create_room)
        pr_lay.addWidget(cr_btn)
        
        self.sidebar_stack.addWidget(page_rooms)

        def set_tab_active(index):
            self.sidebar_stack.setCurrentIndex(index)
            base_style = "QPushButton { background: transparent; border: none; border-bottom: 3px solid transparent; } QPushButton:hover { background: #2a2a2a; }"
            active_style = f"QPushButton {{ background: transparent; border: none; border-bottom: 3px solid {ACCENT_PURPLE}; }} QPushButton:hover {{ background: #2a2a2a; }}"
            self.btn_tab_users.setStyleSheet(active_style if index == 0 else base_style)
            self.btn_tab_rooms.setStyleSheet(active_style if index == 1 else base_style)

        self.btn_tab_users.clicked.connect(lambda: set_tab_active(0))
        self.btn_tab_rooms.clicked.connect(lambda: set_tab_active(1))
        set_tab_active(0)
        main.addWidget(left_wrapper)

        # ── Chat Panel (Center) ──
        chat_panel = QWidget()
        self.chat_panel = chat_panel
        chat_panel.setStyleSheet(f"background: {BG_CHAT};")
        cp = QVBoxLayout(chat_panel)
        cp.setContentsMargins(0, 0, 0, 0)
        cp.setSpacing(0)

        self.header_bar = QFrame()
        self.header_bar.setFixedHeight(64)
        self.header_bar.setStyleSheet("background: #252526; border-bottom: 1px solid #2a2a2a;")
        hb = QHBoxLayout(self.header_bar)
        hb.setContentsMargins(16, 0, 16, 0)

        self.chat_header_avatar = QLabel("🌐")
        self.chat_header_avatar.setFixedSize(40, 40)
        self.chat_header_avatar.setStyleSheet("background: #333; border-radius: 20px; font-size: 20pt;")
        self.chat_header_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hb.addWidget(self.chat_header_avatar)

        header_text_layout = QVBoxLayout()
        header_text_layout.setSpacing(0)
        header_text_layout.setContentsMargins(8, 12, 0, 12)

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        
        self.chat_title = QLabel("General")
        self.chat_title.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.chat_title.setStyleSheet(f"color: {FG_TEXT}; background: transparent;")
        title_row.addWidget(self.chat_title)

        self.btn_edit_chat_name = QPushButton("✎")
        self.btn_edit_chat_name.setFixedSize(26, 26)
        self.btn_edit_chat_name.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_edit_chat_name.setStyleSheet(f"QPushButton {{ background: transparent; color: {FG_DIM}; border: 1px solid #444; border-radius: 13px; }} QPushButton:hover {{ background: #333; color: {FG_TEXT}; }}")
        self.btn_edit_chat_name.clicked.connect(self._rename_current_chat)
        title_row.addWidget(self.btn_edit_chat_name)
        title_row.addStretch(1)

        header_text_layout.addLayout(title_row)
        
        self.chat_status = QLabel("Phòng chat nhóm")
        self.chat_status.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent;")
        header_text_layout.addWidget(self.chat_status)
        
        hb.addLayout(header_text_layout)
        hb.addStretch(1)

        self.btn_priv_voice = self._call_btn("📞", "#333", "#A200FF", lambda: self.initiate_call('private', 'voice'))
        self.btn_priv_video = self._call_btn("📹", "#333", "#A200FF", lambda: self.initiate_call('private', 'video'))
        self.btn_grp_voice  = self._call_btn("📞", "#333", "#A200FF", lambda: self.initiate_call('group', 'voice'))
        self.btn_grp_video  = self._call_btn("📹", "#333", "#A200FF", lambda: self.initiate_call('group', 'video'))
        self.btn_end_call   = self._call_btn("🛑 Kết thúc", "#E74856", "white", self.end_call)

        for b in [self.btn_priv_voice, self.btn_priv_video,
                  self.btn_grp_voice,  self.btn_grp_video, self.btn_end_call]:
            hb.addWidget(b)
            b.hide()

        cp.addWidget(self.header_bar)

        self.chat_area = ChatArea()
        cp.addWidget(self.chat_area, 1)

        input_wrapper = QFrame()
        self.input_wrapper = input_wrapper
        input_wrapper.setStyleSheet("background: #252526;")
        input_wrapper_layout = QHBoxLayout(input_wrapper)
        input_wrapper_layout.setContentsMargins(12, 12, 12, 12)
        input_wrapper_layout.setSpacing(8)

        def _icon_btn(icon, slot, color="#A200FF"):
            b = QPushButton(icon)
            b.setFixedSize(36, 36)
            b.setFont(QFont("Segoe UI Emoji", 14))
            b.setStyleSheet(f"QPushButton {{ background: transparent; color: {color}; border-radius: 18px; }} QPushButton:hover {{ background: #333; }}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            return b

        input_wrapper_layout.addWidget(_icon_btn("📎", self.send_file))
        
        self.voice_btn = _icon_btn("🎤", self.toggle_recording)
        input_wrapper_layout.addWidget(self.voice_btn)
        
        self.message_entry = EnterTextEdit()
        self.message_entry.setPlaceholderText("Nhập tin nhắn...")
        self.message_entry.setFixedHeight(40)
        self.message_entry.enter_pressed.connect(self.send_message)
        input_wrapper_layout.addWidget(self.message_entry, 1)

        input_wrapper_layout.addWidget(_icon_btn("😊", self.open_emoji_picker))

        send_btn = _icon_btn("➤", self.send_message, color=ACCENT_PURPLE)
        input_wrapper_layout.addWidget(send_btn)

        cp.addWidget(input_wrapper)
        main.addWidget(chat_panel, 1)

        # ── Right panel (thu gọn, chỉ hiển thị info người đang chat) ──
        right_panel = QFrame()
        self.right_panel = right_panel
        right_panel.setFixedWidth(300)
        right_panel.setStyleSheet(f"QFrame {{ background: {BG_SIDE}; border-left: 1px solid #2a2a2a; }}")
        rp = QVBoxLayout(right_panel)
        rp.setContentsMargins(0, 0, 0, 0)
        rp.setSpacing(0)

        right_tabs = QFrame()
        right_tabs.setFixedHeight(42)
        right_tabs.setStyleSheet("background: #1e1e1e; border-bottom: 1px solid #2a2a2a;")
        rt_lay = QHBoxLayout(right_tabs)
        rt_lay.setContentsMargins(0, 0, 0, 0)
        rt_lay.setSpacing(0)

        self.btn_rtab_info = QPushButton("Thông tin")
        self.btn_rtab_settings = QPushButton("Cài đặt")
        for b in (self.btn_rtab_info, self.btn_rtab_settings):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("QPushButton { background: transparent; border: none; border-bottom: 3px solid transparent; } QPushButton:hover { background: #2a2a2a; }")
            rt_lay.addWidget(b)

        rp.addWidget(right_tabs)

        self.right_stack = QStackedWidget()
        rp.addWidget(self.right_stack, 1)

        info_page = QWidget()
        info_lay = QVBoxLayout(info_page)
        info_lay.setContentsMargins(16, 30, 16, 16)
        info_lay.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.rp_avatar = QLabel("🌐")
        self.rp_avatar.setFixedSize(70, 70)
        self.rp_avatar.setStyleSheet("background: #333; border-radius: 35px; font-size: 34pt;")
        self.rp_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_lay.addWidget(self.rp_avatar, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.rp_name = QLabel("Welcome!")
        self.rp_name.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.rp_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rp_name.setWordWrap(True)
        self.rp_name.setStyleSheet(f"color: {FG_TEXT}; margin-top: 8px; background: transparent;")
        info_lay.addWidget(self.rp_name)

        self.rp_status = QLabel("")
        self.rp_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rp_status.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent;")
        info_lay.addWidget(self.rp_status)

        self.rp_info_container = QWidget()
        info_container_lay = QVBoxLayout(self.rp_info_container)
        info_container_lay.setContentsMargins(0, 12, 0, 12)
        info_container_lay.setSpacing(12)

        # Profile fields in improved card layout
        self.rp_fields = {}

        def _add_profile_field(label_text, icon=""):
            frame = QFrame()
            frame.setStyleSheet(f"background: #2a2a2a; border-radius: 8px; border: 1px solid #333;")
            frame_lay = QHBoxLayout(frame)
            frame_lay.setContentsMargins(12, 10, 12, 10)
            frame_lay.setSpacing(8)

            icon_label = QLabel(icon)
            icon_label.setFont(QFont("Segoe UI Emoji", 12))
            icon_label.setFixedSize(20, 20)
            icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            frame_lay.addWidget(icon_label)

            col = QVBoxLayout()
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(2)

            title = QLabel(label_text)
            title.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent; font-weight: bold;")
            value = QLabel("—")
            value.setWordWrap(True)
            value.setStyleSheet(f"color: {FG_TEXT}; font-size: 9pt; background: transparent;")
            col.addWidget(title)
            col.addWidget(value)
            frame_lay.addLayout(col)
            
            return value, frame

        self.rp_fields["title"], title_frame = _add_profile_field("Chức danh", "💼")
        self.rp_fields["email"], email_frame = _add_profile_field("Email", "📧")
        self.rp_fields["phone"], phone_frame = _add_profile_field("Điện thoại", "📱")
        self.rp_fields["location"], loc_frame = _add_profile_field("Địa chỉ", "📍")
        self.rp_fields["birthday"], birthday_frame = _add_profile_field("Ngày sinh", "🎂")

        info_container_lay.addWidget(title_frame)
        info_container_lay.addWidget(email_frame)
        info_container_lay.addWidget(phone_frame)
        info_container_lay.addWidget(loc_frame)
        info_container_lay.addWidget(birthday_frame)
        
        info_lay.addWidget(self.rp_info_container)

        # Group members list (replaces hint label)
        self.rp_group_members_container = QWidget()
        group_members_lay = QVBoxLayout(self.rp_group_members_container)
        group_members_lay.setContentsMargins(0, 0, 0, 0)
        group_members_lay.setSpacing(8)

        members_title = QLabel("👥 Thành viên phòng chat")
        members_title.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        members_title.setStyleSheet(f"color: {ACCENT_PURPLE}; background: transparent;")
        group_members_lay.addWidget(members_title)

        self.rp_members_list = QListWidget()
        self.rp_members_list.setMaximumHeight(150)
        self.rp_members_list.setStyleSheet(f"""
            QListWidget {{ background: #2a2a2a; border: 1px solid #333; border-radius: 8px; }}
            QListWidget::item {{ padding: 6px; border-bottom: 1px solid #1a1a1a; }}
            QListWidget::item:last {{ border-bottom: none; }}
            QListWidget::item:hover {{ background: #333; }}
        """)
        group_members_lay.addWidget(self.rp_members_list)
        group_members_lay.addStretch()
        info_lay.addWidget(self.rp_group_members_container)

        info_lay.addStretch()

        settings_page = self._build_right_settings_page()
        self.right_settings_panel = settings_page
        self.right_stack.addWidget(info_page)
        self.right_stack.addWidget(settings_page)

        def set_right_tab(index):
            self.right_stack.setCurrentIndex(index)
            active = f"QPushButton {{ background: transparent; border: none; border-bottom: 3px solid {ACCENT_PURPLE}; font-weight: bold; }} QPushButton:hover {{ background: #2a2a2a; }}"
            base = "QPushButton { background: transparent; border: none; border-bottom: 3px solid transparent; } QPushButton:hover { background: #2a2a2a; }"
            self.btn_rtab_info.setStyleSheet(active if index == 0 else base)
            self.btn_rtab_settings.setStyleSheet(active if index == 1 else base)

        self.btn_rtab_info.clicked.connect(lambda: set_right_tab(0))
        self.btn_rtab_settings.clicked.connect(lambda: set_right_tab(1))
        set_right_tab(0)

        main.addWidget(right_panel)

        self.stacked.addWidget(page)
        self.stacked.setCurrentIndex(1)
        
        self._add_sidebar_item(self.rooms_list, "General", is_user=False)
        self.rooms_list.setCurrentRow(0)
        self._on_room_clicked(self.rooms_list.item(0))
        self._shared_chat_state_poll.start()


    def _call_btn(self, text, bg_color, fg_color, slot):
        b = QPushButton(text)
        b.setFixedHeight(36)
        if text == "🛑 Kết thúc":
             b.setFixedWidth(100)
             b.setStyleSheet(f"QPushButton {{ background: {bg_color}; color: {fg_color}; border-radius: 18px; font-weight: bold; font-size: 10pt; }} QPushButton:hover {{ background: #c0392b; }}")
        else:
             b.setFixedWidth(36)
             b.setFont(QFont("Segoe UI Emoji", 12))
             b.setStyleSheet(f"QPushButton {{ background: {bg_color}; color: {fg_color}; border-radius: 18px; }} QPushButton:hover {{ background: #444; }}")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def _avatar_b64_for_user(self, username: str) -> str | None:
        profile = get_user_profile(username) if username else {}
        return profile.get("avatar_b64") if profile else None

    def _set_avatar_label(self, label: QLabel, avatar_b64: str | None, size: int, fallback_text: str):
        circle = pixmap_from_avatar_b64(avatar_b64, size)
        if circle:
            label.setPixmap(circle)
            label.setText("")
            label.setStyleSheet("background: transparent; border-radius: %dpx;" % (size // 2))
        else:
            label.setPixmap(QPixmap())
            label.setText(fallback_text)
            label.setStyleSheet(f"background: #333; border-radius: {size // 2}px; font-size: {size // 2}pt;")

    def _refresh_rendered_avatars(self, username: str, avatar_b64: str | None = None):
        if avatar_b64 is None:
            avatar_b64 = self._avatar_b64_for_user(username)
        for entry in getattr(self, "current_chat_rendered", []):
            msg = entry.get("msg", {}) or {}
            widget = entry.get("widget")
            if msg.get("sender") != username or not widget:
                continue
            if hasattr(widget, "set_avatar_b64"):
                widget.set_avatar_b64(avatar_b64)

    def _update_call_buttons(self):
        for b in [self.btn_priv_voice, self.btn_priv_video,
                  self.btn_grp_voice,  self.btn_grp_video, self.btn_end_call]:
            b.hide()
        self.voice_btn.setEnabled(not self.in_call)
        if self.in_call:
            self.btn_end_call.show()
        elif self.private_chat_user:
            self.btn_priv_voice.show()
            self.btn_priv_video.show()
        elif self.current_room:
            self.btn_grp_voice.show()
            self.btn_grp_video.show()

    # ── Networking ───────────────────────────────────────────

    def connect_to_server(self):
        host     = self.host_entry.text().strip()
        port_str = self.port_entry.text().strip()
        self.status_label.setText("Đang kết nối...")
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((host, int(port_str)))
            self.sock.send(USER_EMAIL.encode('utf-8'))
            self.connected = True

            self.net_worker = NetworkWorker(self.sock)
            self.net_worker.message_received.connect(self.process_message)
            self.net_worker.disconnected.connect(self._on_disconnected)
            self.net_worker.start()

            self._setup_chat_ui()
        except Exception as e:
            self.status_label.setText(f"Lỗi kết nối: {e}")

    def _on_disconnected(self):
        self.connected = False
        self.display_system_message("Đã ngắt kết nối với máy chủ.")

    def _send_json(self, data):
        try:
            # 1. Tự động tạo một cái Khóa (Lock) nếu chưa có
            if not hasattr(self, 'send_lock'):
                self.send_lock = threading.Lock()
                
                
            # 2. Bọc dữ liệu lại
            payload = (json.dumps(data) + "\n").encode('utf-8')
            
            # 3. Bật "Đèn đỏ": Bắt các luồng xếp hàng tuần tự, cấm gửi đè lên nhau
            with self.send_lock:
                self.sock.sendall(payload)
                
        except Exception as e:
            print("Send JSON error:", e)


    # ── Message Processing ───────────────────────────────────

    def process_message(self, msg):
        t = msg.get('type')

        if t == 'welcome':
            self.display_system_message(msg.get('message', ''))
            self._known_rooms.update(msg.get('rooms', []))
            self._rebuild_rooms_list()
            for room in msg.get('rooms', []):
                pass

        elif t == 'chat':
            ts = self.convert_timestamp(msg.get('timestamp'))
            if msg.get('room') == self.current_room and not self.private_chat_user:
                self.display_message(msg.get('sender'), msg.get('message'), ts)
            else:
                room = msg.get('room', '')
                self._increase_room_unread(room)
                if self._settings_value("notify_room", False):
                    self.display_system_message(f"💬 Tin nhắn mới trong phòng {room}")
                    self._play_notification_sound()

        elif t == 'private':
            sender = msg.get('sender')
            if sender in self._blocked_users():
                return
            ts     = self.convert_timestamp(msg.get('timestamp'))
            if self.private_chat_user == sender:
                self.display_private_message(sender, msg.get('message'), ts)
            else:
                self._increase_private_unread(sender)
                if self._settings_value("notify_private", True):
                    self.display_system_message(f"🔒 Tin nhắn mới từ {sender}")
                    self._play_notification_sound()

        elif t == 'file':
            sender    = msg.get('sender')
            filename  = msg.get('filename')
            filedata  = msg.get('filedata')
            filetype  = msg.get('filetype')
            ts        = self.convert_timestamp(msg.get('timestamp'))
            room      = msg.get('room')
            recipient = msg.get('recipient')
            if room:
                if room == self.current_room and not self.private_chat_user:
                    self.receive_file(sender, filename, filedata, filetype, ts)
                else:
                    self._increase_room_unread(room)
                    if self._settings_value("notify_room", False):
                        self.display_system_message(f"📁 File mới trong {room}")
                        self._play_notification_sound()
            elif recipient:
                if sender in self._blocked_users():
                    return
                if self.private_chat_user == sender:
                    self.receive_file(sender, filename, filedata, filetype, ts)
                else:
                    self._increase_private_unread(sender)
                    if self._settings_value("notify_private", True):
                        self.display_system_message(f"🔒 File ẩn từ {sender}")
                        self._play_notification_sound()

        elif t == 'client_list':
            clients = msg.get('clients', [])
            self._online_clients = clients
            self._rebuild_users_list()
            # Cập nhật danh sách online trong profile panel
            if hasattr(self, 'profile_panel'):
                self.profile_panel.set_online_users(clients)

        elif t == 'profile_update':
            sender = msg.get('sender')
            profile = msg.get('profile', {}) or {}
            if sender and profile:
                if sender == self.username and hasattr(self, 'profile_panel'):
                    if "display_name" in profile:
                        self.profile_panel.display_name = profile["display_name"]
                        self.profile_panel.name_lbl.setText(profile["display_name"])
                    if "avatar_b64" in profile:
                        self.profile_panel.set_remote_avatar(profile["avatar_b64"])
                if self.private_chat_user == sender:
                    self._refresh_chat_header()
                    self._update_right_panel(sender, is_user=True)
                self._refresh_rendered_avatars(sender, profile.get("avatar_b64"))

        elif t == 'room_created':
            room = msg.get('room_name')
            if room:
                self._known_rooms.add(room)
                self._rebuild_rooms_list()
            self.display_system_message(f"Đã tạo phòng '{room}'")

        elif t == 'call_request':
            sender, call_type = msg.get('sender'), msg.get('call_type')
            QTimer.singleShot(0, lambda: self.handle_call_request(sender, call_type))
        elif t == 'group_call_request':
            room, caller, call_type = msg.get('room'), msg.get('caller'), msg.get('call_type')
            QTimer.singleShot(0, lambda: self.handle_group_call_request(room, caller, call_type))
        elif t == 'call_response':
            responder, accepted, call_type = msg.get('responder'), msg.get('accepted'), msg.get('call_type', 'video')
            QTimer.singleShot(0, lambda: self.handle_call_response(responder, accepted, call_type))
        elif t == 'call_data':
            sender = msg.get('sender')
            if sender == self.username:
                return
            if msg.get('data_type') == 'video':
                try:
                    fb = base64.b64decode(msg.get('data'))
                    try: self.video_display_queue.put_nowait(fb)
                    except queue.Full: pass
                except Exception: pass
            elif msg.get('data_type') == 'audio':
                try:
                    ab = base64.b64decode(msg.get('data'))
                    try: self.audio_play_queue.put_nowait(ab)
                    except queue.Full: pass
                except Exception: pass
        elif t == 'call_ended':
            peer = msg.get('peer', '')
            QTimer.singleShot(0, lambda: self._on_remote_call_ended(peer))

    # ── Display Helpers ──────────────────────────────────────

    def display_message(self, sender, message, timestamp):
        avatar_b64 = None if sender == self.username else self._avatar_b64_for_user(sender)
        b = MessageBubble(sender, message, timestamp, is_me=(sender == self.username), avatar_b64=avatar_b64)
        self.chat_area.add_widget(b)
        self.current_chat_rendered.append({"msg": {"sender": sender, "content": message, "timestamp": timestamp}, "widget": b})

    def display_private_message(self, sender, message, timestamp):
        avatar_b64 = None if sender == self.username else self._avatar_b64_for_user(sender)
        b = MessageBubble(sender, message, timestamp, is_me=(sender == self.username), is_private=True, avatar_b64=avatar_b64)
        self.chat_area.add_widget(b)
        self.current_chat_rendered.append({"msg": {"sender": sender, "content": message, "timestamp": timestamp}, "widget": b})

    def display_system_message(self, message):
        b = MessageBubble(None, message, None, is_system=True)
        self.chat_area.add_widget(b)
        self.current_chat_rendered.append({"msg": {"sender": "System", "content": message}, "widget": b})

    def display_file_message(self, sender, filename, file_bytes, is_voice, timestamp):
        avatar_b64 = None if sender == self.username else self._avatar_b64_for_user(sender)
        b = FileBubble(sender, filename, file_bytes, is_voice, timestamp,
                       is_me=(sender == self.username),
                       avatar_b64=avatar_b64,
                       on_play=self.play_voice if is_voice else None,
                       on_download=self.download_file)
        self.chat_area.add_widget(b)
        self.current_chat_rendered.append({"msg": {"sender": sender, "filename": filename, "filetype": ".wav" if is_voice else os.path.splitext(filename)[1].lower()}, "widget": b})

    def _show_blocked_chat_help(self):
        target = self._current_chat_target()
        label = self._get_chat_display_name(target) if target else "người này"
        blocked_by = self._private_block_state()
        if blocked_by and blocked_by != self.username:
            show_info(
                self,
                "Bị chặn",
                f"Bạn đã bị {blocked_by} chặn. Bạn không có quyền bỏ chặn trong cuộc trò chuyện này."
            )
            return
        show_info(
            self,
            "Có gì đó không ổn",
            f"Bạn đang chặn {label}. Hãy bỏ chặn nếu muốn nhắn tin hoặc gọi điện."
        )

    def _render_private_chat_view(self, user):
        self.chat_area.clear()
        self._apply_chat_theme()

        blocked_by = self._private_block_state()
        if blocked_by == self.username:
            notice = BlockedNoticeBubble(
                self._get_chat_display_name(user),
                "Bạn đã chặn tin nhắn và cuộc gọi từ tài khoản {name}",
                "Các bạn sẽ không thể nhắn tin hay gọi điện cho nhau trong đoạn chat này.",
                on_unblock=self._toggle_block_current_chat,
                on_help=self._show_blocked_chat_help,
            )
            self.chat_area.add_widget_direct(notice)
            self.current_chat_rendered.append({"msg": {"sender": "System", "content": "blocked_notice", "target": user}, "widget": notice})
            self.chat_area.scroll_to_bottom()
            return

        if blocked_by == user:
            notice = BlockedNoticeBubble(
                self._get_chat_display_name(user),
                "Bạn đã bị tài khoản {name} chặn",
                "Bạn không thể nhắn tin hay gọi điện trong đoạn chat này.",
            )
            self.chat_area.add_widget_direct(notice)
            self.current_chat_rendered.append({"msg": {"sender": "System", "content": "blocked_notice", "target": user}, "widget": notice})
            self.chat_area.scroll_to_bottom()
            return

        try:
            for msg in load_private_history(self.username, user):
                sender   = msg.get("sender")
                ts       = self.convert_timestamp(msg.get("timestamp"))
                content  = msg.get("content")
                filename = msg.get("filename")
                filedata = msg.get("filedata")
                filetype = msg.get("filetype")
                if content:
                    avatar_b64 = None if sender == self.username else self._avatar_b64_for_user(sender)
                    b = MessageBubble(sender, content, ts,
                                      is_me=(sender == self.username), is_private=True,
                                      avatar_b64=avatar_b64)
                    self.chat_area.add_widget_direct(b)
                    self.current_chat_rendered.append({"msg": msg, "widget": b})
                elif filename and filedata:
                    fb       = base64.b64decode(filedata)
                    is_voice = (filetype == ".wav" and filename.startswith("voice_msg_"))
                    avatar_b64 = None if sender == self.username else self._avatar_b64_for_user(sender)
                    b = FileBubble(sender, filename, fb, is_voice, ts,
                                   is_me=(sender == self.username),
                                   avatar_b64=avatar_b64,
                                   on_play=self.play_voice if is_voice else None,
                                   on_download=self.download_file)
                    self.chat_area.add_widget_direct(b)
                    self.current_chat_rendered.append({"msg": msg, "widget": b})
        except Exception:
            pass
        self._update_call_buttons()
        self.chat_area.scroll_to_bottom()

    # ── Sending ──────────────────────────────────────────────

    def send_message(self):
        message = self.message_entry.toPlainText().strip()
        if not message: return
        if self.private_chat_user and self._is_blocked_by_other():
            show_warning(self, "Bị chặn", f"Bạn đã bị {self.private_chat_user} chặn. Không thể gửi tin nhắn.")
            return
        if self.private_chat_user and self.private_chat_user in self._blocked_users():
            show_warning(self, "Bị chặn", "Bạn đã chặn người này. Hãy bỏ chặn nếu muốn gửi tin nhắn.")
            return
        ts = datetime.now().strftime('%H:%M')
        try:
            if self.private_chat_user:
                self._send_json({'type': 'private', 'recipient': self.private_chat_user, 'message': message})
                self.display_private_message(self.username, message, ts)
            else:
                self._send_json({'type': 'chat', 'room': self.current_room, 'message': message})
                self.display_message(self.username, message, ts)
            self.message_entry.clear()
        except Exception as e:
            show_critical(self, "Lỗi", f"Gửi thất bại: {e}")

    def send_file(self):
        filepath, _ = QFileDialog.getOpenFileName(self, "Chọn file")
        if not filepath: return
        if self.private_chat_user and self._is_blocked_by_other():
            show_warning(self, "Bị chặn", f"Bạn đã bị {self.private_chat_user} chặn. Không thể gửi file.")
            return
        if self.private_chat_user and self.private_chat_user in self._blocked_users():
            show_warning(self, "Bị chặn", "Bạn đã chặn người này. Hãy bỏ chặn nếu muốn gửi file.")
            return
        try:
            if os.path.getsize(filepath) > 20 * 1024 * 1024:
                show_warning(self, "Lỗi", "File phải <20MB")
                return
            with open(filepath, 'rb') as f: file_bytes = f.read()
            filedata = base64.b64encode(file_bytes).decode('utf-8')
            filename = os.path.basename(filepath)
            filetype = os.path.splitext(filename)[1].lower()
            data = {'type': 'file', 'filename': filename, 'filedata': filedata, 'filetype': filetype}
            if self.private_chat_user: data['recipient'] = self.private_chat_user
            else: data['room'] = self.current_room
            self._send_json(data)
            is_voice = (filetype == '.wav' and filename.startswith('voice_msg_'))
            self.display_file_message(self.username, filename, file_bytes, is_voice, datetime.now().strftime('%H:%M'))
        except Exception as e:
            show_critical(self, "Lỗi", f"Không thể gửi file: {e}")

    def receive_file(self, sender, filename, filedata, filetype, timestamp):
        try:
            file_bytes = base64.b64decode(filedata)
            is_voice   = (filetype == '.wav' and filename.startswith('voice_msg_'))
            self.display_file_message(sender, filename, file_bytes, is_voice, timestamp)
        except Exception as e:
            self.display_system_message(f"Lỗi nhận file: {e}")

    def play_voice(self, file_bytes):
        try:
            pygame.mixer.music.stop()
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
            tmp.write(file_bytes)
            tmp.close()
            pygame.mixer.music.load(tmp.name)
            pygame.mixer.music.play()
        except Exception as e:
            self.display_system_message(f"Lỗi phát audio: {e}")

    def download_file(self, filename, file_bytes):
        try:
            save_path, _ = QFileDialog.getSaveFileName(self, "Lưu File", filename)
            if save_path:
                with open(save_path, 'wb') as f: f.write(file_bytes)
                self.display_system_message(f"Đã lưu tại {save_path}")
        except Exception as e:
            self.display_system_message(f"Lỗi tải xuống: {e}")

    def open_emoji_picker(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Emoji")
        dlg.setStyleSheet(f"background: #1e1e1e; color: {FG_TEXT};")
        grid = QGridLayout(dlg)
        grid.setSpacing(4)
        grid.setContentsMargins(8, 8, 8, 8)
        emojis = ["😀","😁","😂","🤣","😊","😍","🥰","😘",
                  "😎","🤔","😭","😡","🔥","👍","👎","👏",
                  "🙏","❤️","💔","🎉","✨","🌸","🌈","💯"]
        cols = 8
        for i, e in enumerate(emojis):
            b = QPushButton(e)
            b.setFixedSize(48, 48)
            b.setFont(QFont("Segoe UI Emoji", 18))
            b.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 8px; } QPushButton:hover { background: #333; }")
            b.clicked.connect(lambda _, em=e: (self.message_entry.insertPlainText(em), dlg.accept()))
            grid.addWidget(b, i // cols, i % cols)
        dlg.adjustSize()
        dlg.exec()

    # ── Room / User ──────────────────────────────────────────

    def _update_right_panel(self, title, is_user=False):
        profile = get_user_profile(title) if is_user else {}
        display_name = profile.get("display_name") or self._get_chat_display_name(title)
        self.rp_name.setText(display_name)
        if is_user:
            self._set_avatar_label(self.rp_avatar, profile.get("avatar_b64"), 70, "🐱")
        else:
            self._set_avatar_label(self.rp_avatar, None, 70, "🌐")
        if hasattr(self, 'rp_status'):
            if is_user:
                is_online = title in self._online_clients
                self.rp_status.setText("🟢 Online" if is_online else "Offline")
            else:
                self.rp_status.setText("Phòng nhóm")

        show_personal = bool(is_user)
        self.rp_avatar.setVisible(show_personal)
        self.rp_name.setVisible(show_personal)
        self.rp_status.setVisible(show_personal)
        if hasattr(self, "rp_info_container"):
            self.rp_info_container.setVisible(show_personal)
        if hasattr(self, "rp_group_members_container"):
            self.rp_group_members_container.setVisible(not show_personal)

        if hasattr(self, "rp_fields"):
            def _set_field(key, fallback="—"):
                label = self.rp_fields.get(key)
                if not label:
                    return
                value = (profile.get(key) or "").strip()
                label.setText(value if value else fallback)

            if is_user:
                _set_field("title")
                _set_field("email", fallback=title)
                _set_field("location")
                _set_field("phone")
                _set_field("birthday")
            else:
                for key in ("title", "email", "location", "phone", "birthday"):
                    if key in self.rp_fields:
                        self.rp_fields[key].setText("—")

        # Update group members list when viewing a room
        if not is_user and hasattr(self, 'rp_members_list'):
            self._update_room_members_list(title)

        if hasattr(self, '_refresh_right_settings_page'):
            self._refresh_right_settings_page()

    def _update_room_members_list(self, room_name):
        """Update the members list for a group chat room."""
        if not hasattr(self, 'rp_members_list'):
            return
        
        self.rp_members_list.clear()
        
        # Get members from current room
        # For now, we'll show online users (ideally this should be stored with room info in Firebase)
        for user in sorted(self._online_clients):
            item = QListWidgetItem(f"🟢 {user}")
            item.setData(Qt.ItemDataRole.UserRole, user)
            item.setForeground(QColor(FG_TEXT))
            self.rp_members_list.addItem(item)

    def _on_profile_panel_changed(self, changes: dict):
        """Handle profile changes from the UserProfilePanel edit dialog."""
        try:
            # Build payload for Firebase
            profile = get_user_profile(self.username)
            
            # Update with changes
            if "display_name" in changes:
                profile["display_name"] = changes["display_name"]
            if "title" in changes:
                profile["title"] = changes["title"]
            if "phone" in changes:
                profile["phone"] = changes["phone"]
            if "location" in changes:
                profile["location"] = changes["location"]
            if "birthday" in changes:
                profile["birthday"] = changes["birthday"]
            if "avatar_b64" in changes:
                profile["avatar_b64"] = changes["avatar_b64"]
            
            # Handle password change
            if "new_password" in changes:
                try:
                    old_pwd = changes.get("old_password", "")
                    new_pwd = changes["new_password"]
                    firebase_change_password(USER_EMAIL, old_pwd, new_pwd, ID_TOKEN)
                    show_info(self, "Thành công", "Mật khẩu đã được thay đổi!")
                except Exception as e:
                    show_critical(self, "Lỗi", f"Không thể đổi mật khẩu: {str(e)}")
                    return
            
            # Save profile to Firebase
            save_user_profile(self.username, profile)

            # Broadcast the update so other connected clients can refresh immediately.
            self._send_json({
                "type": "profile_update",
                "profile": profile,
            })
            
            # Update the right panel display
            self._update_right_panel(self.username, is_user=True)
            if hasattr(self, 'profile_panel'):
                if "avatar_b64" in profile:
                    self.profile_panel.set_remote_avatar(profile["avatar_b64"])
                if "display_name" in profile:
                    self.profile_panel.display_name = profile["display_name"]
                    self.profile_panel.name_lbl.setText(profile["display_name"])
            show_info(self, "Thành công", "Hồ sơ đã được cập nhật!")
            
        except Exception as e:
            show_warning(self, "Lỗi", f"Không thể lưu thay đổi: {e}")

    def _refresh_chat_header(self):
        if self.private_chat_user:
            label = self._get_chat_display_name(self.private_chat_user)
            self.chat_title.setText(label)
            if self.private_chat_user in self._blocked_users():
                self.chat_status.setText("Đã chặn")
                self.chat_status.setStyleSheet(f"color: {ACCENT_RED}; font-size: 8pt; background: transparent;")
            else:
                self.chat_status.setText("Đang hoạt động  🟢")
                self.chat_status.setStyleSheet("color: #25D366; font-size: 8pt; background: transparent;")
            profile = get_user_profile(self.private_chat_user)
            self._set_avatar_label(self.chat_header_avatar, profile.get("avatar_b64"), 40, "🐱")
        elif self.current_room:
            label = self._get_chat_display_name(self.current_room)
            self.chat_title.setText(label)
            self.chat_status.setText("Phòng chat nhóm")
            self.chat_status.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent;")
            self._set_avatar_label(self.chat_header_avatar, None, 40, "🌐")

    def _on_room_clicked(self, item):
        if not item: return
        room = item.data(Qt.ItemDataRole.UserRole)
        if not room: return
        
        self.current_room      = room
        self.private_chat_user = None
        self.current_chat_rendered = []
        self._shared_chat_state_cache = self._load_shared_chat_state()
        self._clear_room_unread(room)

        self._refresh_chat_header()
        self._update_right_panel(room, is_user=False)
        self.chat_area.clear()
        self._apply_chat_theme()

        try:
            for msg in load_room_history(room):
                sender   = msg.get("sender")
                ts       = self.convert_timestamp(msg.get("timestamp"))
                content  = msg.get("content")
                filename = msg.get("filename")
                filedata = msg.get("filedata")
                filetype = msg.get("filetype")
                if content:
                    avatar_b64 = None if sender == self.username else self._avatar_b64_for_user(sender)
                    b = MessageBubble(sender, content, ts, is_me=(sender == self.username), avatar_b64=avatar_b64)
                    self.chat_area.add_widget_direct(b)
                    self.current_chat_rendered.append({"msg": msg, "widget": b})
                elif filename and filedata:
                    fb       = base64.b64decode(filedata)
                    is_voice = (filetype == ".wav" and filename.startswith("voice_msg_"))
                    avatar_b64 = None if sender == self.username else self._avatar_b64_for_user(sender)
                    b = FileBubble(sender, filename, fb, is_voice, ts,
                                   is_me=(sender == self.username),
                                   avatar_b64=avatar_b64,
                                   on_play=self.play_voice if is_voice else None,
                                   on_download=self.download_file)
                    self.chat_area.add_widget_direct(b)
                    self.current_chat_rendered.append({"msg": msg, "widget": b})
        except Exception: pass
        self._update_call_buttons()
        self.chat_area.scroll_to_bottom()
        self._refresh_right_settings_page()

    def _on_user_double_click(self, item):
        if not item: return
        user = item.data(Qt.ItemDataRole.UserRole)
        if not user: return
        
        self.current_room      = None
        self.private_chat_user = user
        self._clear_private_unread(user)
        self.current_chat_rendered = []
        self._shared_chat_state_cache = self._load_shared_chat_state()

        self._refresh_chat_header()
        self._update_right_panel(user, is_user=True)
        self._render_private_chat_view(user)
        self._refresh_right_settings_page()

    def create_room(self):
        online_users = []
        for i in range(self.users_list.count()):
            u = self.users_list.item(i).data(Qt.ItemDataRole.UserRole)
            if u:
                online_users.append(u)

        dlg = CreateRoomDialog(self, online_users)
        if dlg.exec():
            name, members = dlg.get_data()
            self._send_json({
                'type': 'create_room',
                'room_name': name,
                'members': members 
            })

    def _build_right_settings_page(self):
        return ChatSettingsPanel(self)

        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        header = QLabel("⚙  Cài đặt cuộc trò chuyện")
        header.setStyleSheet(f"color: {ACCENT_PURPLE}; font-size: 12pt; font-weight: bold; background: transparent;")
        lay.addWidget(header)

        self.settings_context_label = QLabel("")
        self.settings_context_label.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; background: transparent;")
        lay.addWidget(self.settings_context_label)

        def section_card(title_text, subtitle_text=None):
            card = QFrame()
            card.setStyleSheet(f"QFrame {{ background: {BG_MSG}; border-radius: 12px; }}")
            card_lay = QVBoxLayout(card)
            card_lay.setContentsMargins(12, 12, 12, 12)
            card_lay.setSpacing(8)

            title_lbl = QLabel(title_text)
            title_lbl.setStyleSheet(f"color: {FG_TEXT}; font-size: 10pt; font-weight: bold; background: transparent;")
            card_lay.addWidget(title_lbl)
            if subtitle_text:
                sub_lbl = QLabel(subtitle_text)
                sub_lbl.setWordWrap(True)
                sub_lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 8.5pt; background: transparent;")
                card_lay.addWidget(sub_lbl)
            return card, card_lay

        def add_toggle(container, label_text, key, default=True):
            row = QFrame()
            row.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)

            label = QLabel(label_text)
            label.setStyleSheet("background: transparent;")
            rl.addWidget(label)
            rl.addStretch(1)

            cb = QCheckBox()
            cb.setChecked(self._settings_value(key, default))
            cb.setStyleSheet(f"QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 9px; border: 2px solid #555; background: {BG_SIDE}; }} QCheckBox::indicator:checked {{ background: {ACCENT_PURPLE}; border: 2px solid {ACCENT_PURPLE}; }}")
            cb.stateChanged.connect(lambda state, k=key: self._set_setting_value(k, bool(state)))
            rl.addWidget(cb)
            container.addWidget(row)
            return cb

        convo_card, convo_lay = section_card("Màu nền cuộc trò chuyện", "Đổi màu nền sẽ đồng bộ cho tất cả người đang xem cùng cuộc trò chuyện.")
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(CHAT_THEME_PRESETS.keys()))
        self.theme_combo.setStyleSheet(f"QComboBox {{ background: {BG_SIDE}; color: {FG_TEXT}; border: 1px solid #444; border-radius: 8px; padding: 6px 10px; }} QComboBox QAbstractItemView {{ background: {BG_MAIN}; color: {FG_TEXT}; selection-background-color: {ACCENT_PURPLE}; }}")
        convo_lay.addWidget(self.theme_combo)

        theme_btn_row = QHBoxLayout()
        theme_btn_row.setSpacing(8)
        self.apply_theme_btn = QPushButton("Áp dụng nền")
        self.apply_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_theme_btn.setStyleSheet(f"QPushButton {{ background: {ACCENT_BLUE}; color: white; border: none; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} QPushButton:hover {{ background: #0b89d6; }}")
        self.apply_theme_btn.clicked.connect(self._save_theme_for_current_chat)

        self.reset_theme_btn = QPushButton("Đặt mặc định")
        self.reset_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_theme_btn.setStyleSheet(f"QPushButton {{ background: transparent; color: {FG_DIM}; border: 1px solid #555; border-radius: 8px; padding: 8px 12px; }} QPushButton:hover {{ background: #333; }}")
        self.reset_theme_btn.clicked.connect(self._reset_theme_for_current_chat)

        theme_btn_row.addWidget(self.apply_theme_btn)
        theme_btn_row.addWidget(self.reset_theme_btn)
        convo_lay.addLayout(theme_btn_row)

        lay.addWidget(convo_card)

        search_card, search_lay = section_card("Tìm kiếm trong cuộc trò chuyện", "Tìm theo nội dung, tên file hoặc người gửi.")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Nhập từ khóa để tìm...")
        self.search_input.setFixedHeight(36)
        self.search_input.setStyleSheet(f"background: {BG_SIDE}; color: {FG_TEXT}; border: 1px solid #444; border-radius: 8px; padding: 0 10px;")
        self.search_input.returnPressed.connect(self._search_current_chat)
        search_lay.addWidget(self.search_input)

        search_btn_row = QHBoxLayout()
        search_btn_row.setSpacing(8)
        self.search_btn = QPushButton("Tìm")
        self.search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_btn.setStyleSheet(f"QPushButton {{ background: {ACCENT_PURPLE}; color: white; border: none; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} QPushButton:hover {{ background: #8e00e6; }}")
        self.search_btn.clicked.connect(self._search_current_chat)

        self.search_clear_btn = QPushButton("Xóa kết quả")
        self.search_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_clear_btn.setStyleSheet(f"QPushButton {{ background: transparent; color: {FG_DIM}; border: 1px solid #555; border-radius: 8px; padding: 8px 12px; }} QPushButton:hover {{ background: #333; }}")
        self.search_clear_btn.clicked.connect(lambda: self.search_results.clear())
        search_btn_row.addWidget(self.search_btn)
        search_btn_row.addWidget(self.search_clear_btn)
        search_lay.addLayout(search_btn_row)

        self.search_results = QListWidget()
        self.search_results.setMaximumHeight(150)
        self.search_results.setStyleSheet(f"QListWidget {{ background: {BG_SIDE}; border: none; border-radius: 8px; outline: none; }} QListWidget::item {{ padding: 6px 8px; border-radius: 6px; color: {FG_TEXT}; }} QListWidget::item:hover {{ background: #333; }}")
        self.search_results.itemDoubleClicked.connect(self._on_search_result_activated)
        search_lay.addWidget(self.search_results)
        lay.addWidget(search_card)

        media_card, media_lay = section_card("File phương tiện đã gửi", "Ảnh hiển thị dạng xem trước, các file khác giữ kiểu danh sách hiện tại.")
        self.image_media_list = QListWidget()
        self.image_media_list.setMaximumHeight(170)
        self.image_media_list.setStyleSheet(f"QListWidget {{ background: {BG_SIDE}; border: none; border-radius: 8px; outline: none; }} QListWidget::item {{ padding: 6px 8px; border-radius: 8px; color: {FG_TEXT}; }} QListWidget::item:hover {{ background: #333; }}")
        self.image_media_list.itemDoubleClicked.connect(self._on_media_item_activated)
        media_lay.addWidget(QLabel("Ảnh"))
        media_lay.addWidget(self.image_media_list)

        self.file_media_list = QListWidget()
        self.file_media_list.setMaximumHeight(170)
        self.file_media_list.setStyleSheet(f"QListWidget {{ background: {BG_SIDE}; border: none; border-radius: 8px; outline: none; }} QListWidget::item {{ padding: 6px 8px; border-radius: 8px; color: {FG_TEXT}; }} QListWidget::item:hover {{ background: #333; }}")
        self.file_media_list.itemDoubleClicked.connect(self._on_media_item_activated)
        media_lay.addWidget(QLabel("File khác"))
        media_lay.addWidget(self.file_media_list)
        lay.addWidget(media_card)

        notify_card, notify_lay = section_card("Thông báo & âm thanh", "Các tuỳ chọn hiển thị thông báo giống Messenger.")
        self.setting_checks = {}
        self.setting_checks["sound_notification"] = add_toggle(notify_lay, "Bật âm thanh thông báo", "sound_notification", True)
        self.setting_checks["notify_private"] = add_toggle(notify_lay, "Thông báo tin nhắn riêng", "notify_private", True)
        self.setting_checks["notify_room"] = add_toggle(notify_lay, "Thông báo phòng nhóm", "notify_room", False)
        self.setting_checks["show_online_status"] = add_toggle(notify_lay, "Hiện trạng thái online", "show_online_status", True)
        self.setting_checks["confirm_exit"] = add_toggle(notify_lay, "Xác nhận trước khi thoát", "confirm_exit", True)
        lay.addWidget(notify_card)

        privacy_card, privacy_lay = section_card("Quyền riêng tư", "Chặn hoặc xoá hội thoại đang mở.")
        self.block_btn = QPushButton("Chặn người này")
        self.block_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.block_btn.setStyleSheet(f"QPushButton {{ background: {ACCENT_RED}; color: white; border: none; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} QPushButton:hover {{ background: #c0392b; }}")
        self.block_btn.clicked.connect(self._toggle_block_current_chat)
        privacy_lay.addWidget(self.block_btn)

        self.delete_chat_btn = QPushButton("Xóa đoạn chat")
        self.delete_chat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_chat_btn.setStyleSheet(f"QPushButton {{ background: transparent; color: {ACCENT_RED}; border: 1px solid {ACCENT_RED}; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} QPushButton:hover {{ background: #351318; }}")
        self.delete_chat_btn.clicked.connect(self._delete_current_chat_history)
        privacy_lay.addWidget(self.delete_chat_btn)
        lay.addWidget(privacy_card)

        self.settings_status = QLabel("")
        self.settings_status.setWordWrap(True)
        self.settings_status.setStyleSheet(f"color: {FG_DIM}; font-size: 8.5pt; background: transparent;")
        lay.addWidget(self.settings_status)

        lay.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)
        self._refresh_right_settings_page()
        return page

    def _settings_value(self, key: str, default=None):
        settings = self.profile_panel.get_settings() if hasattr(self, 'profile_panel') else {}
        return settings.get(key, default)

    def _current_chat_target(self):
        return self.private_chat_user or self.current_room

    def _current_chat_kind(self):
        return "private" if self.private_chat_user else "room"

    def _current_history(self):
        if self.private_chat_user:
            return load_private_history(self.username, self.private_chat_user)
        if self.current_room:
            return load_room_history(self.current_room)
        return []

    def _private_block_state(self):
        if not self.private_chat_user:
            return None
        shared_state = self._load_shared_chat_state()
        blocked_by = shared_state.get("blocked_by")
        if blocked_by not in (self.username, self.private_chat_user):
            return None
        return blocked_by

    def _is_blocked_by_other(self):
        blocked_by = self._private_block_state()
        return bool(blocked_by and blocked_by != self.username)

    def _is_blocking_current_user(self):
        blocked_by = self._private_block_state()
        return bool(blocked_by and blocked_by == self.username)

    def _local_settings(self):
        settings = self.profile_panel.get_settings() if hasattr(self, 'profile_panel') else {}
        return dict(settings)

    def _save_local_settings(self, settings):
        if hasattr(self, 'profile_panel'):
            self.profile_panel.apply_settings(settings)
        _write_settings(settings)

    def _set_setting_value(self, key, value):
        settings = self._local_settings()
        settings[key] = value
        self._save_local_settings(settings)
        if key == "show_online_status":
            self._rebuild_users_list()
            self._refresh_chat_header()
            if self.private_chat_user:
                self._update_right_panel(self.private_chat_user, is_user=True)
        self._refresh_right_settings_page()

    def _blocked_users(self):
        settings = self._local_settings()
        blocked = settings.get("blocked_users", [])
        return blocked if isinstance(blocked, list) else []

    def _shared_chat_key(self):
        target = self._current_chat_target()
        if not target:
            return None, None
        kind = self._current_chat_kind()
        if kind == "private":
            # Use a stable pair key so both A->B and B->A share one settings document.
            pair = sorted([self.username, target])
            return kind, "__".join(pair)
        return kind, target

    def _load_shared_chat_state(self):
        kind, key = self._shared_chat_key()
        if not kind:
            return {}
        state = load_conversation_settings(kind, key)
        return state if isinstance(state, dict) else {}

    def _save_shared_chat_state(self, **updates):
        kind, key = self._shared_chat_key()
        if not kind:
            return
        state = self._load_shared_chat_state()
        state.update(updates)
        save_conversation_settings(kind, key, state)
        self._shared_chat_state_cache = dict(state)

    def _get_chat_display_name(self, target: str | None) -> str:
        if not target:
            return ""
        
        # First, try to get personal nickname for private chats
        if hasattr(self, 'username'):
            personal_nick = get_personal_nickname(self.username, target)
            if personal_nick and personal_nick != target:
                return personal_nick
        
        # Then, check shared settings (for group chats)
        if target == self._current_chat_target():
            shared_state = self._load_shared_chat_state()
            title = str(shared_state.get("title", "")).strip()
            if title:
                return title
        return target

    def _get_current_chat_theme(self):
        shared_state = self._load_shared_chat_state()
        theme_name = str(shared_state.get("theme", "Midnight")).strip()
        return theme_name if theme_name in CHAT_THEME_PRESETS else "Midnight"

    def _rename_current_chat(self):
        target = self._current_chat_target()
        if not target:
            return
        current_title = self._get_chat_display_name(target)
        is_private = self.private_chat_user is not None
        prompt = "Đặt biệt danh cuộc trò chuyện" if is_private else "Đổi tên nhóm"
        text, ok = QInputDialog.getText(self, prompt, "Tên hiển thị:", text=current_title)
        if not ok:
            return
        title = text.strip()
        if not title:
            show_warning(self, "Lỗi", "Tên hiển thị không được để trống.")
            return
        
        if is_private:
            # For private chat: save as personal nickname (not shared)
            save_personal_nickname(self.username, target, title)
            self.settings_status.setText(f"Đã đặt biệt danh thành {title}.")
            # Refresh both header and sidebar for private chat
            self._refresh_chat_header()
            self._rebuild_users_list()
        else:
            # For group: save to shared settings and refresh sidebar
            self._save_shared_chat_state(title=title)
            self.settings_status.setText(f"Đã đổi tên nhóm thành {title}.")
            self._refresh_chat_header()
            self._rebuild_rooms_list()
        
        self._refresh_right_settings_page()

    def _save_theme_for_current_chat(self):
        theme = self.theme_combo.currentText().strip() or "Midnight"
        if theme not in CHAT_THEME_PRESETS:
            theme = "Midnight"
        self._save_shared_chat_state(theme=theme)
        self.settings_status.setText(f"Đã đổi nền cuộc trò chuyện sang {theme}.")
        self._apply_chat_theme()
        self._refresh_right_settings_page()

    def _reset_theme_for_current_chat(self):
        self._save_shared_chat_state(theme="Midnight")
        self.settings_status.setText("Đã đặt nền mặc định cho cuộc trò chuyện.")
        self._apply_chat_theme()
        self._refresh_right_settings_page()

    def _apply_chat_theme(self):
        theme_name = self._get_current_chat_theme()
        theme = CHAT_THEME_PRESETS.get(theme_name, CHAT_THEME_PRESETS["Midnight"])
        if hasattr(self, "chat_panel"):
            self.chat_panel.setStyleSheet(f"background: {theme['surface']};")
        if hasattr(self, "header_bar"):
            self.header_bar.setStyleSheet(f"background: {theme['panel']}; border-bottom: 1px solid #2a2a2a;")
        if hasattr(self, "input_wrapper"):
            self.input_wrapper.setStyleSheet(f"background: {theme['input']};")
        if hasattr(self, "chat_area"):
            self.chat_area.set_chat_background(theme['surface'])

    def _media_preview_widget(self, filename, sender, file_bytes):
        widget = QFrame()
        widget.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        preview = QLabel()
        preview.setFixedSize(62, 62)
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap()
        pixmap.loadFromData(file_bytes)
        if not pixmap.isNull():
            preview.setPixmap(pixmap.scaled(62, 62, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
        preview.setStyleSheet("background: #111; border-radius: 8px;")
        layout.addWidget(preview)

        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        name_lbl = QLabel(filename)
        name_lbl.setWordWrap(True)
        name_lbl.setStyleSheet(f"color: {FG_TEXT}; background: transparent; font-weight: bold;")
        sender_lbl = QLabel(f"{sender}")
        sender_lbl.setStyleSheet(f"color: {FG_DIM}; background: transparent; font-size: 8.5pt;")
        text_box.addWidget(name_lbl)
        text_box.addWidget(sender_lbl)
        layout.addLayout(text_box, 1)
        return widget

    def _refresh_right_settings_page(self):
        if hasattr(self, "right_settings_panel") and hasattr(self.right_settings_panel, "refresh_from_controller"):
            self.right_settings_panel.refresh_from_controller()
            return
        if not hasattr(self, "settings_context_label"):
            return
        target = self._current_chat_target()
        if not target:
            self.settings_context_label.setText("Chưa chọn cuộc trò chuyện.")
            return

        kind_text = "Tin nhắn riêng" if self.private_chat_user else "Phòng chat"
        theme_name = self._get_current_chat_theme()
        blocked = target in self._blocked_users() if self.private_chat_user else False
        blocked_by_other = self._is_blocked_by_other() if self.private_chat_user else False
        display_name = self._get_chat_display_name(target)

        self.settings_context_label.setText(f"Đang chỉnh: {display_name} • {kind_text}")
        if hasattr(self, "theme_combo"):
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentText(theme_name if theme_name in CHAT_THEME_PRESETS else "Midnight")
            self.theme_combo.blockSignals(False)
        self.block_btn.setVisible(self.private_chat_user is not None and not blocked_by_other)
        self.block_btn.setEnabled(not blocked_by_other)
        self.block_btn.setText("Bỏ chặn" if blocked else "Chặn người này")
        self.delete_chat_btn.setEnabled(bool(target))
        if blocked_by_other:
            self.settings_status.setText(f"Bạn đã bị {self.private_chat_user} chặn.")
        else:
            self.settings_status.setText("")

        history = self._current_history()
        self.image_media_list.clear()
        self.file_media_list.clear()
        self.search_results.clear()
        for msg in history:
            filename = msg.get("filename")
            filedata = msg.get("filedata")
            if filename and filedata:
                sender = msg.get("sender", "")
                filetype = msg.get("filetype", "")
                try:
                    file_bytes = base64.b64decode(filedata)
                except Exception:
                    file_bytes = b""
                if filetype.lower() in {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}:
                    item = QListWidgetItem()
                    item.setData(Qt.ItemDataRole.UserRole, msg)
                    self.image_media_list.addItem(item)
                    self.image_media_list.setItemWidget(item, self._media_preview_widget(filename, sender, file_bytes))
                else:
                    item = QListWidgetItem(f"📎 {filename} • {sender} {filetype}")
                    item.setData(Qt.ItemDataRole.UserRole, msg)
                    self.file_media_list.addItem(item)

        self._apply_chat_theme()

    def _search_current_chat(self):
        query = self.search_input.text().strip().lower()
        self.search_results.clear()
        if not query:
            self.settings_status.setText("Nhập từ khoá để tìm trong cuộc trò chuyện.")
            return

        for index, entry in enumerate(self.current_chat_rendered):
            msg = entry.get("msg", {})
            sender = str(msg.get("sender", ""))
            content = str(msg.get("content", ""))
            filename = str(msg.get("filename", ""))
            filetype = str(msg.get("filetype", ""))
            haystack = " ".join([sender, content, filename, filetype]).lower()
            if query in haystack:
                preview = content if content else filename or filetype or "file"
                label = f"{sender}: {preview[:80]}"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, index)
                self.search_results.addItem(item)

        self.settings_status.setText(f"Tìm thấy {self.search_results.count()} kết quả cho '{query}'.")

    def _scroll_to_rendered_index(self, index: int):
        if index < 0 or index >= len(self.current_chat_rendered):
            return
        widget = self.current_chat_rendered[index].get("widget")
        if widget is not None and hasattr(self, "chat_area"):
            self.chat_area.ensureWidgetVisible(widget)
            self.chat_area.verticalScrollBar().setValue(self.chat_area.verticalScrollBar().value())

    def _on_search_result_activated(self, item):
        index = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(index, int):
            self._scroll_to_rendered_index(index)

    def _on_media_item_activated(self, item):
        msg = item.data(Qt.ItemDataRole.UserRole) or {}
        filedata = msg.get("filedata")
        filename = msg.get("filename", "media.bin")
        if not filedata:
            return
        try:
            file_bytes = base64.b64decode(filedata)
            save_path, _ = QFileDialog.getSaveFileName(self, "Lưu file phương tiện", filename)
            if save_path:
                with open(save_path, "wb") as f:
                    f.write(file_bytes)
                self.display_system_message(f"Đã lưu file vào {save_path}")
        except Exception as e:
            show_warning(self, "Lỗi", f"Không thể mở file: {e}")

    def _toggle_block_current_chat(self):
        target = self._current_chat_target()
        if not target or not self.private_chat_user:
            return
        settings = self._local_settings()
        blocked = settings.get("blocked_users", [])
        if not isinstance(blocked, list):
            blocked = []
        if target in blocked:
            blocked.remove(target)
            self.settings_status.setText(f"Đã bỏ chặn {target}.")
            self._save_shared_chat_state(blocked_by=None)
        else:
            blocked.append(target)
            self.settings_status.setText("Đã chặn người này.")
            show_info(self, "Thông báo", "Đã chặn người này.")
            self._save_shared_chat_state(blocked_by=self.username)
        settings["blocked_users"] = blocked
        self._save_local_settings(settings)
        self._refresh_right_settings_page()
        if target == self.private_chat_user:
            self._render_private_chat_view(target)

    def _sync_shared_chat_state(self):
        target = self._current_chat_target()
        if not target:
            return
        latest_state = self._load_shared_chat_state()
        if latest_state == self._shared_chat_state_cache:
            return
        self._shared_chat_state_cache = dict(latest_state)
        self._refresh_chat_header()
        self._apply_chat_theme()
        self._refresh_right_settings_page()

    def _delete_current_chat_history(self):
        target = self._current_chat_target()
        if not target:
            return
        if not show_question(
            self,
            "Xóa đoạn chat",
            f"Xóa toàn bộ lịch sử của {self._get_chat_display_name(target)}? Hành động này không thể hoàn tác.",
            "Xóa",
            "Hủy"
        ):
            return

        deleted = 0
        if self.private_chat_user:
            deleted = delete_private_history(self.username, self.private_chat_user)
        elif self.current_room:
            deleted = delete_room_history(self.current_room)

        self.chat_area.clear()
        self.display_system_message(f"Đã xóa {deleted} tin nhắn của cuộc trò chuyện này.")
        self.settings_status.setText("Đã xóa lịch sử cuộc trò chuyện.")
        self._refresh_right_settings_page()

    def _set_notification_toggle_state(self, key: str, value: bool):
        self._set_setting_value(key, value)

    def convert_timestamp(self, raw_ts):
        try:
            if not raw_ts: return datetime.now().strftime('%H:%M')
            dt = datetime.fromisoformat(str(raw_ts))
            if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone(timedelta(hours=7))).strftime('%H:%M')
        except Exception: return datetime.now().strftime('%H:%M')

    # ── Voice Recording ────────────────────────────
    
    def toggle_recording(self):
        if self.in_call: return
        if not self.is_recording: self.start_recording()
        else: self.stop_recording()

    def start_recording(self):
        self.is_recording = True
        self.audio_frames = []
        self.voice_btn.setText("🔴")
        self.voice_btn.setStyleSheet(f"QPushButton {{ background: #E74856; color: white; border-radius: 18px; }}")
        try:
            self.rec_interface = pyaudio.PyAudio()
            self.rec_stream    = self.rec_interface.open(
                format=AUDIO_FORMAT, channels=AUDIO_CHANNELS, rate=AUDIO_RATE,
                input=True, frames_per_buffer=AUDIO_CHUNK, stream_callback=self._audio_callback)
            self.rec_stream.start_stream()
            self.rec_thread = threading.Thread(target=self._recording_loop, daemon=True)
            self.rec_thread.start()
        except Exception: self.is_recording = False

    def _audio_callback(self, in_data, frame_count, time_info, status):
        if self.is_recording: self.audio_frames.append(in_data)
        return (in_data, pyaudio.paContinue)

    def _recording_loop(self):
        while self.is_recording: time.sleep(0.1)
        if self.rec_stream and self.rec_stream.is_active():
            self.rec_stream.stop_stream()
            self.rec_stream.close()
        self.rec_stream = None

    def stop_recording(self):
        if not self.is_recording: return
        self.is_recording = False
        self.voice_btn.setText("🎤")
        self.voice_btn.setStyleSheet("QPushButton { background: transparent; color: #A200FF; border-radius: 18px; }")
        if self.rec_thread:
            self.rec_thread.join(timeout=1.0)
            self.rec_thread = None
        if not self.audio_frames: return
        try:
            sw = self.rec_interface.get_sample_size(AUDIO_FORMAT)
            with wave.open(self.temp_audio_file, 'wb') as wf:
                wf.setnchannels(AUDIO_CHANNELS)
                wf.setsampwidth(sw)
                wf.setframerate(AUDIO_RATE)
                wf.writeframes(b''.join(self.audio_frames))
            self._send_voice_message_file(self.temp_audio_file)
        except Exception: pass
        if self.rec_interface: self.rec_interface.terminate(); self.rec_interface = None

    def _send_voice_message_file(self, filepath):
        try:
            with open(filepath, 'rb') as f: file_bytes = f.read()
            filedata = base64.b64encode(file_bytes).decode('utf-8')
            filename = f"voice_msg_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
            data = {'type': 'file', 'filename': filename, 'filedata': filedata, 'filetype': '.wav'}
            if self.private_chat_user: data['recipient'] = self.private_chat_user
            else: data['room'] = self.current_room
            self._send_json(data)
            self.display_file_message(self.username, filename, file_bytes, True, datetime.now().strftime('%H:%M'))
        except Exception: pass

    # ── MỚI LÕI GỌI VIDEO BẰNG QTHREAD ────────────────────────────

    def _normalize_call_type(self, call_type):
        # Video calls should carry audio as well, similar to Messenger.
        if call_type == 'video':
            return 'both'
        return call_type

    def initiate_call(self, target_type, call_type):
        if self.in_call: return
        normalized_type = self._normalize_call_type(call_type)
        if target_type == 'private':
            if not self.private_chat_user: return
            self._send_json({'type': 'call_request', 'recipient': self.private_chat_user, 'call_type': normalized_type})
            self.call_peer = self.private_chat_user
            self.is_group_call = False
        else:
            if not self.current_room: return
            self._send_json({'type': 'group_call_request', 'room': self.current_room, 'caller': self.username, 'call_type': normalized_type})
            self.call_peer = self.current_room
            self.is_group_call = True
            self._start_call_internal(self.current_room, normalized_type, is_group=True)
        self._update_call_buttons()

    def handle_call_request(self, caller, call_type):
        normalized_type = self._normalize_call_type(call_type)
        if self.in_call:
            self._send_json({'type': 'call_response', 'caller': caller, 'accepted': False, 'call_type': normalized_type})
            return
        call_type_display = "video" if normalized_type == 'both' else normalized_type
        accepted = show_incoming_call(self, caller, call_type_display)
        self._send_json({'type': 'call_response', 'caller': caller, 'responder': self.username, 'accepted': accepted, 'call_type': normalized_type})
        if accepted:
            self.call_peer = caller
            self.is_group_call = False
            QTimer.singleShot(200, lambda: self._start_call_internal(caller, normalized_type, is_group=False))
        self._update_call_buttons()

    def handle_group_call_request(self, room, caller, call_type):
        normalized_type = self._normalize_call_type(call_type)
        if self.in_call or caller == self.username: return
        call_type_display = "video" if normalized_type == 'both' else normalized_type
        if show_question(self, "Cuộc gọi nhóm", f"{caller} gọi {call_type_display} trong '{room}'. Tham gia?", "Tham gia", "Từ chối"):
            self.call_peer = room
            self.is_group_call = True
            QTimer.singleShot(200, lambda: self._start_call_internal(room, normalized_type, is_group=True))
        self._update_call_buttons()

    def handle_call_response(self, responder, accepted, call_type):
        normalized_type = self._normalize_call_type(call_type)
        if accepted:
            self.call_peer = responder
            self.is_group_call = False
            self._start_call_internal(responder, normalized_type, is_group=False)
        self._update_call_buttons()

    def _on_remote_call_ended(self, peer):
        self._stop_call_internal()
        self._update_call_buttons()

    def end_call(self):
        if not self.in_call: return
        if self.is_group_call: self._send_json({'type': 'end_call', 'is_group': True, 'room': self.call_peer})
        else: self._send_json({'type': 'end_call', 'is_group': False})
        self._stop_call_internal()
        self._update_call_buttons()

    def _send_encoded_video(self, b64_data):
        """Hàm được gọi bởi Camera Thread để gửi data đi"""
        payload = {'type': 'call_data', 'data': b64_data, 'data_type': 'video', 'sender': self.username}
        payload['room' if self.is_group_call else 'peer'] = self.call_peer
        self._send_json(payload)

    def _start_call_internal(self, peer, call_type, is_group):
        if self.in_call: return
        self.in_call = True
        self.call_peer = peer
        self.call_type = call_type
        self.is_group_call = is_group
        self.call_stop_event.clear()

        # AUDIO (Vẫn dùng threading.Thread vì audio không liên quan UI)
        if call_type in ('voice', 'both'):
            try:
                self.audio_interface = pyaudio.PyAudio()
                self.audio_stream_in = self.audio_interface.open(format=AUDIO_FORMAT, channels=AUDIO_CHANNELS, rate=AUDIO_RATE, input=True, frames_per_buffer=AUDIO_CHUNK)
                self.audio_stream_out = self.audio_interface.open(format=AUDIO_FORMAT, channels=AUDIO_CHANNELS, rate=AUDIO_RATE, output=True, frames_per_buffer=AUDIO_CHUNK)
                self.audio_send_thread = threading.Thread(target=self._audio_send_loop, daemon=True)
                self.audio_send_thread.start()
                self.audio_play_thread = threading.Thread(target=self._audio_play_loop, daemon=True)
                self.audio_play_thread.start()
            except Exception: pass

        # VIDEO (Chạy bằng QThread an toàn)
        if call_type in ('video', 'both'):
            # Khởi tạo luồng Camera gửi đi
            self.cam_thread = CameraCaptureThread()
            self.cam_thread.local_frame_signal.connect(self._update_local_video_frame)
            self.cam_thread.encoded_frame_signal.connect(self._send_encoded_video)
            self.cam_thread.start()

            # Khởi tạo luồng Giải mã Video nhận về
            self.vid_dec_thread = VideoDecodeThread(self.video_display_queue)
            self.vid_dec_thread.remote_frame_signal.connect(self._update_remote_video_frame)
            self.vid_dec_thread.start()

        QTimer.singleShot(0, self._open_call_window)
        self._update_call_buttons()

    def _stop_call_internal(self):
        if not self.in_call and not self.call_stop_event.is_set(): return
        self.call_stop_event.set()
        self.in_call = False
        self.call_peer = None
        self.call_type = None
        self.is_group_call = False

        if self.call_window:
            try: self.call_window.close()
            except: pass
            self.call_window = None

        # Dừng an toàn các luồng QThread
        if getattr(self, 'cam_thread', None):
            self.cam_thread.stop()
            self.cam_thread = None
        if getattr(self, 'vid_dec_thread', None):
            self.vid_dec_thread.stop()
            self.vid_dec_thread = None

        with self.video_display_queue.mutex: self.video_display_queue.queue.clear()
        with self.audio_play_queue.mutex:    self.audio_play_queue.queue.clear()

        def _cleanup_audio():
            time.sleep(0.3)
            try:
                if getattr(self, 'audio_stream_in', None):
                    try: self.audio_stream_in.stop_stream(); self.audio_stream_in.close()
                    except: pass
            except: pass
            try:
                if getattr(self, 'audio_stream_out', None):
                    try: self.audio_stream_out.stop_stream(); self.audio_stream_out.close()
                    except: pass
            except: pass
            try:
                if getattr(self, 'audio_interface', None): self.audio_interface.terminate()
            except: pass
            self.audio_stream_in = None
            self.audio_stream_out = None
            self.audio_interface = None

        threading.Thread(target=_cleanup_audio, daemon=True).start()

    def _audio_send_loop(self):
        while not self.call_stop_event.is_set():
            stream = self.audio_stream_in
            if not stream: time.sleep(0.02); continue
            try:
                data = stream.read(AUDIO_CHUNK, exception_on_overflow=False)
                if self.call_stop_event.is_set(): break
                b64 = base64.b64encode(data).decode('utf-8')
                payload = {'type': 'call_data', 'data': b64, 'data_type': 'audio', 'sender': self.username}
                payload['room' if self.is_group_call else 'peer'] = self.call_peer
                self._send_json(payload)
            except Exception: pass

    def _audio_play_loop(self):
        while not self.call_stop_event.is_set():
            try: audio_bytes = self.audio_play_queue.get(timeout=0.3)
            except queue.Empty: continue
            if self.call_stop_event.is_set(): break
            stream = self.audio_stream_out
            if stream:
                try: stream.write(audio_bytes, exception_on_underflow=False)
                except: pass

    def _update_remote_video_frame(self, pixmap):
        try:
            if getattr(self, 'call_video_label_remote', None) and self.in_call:
                self.call_video_label_remote.setPixmap(pixmap.scaled(
                    self.call_video_label_remote.size(), 
                    Qt.AspectRatioMode.KeepAspectRatio, 
                    Qt.TransformationMode.SmoothTransformation))
        except Exception as e:
            print("Lỗi hiển thị Remote:", e)

    def _update_local_video_frame(self, pixmap):
        try:
            if getattr(self, 'call_video_label_local', None) and self.in_call:
                self.call_video_label_local.setPixmap(pixmap.scaled(
                    self.call_video_label_local.size(), 
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding, 
                    Qt.TransformationMode.SmoothTransformation))
        except Exception as e:
            print("Lỗi hiển thị Local:", e)

    # ── GIAO DIỆN PICTURE-IN-PICTURE (PIP) ──
    def _open_call_window(self):
        try:
            peer_info = f"Nhóm: {self.call_peer}" if self.is_group_call else self.call_peer
            self.call_window = QDialog(self)
            self.call_window.setWindowTitle(f"Cuộc gọi: {peer_info}")
            self.call_window.setStyleSheet(f"background: #181818; color: {FG_TEXT};")
            self.call_window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.call_window.rejected.connect(self.end_call)

            lay = QVBoxLayout(self.call_window)
            lay.setContentsMargins(20, 20, 20, 20)
            lay.setSpacing(15)

            tl = QLabel(f"📞  {peer_info}")
            tl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
            tl.setStyleSheet(f"color: {ACCENT_PURPLE}; background: transparent;")
            tl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(tl)

            if self.call_type in ('video', 'both'):
                self.call_window.resize(800, 600)

                self.video_container = QFrame()
                self.video_container.setStyleSheet("background: #000; border-radius: 12px; border: 1px solid #333;")
                
                self.call_video_label_remote = QLabel(self.video_container)
                self.call_video_label_remote.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.call_video_label_remote.setText("Đang chờ tín hiệu video...")
                self.call_video_label_remote.setStyleSheet("color: #888; font-size: 14pt; background: transparent;")
                
                self.call_video_label_local = QLabel(self.video_container)
                self.call_video_label_local.setFixedSize(160, 120)
                self.call_video_label_local.setStyleSheet("background: #222; border: 2px solid #555; border-radius: 8px;")
                self.call_video_label_local.setAlignment(Qt.AlignmentFlag.AlignCenter)

                def resize_video_container(event):
                    self.call_video_label_remote.resize(self.video_container.size())
                    self.call_video_label_local.move(
                        self.video_container.width() - self.call_video_label_local.width() - 16,
                        self.video_container.height() - self.call_video_label_local.height() - 16
                    )
                    QFrame.resizeEvent(self.video_container, event)
                
                self.video_container.resizeEvent = resize_video_container
                lay.addWidget(self.video_container, 1)

            else:
                self.call_window.resize(300, 160)
                self.call_video_label_remote = None
                self.call_video_label_local = None
                al = QLabel("🎧  Cuộc gọi thoại")
                al.setAlignment(Qt.AlignmentFlag.AlignCenter)
                al.setStyleSheet(f"color: {FG_TEXT}; font-size: 11pt; background: transparent;")
                lay.addWidget(al)

            btn_lay = QHBoxLayout()
            eb = QPushButton("Kết thúc cuộc gọi")
            eb.setFixedSize(200, 44)
            eb.setStyleSheet(f"QPushButton {{ background: {ACCENT_RED}; color: white; border-radius: 22px; border: none; font-weight: bold; font-size: 11pt; }} QPushButton:hover {{ background: #c0392b; }}")
            eb.clicked.connect(self.end_call)
            
            btn_lay.addStretch()
            btn_lay.addWidget(eb)
            btn_lay.addStretch()
            
            lay.addLayout(btn_lay)

            self.call_window.show()
        except Exception as e: 
            print("Lỗi UI Call Window:", e)

    def closeEvent(self, event):
        if self._settings_value("confirm_exit", True):
            if not show_exit_confirm(self):
                event.ignore()
                return
        try:
            if self.in_call:       self.end_call()
            if self.is_recording:  self.is_recording = False
            if self.net_worker:    self.net_worker.stop()
            if self.sock:
                try: self.sock.close()
                except: pass
        except: pass
        event.accept()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = SimplifiedClient()
    window.show()
    sys.exit(app.exec())