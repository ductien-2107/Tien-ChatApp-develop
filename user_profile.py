"""
user_profile.py  –  Panel thông tin người dùng
Tính năng:
  • Hiển thị thông tin tài khoản (email, tên hiển thị)
  • Đổi avatar (upload ảnh, crop tròn)
    • Lưu/đọc cài đặt người dùng để dùng trong client
"""

import base64
import os
import json
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QDialog, QFileDialog, QLineEdit,
    QCheckBox, QScrollArea, QListWidget, QListWidgetItem,
    QStackedWidget, QSizePolicy, QApplication, QGraphicsDropShadowEffect
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QTimer, QPropertyAnimation, QRect, QEasingCurve
from PyQt6.QtGui import (
    QFont, QPixmap, QPainter, QBrush, QColor, QPen,
    QImage, QPainterPath, QLinearGradient
)
from firebase_service import get_user_profile, save_user_profile
from custom_dialogs import show_info, show_warning, show_critical

# ── Theme (đồng bộ với Chat_Client.py) ──────────────────────────────────────
BG_MAIN    = "#1c1c1c"
BG_CHAT    = "#252526"
BG_SIDE    = "#1e1e1e"
BG_MSG     = "#2d2d2d"
FG_TEXT    = "#e0e0e0"
FG_DIM     = "#888888"
ACCENT_PURPLE = "#A200FF"
ACCENT_GREEN  = "#25D366"
ACCENT_RED    = "#E74856"
ACCENT_BLUE   = "#007ACC"

# Thư mục lưu dữ liệu local
APP_DATA_DIR = Path.home() / ".chat_app"
APP_DATA_DIR.mkdir(exist_ok=True)
AVATAR_PATH    = APP_DATA_DIR / "avatar.png"
SETTINGS_PATH  = APP_DATA_DIR / "settings.json"


# ────────────────────────────────────────────────────────────────────────────
#  Hàm tiện ích: Cắt ảnh thành hình tròn
# ────────────────────────────────────────────────────────────────────────────
def make_circle_pixmap(pixmap: QPixmap, size: int) -> QPixmap:
    """Scale và crop pixmap thành hình tròn với đường viền màu accent."""
    scaled = pixmap.scaled(size, size,
                           Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                           Qt.TransformationMode.SmoothTransformation)
    # Cắt giữa nếu ảnh không vuông
    if scaled.width() > size or scaled.height() > size:
        x = (scaled.width()  - size) // 2
        y = (scaled.height() - size) // 2
        scaled = scaled.copy(x, y, size, size)

    result = QPixmap(size, size)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, scaled)

    # Viền gradient
    pen = QPen(QColor(ACCENT_PURPLE), 2.5)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(1, 1, size - 2, size - 2)
    painter.end()
    return result


def pixmap_from_avatar_b64(b64_data: str | None, size: int) -> QPixmap | None:
    if not b64_data:
        return None
    try:
        data = base64.b64decode(b64_data)
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            return None
        if pixmap.isNull():
            return None
        return make_circle_pixmap(pixmap, size)
    except Exception:
        return None


