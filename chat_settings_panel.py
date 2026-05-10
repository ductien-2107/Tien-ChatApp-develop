import base64

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFrame, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QScrollArea, QVBoxLayout, QWidget
)
from custom_dialogs import show_info, show_warning

from chat_theme import (
    ACCENT_BLUE, ACCENT_PURPLE, ACCENT_RED, BG_MAIN, BG_MSG, BG_SIDE,
    FG_DIM, FG_TEXT, CHAT_THEME_PRESETS,
)


class ChatSettingsPanel(QWidget):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(8)

        header = QLabel("⚙  Cài đặt cuộc trò chuyện")
        header.setStyleSheet(f"color: {ACCENT_PURPLE}; font-size: 12pt; font-weight: bold; background: transparent;")
        self.body_layout.addWidget(header)

        self.settings_context_label = QLabel("")
        self.settings_context_label.setStyleSheet(f"color: {FG_DIM}; font-size: 9pt; background: transparent;")
        self.body_layout.addWidget(self.settings_context_label)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(CHAT_THEME_PRESETS.keys()))
        self.theme_combo.setStyleSheet(
            f"QComboBox {{ background: {BG_SIDE}; color: {FG_TEXT}; border: 1px solid #444; border-radius: 8px; padding: 6px 10px; }} "
            f"QComboBox QAbstractItemView {{ background: {BG_MAIN}; color: {FG_TEXT}; selection-background-color: {ACCENT_PURPLE}; }}"
        )

        self.theme_section = self._section_card("Màu nền cuộc trò chuyện", "Đổi màu nền sẽ đồng bộ cho tất cả người đang xem cùng cuộc trò chuyện.")
        self.theme_section_layout = self.theme_section[1]
        self.theme_section_layout.addWidget(self.theme_combo)

        theme_btn_row = QHBoxLayout()
        theme_btn_row.setSpacing(8)
        self.apply_theme_btn = QPushButton("Áp dụng nền")
        self.apply_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_theme_btn.setStyleSheet(
            f"QPushButton {{ background: {ACCENT_BLUE}; color: white; border: none; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} "
            f"QPushButton:hover {{ background: #0b89d6; }}"
        )
        self.apply_theme_btn.clicked.connect(self.controller._save_theme_for_current_chat)

        self.reset_theme_btn = QPushButton("Đặt mặc định")
        self.reset_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_theme_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {FG_DIM}; border: 1px solid #555; border-radius: 8px; padding: 8px 12px; }} "
            f"QPushButton:hover {{ background: #333; }}"
        )
        self.reset_theme_btn.clicked.connect(self.controller._reset_theme_for_current_chat)

        theme_btn_row.addWidget(self.apply_theme_btn)
        theme_btn_row.addWidget(self.reset_theme_btn)
        self.theme_section_layout.addLayout(theme_btn_row)
        self.body_layout.addWidget(self.theme_section[0])

        search_card, search_lay = self._section_card("Tìm kiếm trong cuộc trò chuyện", "Tìm theo nội dung, tên file hoặc người gửi.")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Nhập từ khóa để tìm...")
        self.search_input.setFixedHeight(36)
        self.search_input.setStyleSheet(f"background: {BG_SIDE}; color: {FG_TEXT}; border: 1px solid #444; border-radius: 8px; padding: 0 10px;")
        self.search_input.returnPressed.connect(self.controller._search_current_chat)
        search_lay.addWidget(self.search_input)

        search_btn_row = QHBoxLayout()
        search_btn_row.setSpacing(8)
        self.search_btn = QPushButton("Tìm")
        self.search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_btn.setStyleSheet(
            f"QPushButton {{ background: {ACCENT_PURPLE}; color: white; border: none; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} "
            f"QPushButton:hover {{ background: #8e00e6; }}"
        )
        self.search_btn.clicked.connect(self.controller._search_current_chat)

        self.search_clear_btn = QPushButton("Xóa kết quả")
        self.search_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_clear_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {FG_DIM}; border: 1px solid #555; border-radius: 8px; padding: 8px 12px; }} "
            f"QPushButton:hover {{ background: #333; }}"
        )
        self.search_clear_btn.clicked.connect(lambda: self.controller.search_results.clear())
        search_btn_row.addWidget(self.search_btn)
        search_btn_row.addWidget(self.search_clear_btn)
        search_lay.addLayout(search_btn_row)

        self.search_results = QListWidget()
        self.search_results.setMaximumHeight(150)
        self.search_results.setStyleSheet(
            f"QListWidget {{ background: {BG_SIDE}; border: none; border-radius: 8px; outline: none; }} "
            f"QListWidget::item {{ padding: 6px 8px; border-radius: 6px; color: {FG_TEXT}; }} "
            f"QListWidget::item:hover {{ background: #333; }}"
        )
        self.search_results.itemDoubleClicked.connect(self.controller._on_search_result_activated)
        search_lay.addWidget(self.search_results)
        self.body_layout.addWidget(search_card)

        media_card, media_lay = self._section_card("File phương tiện đã gửi", "Ảnh hiển thị dạng xem trước, các file khác giữ kiểu danh sách hiện tại.")
        self.image_media_list = QListWidget()
        self.image_media_list.setMaximumHeight(170)
        self.image_media_list.setStyleSheet(
            f"QListWidget {{ background: {BG_SIDE}; border: none; border-radius: 8px; outline: none; }} "
            f"QListWidget::item {{ border: none; margin: 4px; padding: 0px; }} "
            f"QListWidget::item:hover {{ background: transparent; }}"
        )
        self.image_media_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.image_media_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.image_media_list.setWrapping(True)
        self.image_media_list.setFlow(QListWidget.Flow.LeftToRight)
        self.image_media_list.setSpacing(8)
        self.image_media_list.setIconSize(QSize(96, 96))
        self.image_media_list.itemClicked.connect(self._open_image_item)
        media_lay.addWidget(QLabel("Ảnh"))
        media_lay.addWidget(self.image_media_list)

        self.file_media_list = QListWidget()
        self.file_media_list.setMaximumHeight(170)
        self.file_media_list.setStyleSheet(
            f"QListWidget {{ background: {BG_SIDE}; border: none; border-radius: 8px; outline: none; }} "
            f"QListWidget::item {{ padding: 6px 8px; border-radius: 8px; color: {FG_TEXT}; }} "
            f"QListWidget::item:hover {{ background: #333; }}"
        )
        self.file_media_list.itemDoubleClicked.connect(self.controller._on_media_item_activated)
        media_lay.addWidget(QLabel("File khác"))
        media_lay.addWidget(self.file_media_list)
        self.body_layout.addWidget(media_card)

        notify_card, notify_lay = self._section_card("Thông báo & âm thanh", "Các tuỳ chọn hiển thị thông báo giống Messenger.")
        self.setting_checks = {}
        self.setting_checks["sound_notification"] = self._add_toggle(notify_lay, "Bật âm thanh thông báo", "sound_notification", True)
        self.setting_checks["notify_private"] = self._add_toggle(notify_lay, "Thông báo tin nhắn riêng", "notify_private", True)
        self.setting_checks["notify_room"] = self._add_toggle(notify_lay, "Thông báo phòng nhóm", "notify_room", False)
        self.setting_checks["show_online_status"] = self._add_toggle(notify_lay, "Hiện trạng thái online", "show_online_status", True)
        self.setting_checks["confirm_exit"] = self._add_toggle(notify_lay, "Xác nhận trước khi thoát", "confirm_exit", True)
        self.body_layout.addWidget(notify_card)

        privacy_card, privacy_lay = self._section_card("Quyền riêng tư", "Chặn hoặc xoá hội thoại đang mở.")
        self.block_btn = QPushButton("Chặn người này")
        self.block_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.block_btn.setStyleSheet(
            f"QPushButton {{ background: {ACCENT_RED}; color: white; border: none; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} "
            f"QPushButton:hover {{ background: #c0392b; }}"
        )
        self.block_btn.clicked.connect(self.controller._toggle_block_current_chat)
        privacy_lay.addWidget(self.block_btn)

        self.delete_chat_btn = QPushButton("Xóa đoạn chat")
        self.delete_chat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_chat_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {ACCENT_RED}; border: 1px solid {ACCENT_RED}; border-radius: 8px; padding: 8px 12px; font-weight: bold; }} "
            f"QPushButton:hover {{ background: #351318; }}"
        )
        self.delete_chat_btn.clicked.connect(self.controller._delete_current_chat_history)
        privacy_lay.addWidget(self.delete_chat_btn)
        self.body_layout.addWidget(privacy_card)

        self.settings_status = QLabel("")
        self.settings_status.setWordWrap(True)
        self.settings_status.setStyleSheet(f"color: {FG_DIM}; font-size: 8.5pt; background: transparent;")
        self.body_layout.addWidget(self.settings_status)

        self.controller.search_input = self.search_input
        self.controller.search_results = self.search_results
        self.controller.image_media_list = self.image_media_list
        self.controller.file_media_list = self.file_media_list
        self.controller.theme_combo = self.theme_combo
        self.controller.block_btn = self.block_btn
        self.controller.delete_chat_btn = self.delete_chat_btn
        self.controller.settings_status = self.settings_status
        self.controller.settings_context_label = self.settings_context_label
        self.controller.setting_checks = self.setting_checks

        self.body_layout.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        self.refresh_from_controller()

    def _section_card(self, title_text, subtitle_text=None):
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

    def _add_toggle(self, container, label_text, key, default=True):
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
        cb.setChecked(self.controller._settings_value(key, default))
        cb.setStyleSheet(
            f"QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 9px; border: 2px solid #555; background: {BG_SIDE}; }} "
            f"QCheckBox::indicator:checked {{ background: {ACCENT_PURPLE}; border: 2px solid {ACCENT_PURPLE}; }}"
        )
        cb.stateChanged.connect(lambda state, k=key: self.controller._set_setting_value(k, bool(state)))
        rl.addWidget(cb)
        container.addWidget(row)
        return cb

    def _media_preview_widget(self, filename, sender, file_bytes):
        widget = QFrame()
        widget.setFixedSize(96, 96)
        widget.setStyleSheet("background: transparent; border: none;")
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        preview = QLabel()
        preview.setFixedSize(96, 96)
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap()
        pixmap.loadFromData(file_bytes)
        if not pixmap.isNull():
            preview.setPixmap(pixmap.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        preview.setStyleSheet("background: #111; border-radius: 10px; border: 1px solid #333;")
        layout.addWidget(preview)
        return widget

    def _open_image_item(self, item):
        msg = item.data(Qt.ItemDataRole.UserRole) or {}
        filedata = msg.get("filedata")
        filename = msg.get("filename", "image")
        if not filedata:
            return
        try:
            file_bytes = base64.b64decode(filedata)
        except Exception:
            return
        self._show_image_preview_dialog(filename, file_bytes)

    def _show_image_preview_dialog(self, filename, file_bytes):
        dlg = QDialog(self)
        dlg.setWindowTitle(filename)
        dlg.setMinimumSize(720, 560)
        dlg.setStyleSheet(f"background: {BG_MAIN}; color: {FG_TEXT};")

        root = QVBoxLayout(dlg)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        preview = QLabel()
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setStyleSheet(f"background: {BG_SIDE}; border: 1px solid #333; border-radius: 12px;")
        pixmap = QPixmap()
        pixmap.loadFromData(file_bytes)
        if not pixmap.isNull():
            max_w = 680
            max_h = 420
            preview.setPixmap(pixmap.scaled(max_w, max_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            preview.setText("Không thể hiển thị ảnh")
        root.addWidget(preview, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)

        download_btn = QPushButton("Tải xuống")
        download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        download_btn.setStyleSheet(
            f"QPushButton {{ background: {ACCENT_BLUE}; color: white; border: none; border-radius: 8px; padding: 8px 14px; font-weight: bold; }} "
            f"QPushButton:hover {{ background: #0b89d6; }}"
        )

        def do_download():
            save_path, _ = QFileDialog.getSaveFileName(self, "Lưu ảnh", filename)
            if not save_path:
                return
            try:
                with open(save_path, "wb") as file_handle:
                    file_handle.write(file_bytes)
                show_info(self, "Đã lưu", f"Đã lưu ảnh tại {save_path}")
            except Exception as exc:
                show_warning(self, "Lỗi", f"Không thể lưu ảnh: {exc}")

        download_btn.clicked.connect(do_download)

        close_btn = QPushButton("Đóng")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {FG_DIM}; border: 1px solid #555; border-radius: 8px; padding: 8px 14px; }} "
            f"QPushButton:hover {{ background: #333; }}"
        )
        close_btn.clicked.connect(dlg.accept)

        btn_row.addWidget(download_btn)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)

        dlg.exec()

    def refresh_from_controller(self):
        target = self.controller._current_chat_target()
        if not target:
            self.settings_context_label.setText("Chưa chọn cuộc trò chuyện.")
            return

        kind_text = "Tin nhắn riêng" if self.controller.private_chat_user else "Phòng chat"
        theme_name = self.controller._get_current_chat_theme()
        blocked = target in self.controller._blocked_users() if self.controller.private_chat_user else False
        blocked_by_other = self.controller._is_blocked_by_other() if self.controller.private_chat_user else False
        display_name = self.controller._get_chat_display_name(target)

        self.settings_context_label.setText(f"Đang chỉnh: {display_name} • {kind_text}")
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentText(theme_name if theme_name in CHAT_THEME_PRESETS else "Midnight")
        self.theme_combo.blockSignals(False)
        self.block_btn.setVisible(self.controller.private_chat_user is not None and not blocked_by_other)
        self.block_btn.setEnabled(not blocked_by_other)
        self.block_btn.setText("Bỏ chặn" if blocked else "Chặn người này")
        self.delete_chat_btn.setEnabled(bool(target))
        if blocked_by_other:
            self.settings_status.setText(f"Bạn đã bị {self.controller.private_chat_user} chặn.")
        else:
            self.settings_status.setText("")

        history = self.controller._current_history()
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
                    item.setSizeHint(QSize(104, 104))
                    item.setData(Qt.ItemDataRole.UserRole, msg)
                    self.image_media_list.addItem(item)
                    self.image_media_list.setItemWidget(item, self._media_preview_widget(filename, sender, file_bytes))
                else:
                    item = QListWidgetItem(f"📎 {filename} • {sender} {filetype}")
                    item.setData(Qt.ItemDataRole.UserRole, msg)
                    self.file_media_list.addItem(item)
