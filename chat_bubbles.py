import os
import tempfile

import cv2
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap, QFont
from PyQt6.QtWidgets import QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QPushButton

from chat_theme import BG_MSG, BG_MSG_ME, FG_DIM
from user_profile import pixmap_from_avatar_b64


class MessageBubble(QFrame):
    def __init__(self, sender, message, timestamp, is_me=False, is_private=False, is_system=False, avatar_b64=None, parent=None):
        super().__init__(parent)
        self.sender = sender
        self.is_me = is_me
        self.avatar_b64 = avatar_b64
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QFrame { background: transparent; border: none; }")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 2, 12, 2)
        layout.setSpacing(8)

        if is_system:
            lbl = QLabel(f"⚙  {message}")
            lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; background: transparent;")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setWordWrap(True)
            layout.addWidget(lbl)
            return

        if not is_me:
            self.avatar = QLabel()
            self.avatar.setFixedSize(32, 32)
            self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._apply_avatar()
            layout.addWidget(self.avatar)
            layout.setAlignment(self.avatar, Qt.AlignmentFlag.AlignBottom)

        bubble = QFrame()
        bubble.setMaximumWidth(480)
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(14, 8, 14, 8)
        bl.setSpacing(2)

        if is_me:
            bg, tc = BG_MSG_ME, "#FFFFFF"
        elif is_private:
            bg, tc = "#4a148c", "#FFFFFF"
        else:
            bg, tc = BG_MSG, "#e0e0e0"

        bubble.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bubble.setStyleSheet(f"QFrame {{ background-color: {bg}; border-radius: 18px; }}")

        if not is_me:
            sl = QLabel(sender)
            sl.setStyleSheet(f"color: {FG_DIM}; font-weight: normal; font-size: 8pt; background: transparent; padding-left: 2px;")
            bl.addWidget(sl)

        ml = QLabel(message)
        ml.setWordWrap(True)
        ml.setStyleSheet(f"color: {tc}; background: transparent; font-size: 10pt;")
        ml.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        bl.addWidget(ml)

        tl = QLabel(timestamp)
        tl.setStyleSheet(f"color: {'rgba(255,255,255,0.6)' if is_me else FG_DIM}; font-size: 7pt; background: transparent;")
        tl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        bl.addWidget(tl)

        if is_me:
            layout.addStretch()
            layout.addWidget(bubble)
        else:
            layout.addWidget(bubble)
            layout.addStretch()

    def _apply_avatar(self):
        if not hasattr(self, "avatar"):
            return
        circle = pixmap_from_avatar_b64(self.avatar_b64, 32)
        if circle:
            self.avatar.setPixmap(circle)
            self.avatar.setText("")
            self.avatar.setStyleSheet("background: transparent; border-radius: 16px;")
        else:
            self.avatar.setPixmap(QPixmap())
            self.avatar.setText("🐱")
            self.avatar.setStyleSheet("background-color: #333333; border-radius: 16px; font-size: 16pt;")

    def set_avatar_b64(self, avatar_b64):
        self.avatar_b64 = avatar_b64
        self._apply_avatar()