# ────────────────────────────────────────────────────────────────────────────
#  Dialog: Đổi tên hiển thị
# ────────────────────────────────────────────────────────────────────────────
class EditDisplayNameDialog(QDialog):
    name_changed = pyqtSignal(str)

    def __init__(self, current_name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Đổi tên hiển thị")
        self.setFixedSize(340, 180)
        self.setStyleSheet(f"background: {BG_MAIN}; color: {FG_TEXT}; font-family: 'Segoe UI';")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(12)

        title = QLabel("✏  Tên hiển thị")
        title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {ACCENT_PURPLE}; background: transparent;")
        root.addWidget(title)

        self.name_entry = QLineEdit(current_name)
        self.name_entry.setFixedHeight(40)
        self.name_entry.setMaxLength(40)
        self.name_entry.setStyleSheet(f"""
            QLineEdit {{
                background: {BG_MSG}; color: {FG_TEXT};
                border: 1px solid #444; border-radius: 8px; padding: 0 12px; font-size: 11pt;
            }}
            QLineEdit:focus {{ border: 1px solid {ACCENT_PURPLE}; }}
        """)
        root.addWidget(self.name_entry)

        row = QHBoxLayout()
        cancel = QPushButton("Hủy")
        cancel.setStyleSheet(f"QPushButton {{ background: transparent; border: 1px solid #555; border-radius: 6px; padding: 6px 16px; }} QPushButton:hover {{ background: #333; }}")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Lưu")
        save.setStyleSheet(f"QPushButton {{ background: {ACCENT_PURPLE}; color: white; border: none; border-radius: 6px; padding: 6px 16px; font-weight: bold; }} QPushButton:hover {{ background: #8e00e6; }}")
        save.clicked.connect(self._save)
        row.addStretch()
        row.addWidget(cancel)
        row.addWidget(save)
        root.addLayout(row)

    def _save(self):
        name = self.name_entry.text().strip()
        if not name:
            return
        self.name_changed.emit(name)
        self.accept()


# ────────────────────────────────────────────────────────────────────────────
#  Dialog: Chỉnh sửa hồ sơ (Đổi tên, mật khẩu, avatar)
# ────────────────────────────────────────────────────────────────────────────
class EditProfileDialog(QDialog):
    profile_changed = pyqtSignal(dict)  # Emit dict with changed fields

    def __init__(self, current_display_name: str, username: str, parent=None):
        super().__init__(parent)
        self.username = username
        # Load current profile
        self.current_profile = get_user_profile(username)
        
        self.setWindowTitle("Chỉnh sửa hồ sơ")
        self.setFixedSize(420, 650)
        self.setStyleSheet(f"background: {BG_MAIN}; color: {FG_TEXT}; font-family: 'Segoe UI';")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        # ── Title ────────────────────────────────────────────────────────
        title = QLabel("⚙  Chỉnh sửa hồ sơ")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {ACCENT_PURPLE}; background: transparent;")
        root.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ background: {BG_MAIN}; border: none; }} QScrollBar:vertical {{ background: {BG_MSG}; }}")
        
        content = QWidget()
        content_lay = QVBoxLayout(content)
        content_lay.setContentsMargins(0, 0, 0, 0)
        content_lay.setSpacing(14)

        # ── Helper function to create input frame ────────────────────────
        def _add_field_frame(label_text, icon, key, placeholder=""):
            frame = QFrame()
            frame.setStyleSheet(f"background: {BG_MSG}; border-radius: 8px; border: 1px solid #333;")
            lay = QVBoxLayout(frame)
            lay.setContentsMargins(12, 12, 12, 12)
            lay.setSpacing(6)

            label = QLabel(f"{icon} {label_text}")
            label.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            label.setStyleSheet(f"color: {ACCENT_PURPLE}; background: transparent;")
            lay.addWidget(label)

            entry = QLineEdit()
            entry.setFixedHeight(36)
            entry.setPlaceholderText(placeholder)
            entry.setText(self.current_profile.get(key, ""))
            entry.setStyleSheet(f"""
                QLineEdit {{
                    background: {BG_MAIN}; color: {FG_TEXT}; border: 1px solid #444; 
                    border-radius: 6px; padding: 0 10px; font-size: 10pt;
                }}
                QLineEdit:focus {{ border: 1px solid {ACCENT_PURPLE}; }}
            """)
            lay.addWidget(entry)
            return entry, frame

        # ── Avatar Section ───────────────────────────────────────────────
        avatar_frame = QFrame()
        avatar_frame.setStyleSheet(f"background: {BG_MSG}; border-radius: 8px; border: 1px solid #333;")
        avatar_lay = QVBoxLayout(avatar_frame)
        avatar_lay.setContentsMargins(12, 12, 12, 12)
        avatar_lay.setSpacing(8)

        avatar_label = QLabel("📷 Ảnh đại diện")
        avatar_label.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        avatar_label.setStyleSheet(f"color: {ACCENT_PURPLE}; background: transparent;")
        avatar_lay.addWidget(avatar_label)

        avatar_btn = QPushButton("Đổi ảnh đại diện")
        avatar_btn.setFixedHeight(36)
        avatar_btn.setStyleSheet(f"QPushButton {{ background: {ACCENT_BLUE}; color: white; border: none; border-radius: 6px; font-weight: bold; }} QPushButton:hover {{ background: #0066cc; }}")
        avatar_btn.clicked.connect(self._change_avatar)
        avatar_lay.addWidget(avatar_btn)
        content_lay.addWidget(avatar_frame)

        # ── All profile fields ───────────────────────────────────────────
        self.name_input, name_frame = _add_field_frame("Tên hiển thị", "👤", "display_name", "Ví dụ: Tên của bạn")
        content_lay.addWidget(name_frame)

        self.title_input, title_frame = _add_field_frame("Chức danh", "💼", "title", "Ví dụ: UI/UX Designer")
        content_lay.addWidget(title_frame)

        self.phone_input, phone_frame = _add_field_frame("Điện thoại", "📱", "phone", "Ví dụ: 0901234567")
        content_lay.addWidget(phone_frame)

        self.location_input, location_frame = _add_field_frame("Địa chỉ", "📍", "location", "Ví dụ: Hà Nội, Việt Nam")
        content_lay.addWidget(location_frame)

        self.birthday_input, birthday_frame = _add_field_frame("Ngày sinh", "🎂", "birthday", "Ví dụ: 25/05/1990")
        content_lay.addWidget(birthday_frame)

        # ── Password Change ──────────────────────────────────────────────
        pwd_frame = QFrame()
        pwd_frame.setStyleSheet(f"background: {BG_MSG}; border-radius: 8px; border: 1px solid #333;")
        pwd_lay = QVBoxLayout(pwd_frame)
        pwd_lay.setContentsMargins(12, 12, 12, 12)
        pwd_lay.setSpacing(8)

        pwd_label = QLabel("🔐 Đổi mật khẩu")
        pwd_label.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        pwd_label.setStyleSheet(f"color: {ACCENT_PURPLE}; background: transparent;")
        pwd_lay.addWidget(pwd_label)

        old_pwd_label = QLabel("Mật khẩu hiện tại:")
        old_pwd_label.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; background: transparent;")
        pwd_lay.addWidget(old_pwd_label)

        self.old_pwd_input = QLineEdit()
        self.old_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.old_pwd_input.setFixedHeight(36)
        self.old_pwd_input.setPlaceholderText("Nhập mật khẩu hiện tại...")
        self.old_pwd_input.setStyleSheet(f"""
            QLineEdit {{
                background: {BG_MAIN}; color: {FG_TEXT}; border: 1px solid #444; 
                border-radius: 6px; padding: 0 10px; font-size: 10pt;
            }}
            QLineEdit:focus {{ border: 1px solid {ACCENT_PURPLE}; }}
        """)
        pwd_lay.addWidget(self.old_pwd_input)

        new_pwd_label = QLabel("Mật khẩu mới:")
        new_pwd_label.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; background: transparent;")
        pwd_lay.addWidget(new_pwd_label)

        self.new_pwd_input = QLineEdit()
        self.new_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_pwd_input.setFixedHeight(36)
        self.new_pwd_input.setPlaceholderText("Nhập mật khẩu mới...")
        self.new_pwd_input.setStyleSheet(f"""
            QLineEdit {{
                background: {BG_MAIN}; color: {FG_TEXT}; border: 1px solid #444; 
                border-radius: 6px; padding: 0 10px; font-size: 10pt;
            }}
            QLineEdit:focus {{ border: 1px solid {ACCENT_PURPLE}; }}
        """)
        pwd_lay.addWidget(self.new_pwd_input)

        confirm_pwd_label = QLabel("Xác nhận mật khẩu mới:")
        confirm_pwd_label.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; background: transparent;")
        pwd_lay.addWidget(confirm_pwd_label)

        self.confirm_pwd_input = QLineEdit()
        self.confirm_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_pwd_input.setFixedHeight(36)
        self.confirm_pwd_input.setPlaceholderText("Xác nhận mật khẩu mới...")
        self.confirm_pwd_input.setStyleSheet(f"""
            QLineEdit {{
                background: {BG_MAIN}; color: {FG_TEXT}; border: 1px solid #444; 
                border-radius: 6px; padding: 0 10px; font-size: 10pt;
            }}
            QLineEdit:focus {{ border: 1px solid {ACCENT_PURPLE}; }}
        """)
        pwd_lay.addWidget(self.confirm_pwd_input)
        content_lay.addWidget(pwd_frame)

        scroll.setWidget(content)
        root.addWidget(scroll)

        # ── Buttons ──────────────────────────────────────────────────────
        btn_lay = QHBoxLayout()
        btn_lay.setSpacing(10)

        cancel_btn = QPushButton("Hủy")
        cancel_btn.setFixedHeight(40)
        cancel_btn.setStyleSheet(f"QPushButton {{ background: transparent; border: 1px solid #555; border-radius: 8px; font-weight: bold; }} QPushButton:hover {{ background: #333; }}")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Lưu thay đổi")
        save_btn.setFixedHeight(40)
        save_btn.setStyleSheet(f"QPushButton {{ background: {ACCENT_PURPLE}; color: white; border: none; border-radius: 8px; font-weight: bold; }} QPushButton:hover {{ background: #8e00e6; }}")
        save_btn.clicked.connect(self._save)

        btn_lay.addWidget(cancel_btn)
        btn_lay.addWidget(save_btn)
        root.addLayout(btn_lay)

    def _change_avatar(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn ảnh đại diện", "",
            "Ảnh (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if not path:
            return
        px = QPixmap(path)
        if px.isNull():
            show_warning(self, "Lỗi", "Không thể đọc file ảnh!")
            return
        # Lưu
        px.save(str(AVATAR_PATH), "PNG")
        show_info(self, "Thành công", "Ảnh đại diện đã được cập nhật!")

    def _save(self):
        new_display_name = self.name_input.text().strip()
        new_pwd = self.new_pwd_input.text()
        confirm_pwd = self.confirm_pwd_input.text()

        # Kiểm tra dữ liệu
        if not new_display_name:
            show_warning(self, "Lỗi", "Tên hiển thị không được để trống!")
            return

        changes = {
            "display_name": new_display_name,
            "title": self.title_input.text().strip(),
            "phone": self.phone_input.text().strip(),
            "location": self.location_input.text().strip(),
            "birthday": self.birthday_input.text().strip(),
        }

        # Kiểm tra mật khẩu nếu muốn thay đổi
        if new_pwd or self.old_pwd_input.text():
            if not self.old_pwd_input.text():
                show_warning(self, "Lỗi", "Vui lòng nhập mật khẩu hiện tại!")
                return
            if not new_pwd:
                show_warning(self, "Lỗi", "Vui lòng nhập mật khẩu mới!")
                return
            if new_pwd != confirm_pwd:
                show_warning(self, "Lỗi", "Mật khẩu mới không khớp!")
                return
            if len(new_pwd) < 6:
                show_warning(self, "Lỗi", "Mật khẩu mới phải dài ít nhất 6 ký tự!")
                return
            changes["old_password"] = self.old_pwd_input.text()
            changes["new_password"] = new_pwd

        self.profile_changed.emit(changes)
        self.accept()


# ────────────────────────────────────────────────────────────────────────────
#  Panel chính: UserProfilePanel
#  Tích hợp trực tiếp vào sidebar của Chat_Client.py
# ────────────────────────────────────────────────────────────────────────────
class UserProfilePanel(QWidget):
    """
    Widget hiển thị hồ sơ người dùng.
    """
    profile_changed = pyqtSignal(dict)  # Emitted when profile is updated

    def __init__(self, username: str, parent=None):
        super().__init__(parent)
        self.username     = username
        self.current_profile = get_user_profile(username)
        self.display_name = self.current_profile.get("display_name") or username.split("@")[0]
        self.avatar_pixmap: QPixmap | None = None

        # Dữ liệu online cơ bản
        self.online_users: list[str] = []

        # Settings
        self.settings = _load_settings()

        self.setFixedWidth(260)
        self.setStyleSheet(f"background: {BG_SIDE};")
        self._build()
        self._load_avatar()

    # ── Build UI ─────────────────────────────────────────────────────────
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Header: Avatar + tên ──────────────────────────────────────────
        header = QFrame()
        header.setFixedHeight(140)
        header.setStyleSheet(f"""
            QFrame {{
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 #2a0050, stop:1 {BG_SIDE}
                );
                border-bottom: 1px solid #2a2a2a;
            }}
        """)
        hl = QVBoxLayout(header)
        hl.setContentsMargins(16, 16, 16, 12)
        hl.setSpacing(6)

        av_row = QHBoxLayout()
        av_row.setSpacing(12)

        # Avatar container (clickable)
        self.avatar_container = QWidget()
        self.avatar_container.setFixedSize(64, 64)
        self.avatar_container.setCursor(Qt.CursorShape.PointingHandCursor)
        self.avatar_container.setToolTip("Click để đổi avatar")
        self.avatar_container.mousePressEvent = lambda _: self.change_avatar()

        self.avatar_lbl = QLabel(self.avatar_container)
        self.avatar_lbl.setFixedSize(64, 64)
        self.avatar_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_lbl.setText("🐱")
        self.avatar_lbl.setFont(QFont("Segoe UI Emoji", 28))
        self.avatar_lbl.setStyleSheet("background: #333; border-radius: 32px; font-size: 28pt;")

        # Camera icon overlay
        self.cam_overlay = QLabel("📷", self.avatar_container)
        self.cam_overlay.setFixedSize(22, 22)
        self.cam_overlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cam_overlay.setFont(QFont("Segoe UI Emoji", 10))
        self.cam_overlay.setStyleSheet("background: #333; border-radius: 11px; color: white;")
        self.cam_overlay.move(42, 42)

        av_row.addWidget(self.avatar_container)

        name_col = QVBoxLayout()
        name_col.setSpacing(2)
        self.name_lbl = QLabel(self.display_name)
        self.name_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.name_lbl.setStyleSheet(f"color: {FG_TEXT}; background: transparent;")
        self.name_lbl.setWordWrap(True)

        self.email_lbl = QLabel(self.username)
        self.email_lbl.setFont(QFont("Segoe UI", 8))
        self.email_lbl.setStyleSheet(f"color: {FG_DIM}; background: transparent;")
        self.email_lbl.setWordWrap(True)

        # Online status dot
        self.status_dot = QLabel("🟢 Online")
        self.status_dot.setFont(QFont("Segoe UI", 8))
        self.status_dot.setStyleSheet(f"color: {ACCENT_GREEN}; background: transparent;")

        # Edit name button
        edit_btn = QPushButton("✏")
        edit_btn.setFixedSize(22, 22)
        edit_btn.setFont(QFont("Segoe UI Emoji", 9))
        edit_btn.setToolTip("Đổi tên hiển thị")
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {FG_DIM}; }} QPushButton:hover {{ color: {ACCENT_PURPLE}; }}")
        edit_btn.clicked.connect(self.edit_display_name)

        # Edit profile button
        profile_btn = QPushButton("⚙")
        profile_btn.setFixedSize(22, 22)
        profile_btn.setFont(QFont("Segoe UI Emoji", 9))
        profile_btn.setToolTip("Chỉnh sửa hồ sơ")
        profile_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        profile_btn.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {FG_DIM}; }} QPushButton:hover {{ color: {ACCENT_PURPLE}; }}")
        profile_btn.clicked.connect(self.open_edit_profile_dialog)

        name_row = QHBoxLayout()
        name_row.setSpacing(4)
        name_row.addWidget(self.name_lbl)
        name_row.addWidget(edit_btn)
        name_row.addWidget(profile_btn)
        name_row.addStretch()

        name_col.addLayout(name_row)
        name_col.addWidget(self.email_lbl)
        name_col.addWidget(self.status_dot)
        av_row.addLayout(name_col)
        av_row.addStretch()
        hl.addLayout(av_row)
        root.addWidget(header)

        root.addStretch()

    # ── Avatar ────────────────────────────────────────────────────────────
    def _load_avatar(self):
        avatar_b64 = self.current_profile.get("avatar_b64")
        circle = pixmap_from_avatar_b64(avatar_b64, 64)
        if circle:
            self.avatar_lbl.setPixmap(circle)
            self.avatar_lbl.setStyleSheet("border-radius: 32px;")
            self.avatar_lbl.setText("")
            return

        if AVATAR_PATH.exists():
            px = QPixmap(str(AVATAR_PATH))
            if not px.isNull():
                self._apply_avatar(px)
                avatar_b64 = self.get_avatar_b64()
                if avatar_b64:
                    self.current_profile["avatar_b64"] = avatar_b64
                    try:
                        save_user_profile(self.username, {"avatar_b64": avatar_b64})
                    except Exception:
                        pass

    def _apply_avatar(self, pixmap: QPixmap):
        self.avatar_pixmap = pixmap
        circle = make_circle_pixmap(pixmap, 64)
        self.avatar_lbl.setPixmap(circle)
        self.avatar_lbl.setStyleSheet("border-radius: 32px;")
        self.avatar_lbl.setText("")

    def change_avatar(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn ảnh đại diện", "",
            "Ảnh (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if not path:
            return
        px = QPixmap(path)
        if px.isNull():
            show_warning(self, "Lỗi", "Không thể đọc file ảnh!")
            return
        with open(path, "rb") as f:
            avatar_b64 = base64.b64encode(f.read()).decode("utf-8")
        self.current_profile["avatar_b64"] = avatar_b64
        self._apply_avatar(px)
        self.profile_changed.emit({"avatar_b64": avatar_b64})
        try:
            save_user_profile(self.username, {"avatar_b64": avatar_b64})
        except Exception:
            pass

    def get_avatar_b64(self) -> str | None:
        """Trả về base64 của avatar đang dùng để gửi lên server."""
        avatar_b64 = self.current_profile.get("avatar_b64")
        if avatar_b64:
            return avatar_b64
        if AVATAR_PATH.exists():
            with open(AVATAR_PATH, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        return None

    def set_remote_avatar(self, b64_data: str):
        """Nhận avatar từ server (người khác gửi) và hiển thị."""
        try:
            self.current_profile["avatar_b64"] = b64_data
            circle = pixmap_from_avatar_b64(b64_data, 64)
            if circle:
                self.avatar_lbl.setPixmap(circle)
                self.avatar_lbl.setStyleSheet("border-radius: 32px;")
                self.avatar_lbl.setText("")
        except Exception:
            pass

    # ── Display name ─────────────────────────────────────────────────────
    def edit_display_name(self):
        dlg = EditDisplayNameDialog(self.display_name, self)
        dlg.name_changed.connect(self._on_name_changed)
        dlg.exec()

    def _on_name_changed(self, name: str):
        self.display_name = name
        self.name_lbl.setText(name)

    def open_edit_profile_dialog(self):
        """Open comprehensive profile edit dialog."""
        dlg = EditProfileDialog(self.display_name, self.username, self)
        dlg.profile_changed.connect(self._on_profile_changed)
        dlg.exec()

    def _on_profile_changed(self, changes: dict):
        """Handle profile changes from edit dialog."""
        # Update display name if changed
        if "display_name" in changes:
            self.display_name = changes["display_name"]
            self.name_lbl.setText(self.display_name)

        # Emit signal for main app to handle (save to Firebase, etc.)
        self.profile_changed.emit(changes)

    def set_online_users(self, users: list[str]):
        self.online_users = [u for u in users if u != self.username]

        show_status = self.settings.get("show_online_status", True)
        self.status_dot.setVisible(show_status)

    def apply_settings(self, settings: dict):
        self.settings.update(settings)
        show_status = self.settings.get("show_online_status", True)
        self.status_dot.setVisible(show_status)

    # ── Utility ───────────────────────────────────────────────────────────
    def get_display_name(self) -> str:
        return self.display_name

    def get_settings(self) -> dict:
        return self.settings


# ────────────────────────────────────────────────────────────────────────────
#  Settings helpers (đọc / ghi file JSON)
# ────────────────────────────────────────────────────────────────────────────
def _load_settings() -> dict:
    defaults = {
        "sound_notification":   True,
        "notify_private":       True,
        "notify_room":          False,
        "show_online_status":   True,
        "confirm_exit":         True,
        "chat_aliases":         {},
        "chat_themes":          {},
        "blocked_users":        [],
    }
    if SETTINGS_PATH.exists():
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            defaults.update(loaded)
        except Exception:
            pass
    return defaults


def _write_settings(settings: dict):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
