import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QTextEdit, QVBoxLayout, QWidget,
    QListWidget, QListWidgetItem
)
from custom_dialogs import show_warning

from chat_theme import BG_CHAT, BG_MAIN, BG_MSG, BG_MSG_ME, BG_SIDE, FG_DIM, FG_TEXT, ACCENT_PURPLE


class CreateRoomDialog(QDialog):
    def __init__(self, parent=None, online_users=None):
        super().__init__(parent)
        self.setWindowTitle("Tạo nhóm mới")
        self.setFixedSize(380, 480)
        self.setStyleSheet(f"background: {BG_MAIN}; color: {FG_TEXT}; font-family: 'Segoe UI';")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        title = QLabel("Tạo nhóm mới")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {ACCENT_PURPLE};")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Nhập tên nhóm...")
        self.name_input.setFixedHeight(40)
        self.name_input.setStyleSheet(f"background: {BG_MSG}; border: 1px solid #333; border-radius: 8px; padding: 0 12px; color: {FG_TEXT}; font-size: 11pt;")
        layout.addWidget(self.name_input)

        lbl = QLabel("Chọn thành viên tham gia:")
        lbl.setStyleSheet(f"color: {FG_DIM}; font-weight: bold; margin-top: 5px;")
        layout.addWidget(lbl)

        self.user_list = QListWidget()
        self.user_list.setStyleSheet(f"QListWidget {{ background: {BG_SIDE}; border: 1px solid #333; border-radius: 8px; outline: none; }} QListWidget::item {{ padding: 8px; border-bottom: 1px solid #2a2a2a; }} QListWidget::item:hover {{ background: #333; }}")

        online_users = online_users or []
        for user in online_users:
            item = QListWidgetItem(user)
            item.setData(Qt.ItemDataRole.UserRole, user)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.user_list.addItem(item)

        if not online_users:
            empty_item = QListWidgetItem("Không có người dùng nào đang online")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            empty_item.setForeground(Qt.GlobalColor.gray)
            self.user_list.addItem(empty_item)

        layout.addWidget(self.user_list)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        cancel_btn = QPushButton("Hủy")
        cancel_btn.setFixedHeight(38)
        cancel_btn.setStyleSheet("QPushButton { background: transparent; border: 1px solid #555; border-radius: 8px; font-weight: bold; } QPushButton:hover { background: #333; }")
        cancel_btn.clicked.connect(self.reject)

        create_btn = QPushButton("Tạo nhóm")
        create_btn.setFixedHeight(38)
        create_btn.setStyleSheet(f"QPushButton {{ background: {ACCENT_PURPLE}; color: white; border: none; border-radius: 8px; font-weight: bold; }} QPushButton:hover {{ background: #8e00e6; }}")
        create_btn.clicked.connect(self.check_and_accept)

        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(create_btn)
        layout.addLayout(btn_layout)

    def check_and_accept(self):
        if not self.name_input.text().strip():
            show_warning(self, "Lỗi", "Vui lòng nhập tên nhóm!")
            return
        self.accept()

    def get_data(self):
        name = self.name_input.text().strip()
        members = []
        for i in range(self.user_list.count()):
            item = self.user_list.item(i)
            if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                if item.checkState() == Qt.CheckState.Checked:
                    members.append(item.data(Qt.ItemDataRole.UserRole))
        return name, members


class ChatArea(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self._base_background = BG_CHAT
        self.setStyleSheet(f"QScrollArea {{ background: {BG_CHAT}; border: none; }}")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._container = QWidget()
        self._container.setStyleSheet(f"background: {BG_CHAT};")
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(0, 16, 0, 16)
        self._layout.setSpacing(4)
        self._layout.addStretch()
        self.setWidget(self._container)

        self._want_scroll_bottom = False
        self.verticalScrollBar().rangeChanged.connect(self._on_range_changed)
        self.verticalScrollBar().valueChanged.connect(self._on_scroll_value_changed)

    def set_chat_background(self, background_color: str):
        self._base_background = background_color
        self.setStyleSheet(f"QScrollArea {{ background: {background_color}; border: none; }}")
        self._container.setStyleSheet(f"background: {background_color};")

    def _on_range_changed(self, _min, _max):
        if self._want_scroll_bottom:
            self.verticalScrollBar().setValue(_max)

    def _on_scroll_value_changed(self, value):
        sb = self.verticalScrollBar()
        if value < sb.maximum() - 30:
            self._want_scroll_bottom = False

    def add_widget(self, widget):
        self._want_scroll_bottom = True
        self._layout.insertWidget(self._layout.count() - 1, widget)

    def add_widget_direct(self, widget):
        self._layout.insertWidget(self._layout.count() - 1, widget)

    def clear(self):
        self._want_scroll_bottom = False
        while self._layout.count() > 1:
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def scroll_to_bottom(self):
        self._want_scroll_bottom = True
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())


class EnterTextEdit(QTextEdit):
    enter_pressed = pyqtSignal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.enter_pressed.emit()
        else:
            super().keyPressEvent(event)