class BlockedNoticeBubble(QFrame):
    def __init__(self, display_name, title, subtitle, on_unblock=None, on_help=None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QFrame { background: transparent; border: none; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 28, 18, 28)
        outer.setSpacing(10)
        outer.addStretch(1)

        card_row = QHBoxLayout()
        card_row.addStretch(1)

        card = QFrame()
        card.setMaximumWidth(560)
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setStyleSheet(
            "QFrame { background-color: #2b2b2b; border: 1px solid #3d3d3d; border-radius: 18px; }"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(12)

        icon = QLabel("🔒")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet("background: transparent; font-size: 28pt;")
        card_layout.addWidget(icon)

        title_lbl = QLabel(title.format(name=display_name))
        title_lbl.setWordWrap(True)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet("color: #f0f0f0; font-size: 11.5pt; font-weight: bold; background: transparent;")
        card_layout.addWidget(title_lbl)

        subtitle_lbl = QLabel(subtitle)
        subtitle_lbl.setWordWrap(True)
        subtitle_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_lbl.setStyleSheet("color: #b4b4b4; font-size: 9.5pt; background: transparent;")
        card_layout.addWidget(subtitle_lbl)

        button_row = QVBoxLayout()
        button_row.setSpacing(8)

        if on_unblock:
            unblock_btn = QPushButton("Bỏ chặn")
            unblock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            unblock_btn.setFixedHeight(42)
            unblock_btn.setStyleSheet(
                "QPushButton { background: #4a4a4a; color: white; border: none; border-radius: 12px; font-weight: bold; } "
                "QPushButton:hover { background: #5a5a5a; }"
            )
            unblock_btn.clicked.connect(on_unblock)
            button_row.addWidget(unblock_btn)

        if on_help:
            help_btn = QPushButton("Có gì đó không ổn")
            help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            help_btn.setFixedHeight(42)
            help_btn.setStyleSheet(
                "QPushButton { background: #4a4a4a; color: white; border: none; border-radius: 12px; font-weight: bold; } "
                "QPushButton:hover { background: #5a5a5a; }"
            )
            help_btn.clicked.connect(on_help)
            button_row.addWidget(help_btn)

        card_layout.addLayout(button_row)
        card_row.addWidget(card)
        card_row.addStretch(1)
        outer.addLayout(card_row)
        outer.addStretch(2)


class FileBubble(QFrame):
    def __init__(self, sender, filename, file_bytes, is_voice, timestamp, is_me=False, avatar_b64=None, on_play=None, on_download=None, parent=None):
        super().__init__(parent)
        self.sender = sender
        self.is_me = is_me
        self.avatar_b64 = avatar_b64
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QFrame { background: transparent; border: none; }")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 2, 12, 2)
        outer.setSpacing(8)

        if not is_me:
            self.avatar = QLabel()
            self.avatar.setFixedSize(32, 32)
            self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._apply_avatar()
            outer.addWidget(self.avatar)
            outer.setAlignment(self.avatar, Qt.AlignmentFlag.AlignBottom)

        bubble = QFrame()
        bubble.setMaximumWidth(500)
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(14, 10, 14, 10)
        bl.setSpacing(6)

        bg = BG_MSG_ME if is_me else BG_MSG
        tc = "#FFFFFF" if is_me else "#e0e0e0"
        bubble.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bubble.setStyleSheet(f"QFrame {{ background-color: {bg}; border-radius: 18px; }}")

        if not is_me:
            sl = QLabel(sender)
            sl.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt; background: transparent;")
            bl.addWidget(sl)

        filetype = os.path.splitext(filename)[1].lower()
        is_image = filetype in ['.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp']
        is_video = filetype in ['.mp4', '.avi', '.mov', '.mkv']

        self._full_pixmap = None

        if is_image:
            self._full_pixmap = QPixmap()
            self._full_pixmap.loadFromData(file_bytes)
        elif is_video:
            try:
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=filetype)
                tmp.write(file_bytes)
                tmp.close()
                cap = cv2.VideoCapture(tmp.name)
                ret, frame = cap.read()
                cap.release()
                os.remove(tmp.name)
                if ret:
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    h, w, ch = frame.shape
                    qimg = QImage(frame.tobytes(), w, h, ch * w, QImage.Format.Format_RGB888).copy()
                    self._full_pixmap = QPixmap.fromImage(qimg)
            except Exception:
                pass

        if is_voice:
            il = QLabel("🎤  Tin nhắn thoại")
            il.setStyleSheet(f"color: {tc}; background: transparent; font-size: 10pt;")
            bl.addWidget(il)
        elif self._full_pixmap and not self._full_pixmap.isNull():
            display_pixmap = self._full_pixmap
            if display_pixmap.width() > 350 or display_pixmap.height() > 350:
                display_pixmap = display_pixmap.scaled(350, 350, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

            il = QLabel()
            il.setPixmap(display_pixmap)
            il.setStyleSheet("background: transparent; border-radius: 8px;")
            il.setCursor(Qt.CursorShape.PointingHandCursor)
            il.mousePressEvent = lambda e, f=filename, v=is_video: self.show_image_popup(f, v)
            bl.addWidget(il)

            if is_video:
                vl = QLabel(f"🎬 {filename}")
                vl.setStyleSheet(f"color: {tc}; background: transparent; font-size: 9pt; font-weight: bold;")
                bl.addWidget(vl)
        else:
            il = QLabel(f"📎  {filename}")
            il.setWordWrap(True)
            il.setStyleSheet(f"color: {tc}; background: transparent; font-size: 10pt;")
            bl.addWidget(il)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        if is_voice and on_play:
            pb = QPushButton("▶ Play")
            pb.setFixedHeight(30)
            pb.setStyleSheet("QPushButton { background: rgba(255,255,255,0.1); color: white; border-radius: 15px; padding: 0 12px; } QPushButton:hover { background: rgba(255,255,255,0.2); }")
            pb.clicked.connect(lambda: on_play(file_bytes))
            btn_row.addWidget(pb)

        if on_download:
            db = QPushButton("⬇ Tải xuống")
            db.setFixedHeight(30)
            db.setStyleSheet("QPushButton { background: rgba(255,255,255,0.1); color: white; border-radius: 15px; padding: 0 12px; } QPushButton:hover { background: rgba(255,255,255,0.2); }")
            db.clicked.connect(lambda: on_download(filename, file_bytes))
            btn_row.addWidget(db)

        btn_row.addStretch()
        bl.addLayout(btn_row)

        tl = QLabel(timestamp)
        tl.setStyleSheet(f"color: {'rgba(255,255,255,0.6)' if is_me else FG_DIM}; font-size: 7pt; background: transparent;")
        tl.setAlignment(Qt.AlignmentFlag.AlignRight)
        bl.addWidget(tl)

        if is_me:
            outer.addStretch()
            outer.addWidget(bubble)
        else:
            outer.addWidget(bubble)
            outer.addStretch()

    def _apply_avatar(self):
        if not hasattr(self, "avatar"):
            return
        circle = pixmap_from_avatar_b64(self.avatar_b64, 32)
        if circle:
            self.avatar.setPixmap(circle)
            self.avatar.setText("")
            self.avatar.setStyleSheet("background: transparent; border-radius: 16px;")
        else:
            self.avatar.setPixmap(QPixmap())
            self.avatar.setText("🐱")
            self.avatar.setStyleSheet("background-color: #333333; border-radius: 16px; font-size: 16pt;")

    def set_avatar_b64(self, avatar_b64):
        self.avatar_b64 = avatar_b64
        self._apply_avatar()

    def show_image_popup(self, filename, is_video):
        if not self._full_pixmap:
            return
        dlg = QDialog(self.window())
        dlg.setWindowTitle(filename)
        dlg.setStyleSheet("background: #1e1e1e; color: white;")
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(10, 10, 10, 10)

        lbl = QLabel()
        pixmap = self._full_pixmap

        screen = QApplication.primaryScreen().geometry()
        max_w, max_h = screen.width() * 0.8, screen.height() * 0.8
        if pixmap.width() > max_w or pixmap.height() > max_h:
            pixmap = pixmap.scaled(int(max_w), int(max_h), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

        lbl.setPixmap(pixmap)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl)

        if is_video:
            info = QLabel("Vui lòng ấn 'Tải xuống' ở ngoài đoạn chat để mở file Video.")
            info.setAlignment(Qt.AlignmentFlag.AlignCenter)
            info.setStyleSheet("color: #aaa; margin-top: 10px; font-size: 10pt; font-style: italic;")
            layout.addWidget(info)

        dlg.exec()
