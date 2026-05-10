"""
Custom styled dialogs for the chat application.
All dialogs follow dark theme with purple accent.
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, 
    QLabel, QFrame, QMessageBox
)
from PyQt6.QtGui import QFont, QIcon, QColor, QPixmap
from PyQt6.QtCore import Qt, QSize, QTimer
import sys


class StyledDialog(QDialog):
    """Base class for styled dialogs."""
    
    DARK_BG = "#1c1c1c"
    DARKER_BG = "#252526"
    ACCENT_COLOR = "#A200FF"
    TEXT_COLOR = "#FFFFFF"
    SECONDARY_TEXT = "#B0B0B0"
    
    def __init__(self, parent=None, title="", icon_type="info"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.icon_type = icon_type
        self._setup_style()
        
    def _setup_style(self):
        """Setup dialog styling."""
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {self.DARK_BG};
                border: 1px solid {self.DARKER_BG};
            }}
            QLabel {{
                color: {self.TEXT_COLOR};
                background-color: transparent;
            }}
            QPushButton {{
                background-color: {self.ACCENT_COLOR};
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
                min-height: 36px;
                min-width: 80px;
            }}
            QPushButton:hover {{
                background-color: #C200FF;
            }}
            QPushButton:pressed {{
                background-color: #8B00E8;
            }}
            QPushButton#secondary {{
                background-color: {self.DARKER_BG};
                color: {self.TEXT_COLOR};
                border: 1px solid {self.ACCENT_COLOR};
            }}
            QPushButton#secondary:hover {{
                background-color: {self.ACCENT_COLOR};
                color: white;
            }}
        """)


class StyledMessageBox(StyledDialog):
    """Styled information/warning/error dialog."""
    
    INFO = 0
    WARNING = 1
    CRITICAL = 2
    
    def __init__(self, parent=None, title="", message="", dialog_type=0):
        super().__init__(parent, title, dialog_type)
        self.dialog_type = dialog_type
        self.result_value = QMessageBox.StandardButton.Ok
        
        self._setup_ui(message)
        
    def _setup_ui(self, message):
        """Setup UI elements."""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Icon and title area
        title_layout = QHBoxLayout()
        title_layout.setSpacing(12)
        
        # Icon
        icon_label = QLabel()
        icon_label.setFixedSize(40, 40)
        if self.dialog_type == self.INFO:
            icon_label.setStyleSheet("""
                QLabel {
                    background-color: #0066FF;
                    border-radius: 20px;
                    color: white;
                    font-weight: bold;
                    font-size: 20px;
                }
            """)
            icon_label.setText("ℹ")
        elif self.dialog_type == self.WARNING:
            icon_label.setStyleSheet("""
                QLabel {
                    background-color: #FF9800;
                    border-radius: 20px;
                    color: white;
                    font-weight: bold;
                    font-size: 20px;
                }
            """)
            icon_label.setText("⚠")
        else:  # CRITICAL
            icon_label.setStyleSheet("""
                QLabel {
                    background-color: #FF3B3B;
                    border-radius: 20px;
                    color: white;
                    font-weight: bold;
                    font-size: 20px;
                }
            """)
            icon_label.setText("✕")
        
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_layout.addWidget(icon_label)
        
        # Title and message
        text_layout = QVBoxLayout()
        title_label = QLabel(self.windowTitle())
        title_label.setFont(QFont("Arial", 13, QFont.Weight.Bold))
        title_label.setStyleSheet(f"color: {self.TEXT_COLOR};")
        text_layout.addWidget(title_label)
        
        message_label = QLabel(message)
        message_label.setFont(QFont("Arial", 11))
        message_label.setStyleSheet(f"color: {self.SECONDARY_TEXT};")
        message_label.setWordWrap(True)
        text_layout.addWidget(message_label)
        
        title_layout.addLayout(text_layout, 1)
        layout.addLayout(title_layout)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        ok_btn = QPushButton("OK")
        ok_btn.clicked.connect(self.accept)
        ok_btn.setMinimumWidth(100)
        button_layout.addWidget(ok_btn)
        
        layout.addLayout(button_layout)
        
        self.setMinimumWidth(350)
        self.setMaximumWidth(500)
        self.setMinimumHeight(150)


class StyledQuestionBox(StyledDialog):
    """Styled yes/no confirmation dialog."""
    
    def __init__(self, parent=None, title="", message="", yes_text="Yes", no_text="No"):
        super().__init__(parent, title, "question")
        self.result_value = QMessageBox.StandardButton.No
        self.yes_text = yes_text
        self.no_text = no_text
        
        self._setup_ui(message)
        
    def _setup_ui(self, message):
        """Setup UI elements."""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Icon and title area
        title_layout = QHBoxLayout()
        title_layout.setSpacing(12)
        
        # Icon
        icon_label = QLabel()
        icon_label.setFixedSize(40, 40)
        icon_label.setStyleSheet("""
            QLabel {
                background-color: #A200FF;
                border-radius: 20px;
                color: white;
                font-weight: bold;
                font-size: 20px;
            }
        """)
        icon_label.setText("?")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_layout.addWidget(icon_label)
        
        # Title and message
        text_layout = QVBoxLayout()
        title_label = QLabel(self.windowTitle())
        title_label.setFont(QFont("Arial", 13, QFont.Weight.Bold))
        title_label.setStyleSheet(f"color: {self.TEXT_COLOR};")
        text_layout.addWidget(title_label)
        
        message_label = QLabel(message)
        message_label.setFont(QFont("Arial", 11))
        message_label.setStyleSheet(f"color: {self.SECONDARY_TEXT};")
        message_label.setWordWrap(True)
        text_layout.addWidget(message_label)
        
        title_layout.addLayout(text_layout, 1)
        layout.addLayout(title_layout)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        no_btn = QPushButton(self.no_text)
        no_btn.setObjectName("secondary")
        no_btn.clicked.connect(self.reject)
        no_btn.setMinimumWidth(80)
        button_layout.addWidget(no_btn)
        
        yes_btn = QPushButton(self.yes_text)
        yes_btn.clicked.connect(self.accept)
        yes_btn.setMinimumWidth(80)
        button_layout.addWidget(yes_btn)
        
        layout.addLayout(button_layout)
        
        self.setMinimumWidth(380)
        self.setMaximumWidth(500)
        self.setMinimumHeight(180)


class IncomingCallDialog(StyledDialog):
    """Styled incoming call notification dialog."""
    
    def __init__(self, parent=None, caller_name="", call_type="video"):
        super().__init__(parent, "Cuộc gọi đến", "call")
        self.caller_name = caller_name
        self.call_type = call_type
        self.accepted = False
        
        self._setup_ui()
        
    def _setup_ui(self):
        """Setup UI elements."""
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)
        
        # Icon and caller info
        info_layout = QHBoxLayout()
        info_layout.setSpacing(16)
        
        # Call icon
        icon_label = QLabel()
        icon_label.setFixedSize(60, 60)
        icon_label.setStyleSheet("""
            QLabel {
                background-color: #A200FF;
                border-radius: 30px;
                color: white;
                font-weight: bold;
                font-size: 28px;
            }
        """)
        if self.call_type.lower() == "video":
            icon_label.setText("📹")
        else:
            icon_label.setText("☎")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(icon_label)
        
        # Caller info
        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)
        
        caller_label = QLabel(self.caller_name)
        caller_label.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        caller_label.setStyleSheet(f"color: {self.TEXT_COLOR};")
        text_layout.addWidget(caller_label)
        
        type_label = QLabel(f"Cuộc gọi {self.call_type}")
        type_label.setFont(QFont("Arial", 11))
        type_label.setStyleSheet(f"color: {self.SECONDARY_TEXT};")
        text_layout.addWidget(type_label)
        
        info_layout.addLayout(text_layout, 1)
        layout.addLayout(info_layout)
        
        # Status label
        status_label = QLabel("Đang chờ trả lời...")
        status_label.setFont(QFont("Arial", 10))
        status_label.setStyleSheet(f"color: {self.SECONDARY_TEXT};")
        status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(status_label)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        decline_btn = QPushButton("Từ chối")
        decline_btn.setObjectName("secondary")
        decline_btn.clicked.connect(self.reject)
        decline_btn.setMinimumWidth(100)
        button_layout.addWidget(decline_btn)
        
        accept_btn = QPushButton("Chấp nhận")
        accept_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #00AA00;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
                min-height: 36px;
                min-width: 100px;
            }}
            QPushButton:hover {{
                background-color: #00CC00;
            }}
            QPushButton:pressed {{
                background-color: #008800;
            }}
        """)
        accept_btn.clicked.connect(self.accept)
        button_layout.addWidget(accept_btn)
        
        layout.addLayout(button_layout)
        
        self.setMinimumWidth(380)
        self.setMaximumWidth(500)
        self.setMinimumHeight(220)


class ExitConfirmDialog(StyledDialog):
    """Styled exit confirmation dialog."""
    
    def __init__(self, parent=None):
        super().__init__(parent, "Xác nhận thoát", "warning")
        self._setup_ui()
        
    def _setup_ui(self):
        """Setup UI elements."""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Icon and text
        title_layout = QHBoxLayout()
        title_layout.setSpacing(12)
        
        # Icon
        icon_label = QLabel()
        icon_label.setFixedSize(40, 40)
        icon_label.setStyleSheet("""
            QLabel {
                background-color: #FF9800;
                border-radius: 20px;
                color: white;
                font-weight: bold;
                font-size: 22px;
            }
        """)
        icon_label.setText("⚠")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_layout.addWidget(icon_label)
        
        # Message
        text_layout = QVBoxLayout()
        msg_label = QLabel("Bạn có chắc muốn thoát?")
        msg_label.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        msg_label.setStyleSheet(f"color: {self.TEXT_COLOR};")
        text_layout.addWidget(msg_label)
        
        subtitle_label = QLabel("Ứng dụng sẽ đóng lại")
        subtitle_label.setFont(QFont("Arial", 10))
        subtitle_label.setStyleSheet(f"color: {self.SECONDARY_TEXT};")
        text_layout.addWidget(subtitle_label)
        
        title_layout.addLayout(text_layout, 1)
        layout.addLayout(title_layout)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        cancel_btn = QPushButton("Hủy")
        cancel_btn.setObjectName("secondary")
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setMinimumWidth(80)
        button_layout.addWidget(cancel_btn)
        
        exit_btn = QPushButton("Thoát")
        exit_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #FF3B3B;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
                min-height: 36px;
                min-width: 80px;
            }}
            QPushButton:hover {{
                background-color: #FF5555;
            }}
            QPushButton:pressed {{
                background-color: #DD0000;
            }}
        """)
        exit_btn.clicked.connect(self.accept)
        button_layout.addWidget(exit_btn)
        
        layout.addLayout(button_layout)
        
        self.setMinimumWidth(350)
        self.setMaximumWidth(450)
        self.setMinimumHeight(170)


class ProfileUpdateDialog(StyledDialog):
    """Styled profile update notification."""
    
    def __init__(self, parent=None, message="Hồ sơ đã được cập nhật!"):
        super().__init__(parent, "Thành công", "success")
        self.message = message
        self._setup_ui()
        
        # Auto close after 2.5 seconds
        self.timer = QTimer()
        self.timer.timeout.connect(self.accept)
        
    def _setup_ui(self):
        """Setup UI elements."""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Icon and message
        content_layout = QHBoxLayout()
        content_layout.setSpacing(12)
        
        # Success icon
        icon_label = QLabel()
        icon_label.setFixedSize(40, 40)
        icon_label.setStyleSheet("""
            QLabel {
                background-color: #00AA00;
                border-radius: 20px;
                color: white;
                font-weight: bold;
                font-size: 20px;
            }
        """)
        icon_label.setText("✓")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content_layout.addWidget(icon_label)
        
        # Message
        msg_label = QLabel(self.message)
        msg_label.setFont(QFont("Arial", 12))
        msg_label.setStyleSheet(f"color: {self.TEXT_COLOR};")
        msg_label.setWordWrap(True)
        content_layout.addWidget(msg_label, 1)
        
        layout.addLayout(content_layout)
        
        # Close button
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        close_btn = QPushButton("Đóng")
        close_btn.clicked.connect(self.accept)
        close_btn.setMinimumWidth(80)
        button_layout.addWidget(close_btn)
        
        layout.addLayout(button_layout)
        
        self.setMinimumWidth(380)
        self.setMaximumWidth(500)
        self.setMinimumHeight(140)


# Convenience functions
def show_info(parent, title, message):
    """Show styled information dialog."""
    dlg = StyledMessageBox(parent, title, message, StyledMessageBox.INFO)
    dlg.exec()


def show_warning(parent, title, message):
    """Show styled warning dialog."""
    dlg = StyledMessageBox(parent, title, message, StyledMessageBox.WARNING)
    dlg.exec()


def show_critical(parent, title, message):
    """Show styled error dialog."""
    dlg = StyledMessageBox(parent, title, message, StyledMessageBox.CRITICAL)
    dlg.exec()


def show_question(parent, title, message, yes_text="Có", no_text="Không"):
    """Show styled question dialog. Returns True if Yes is clicked."""
    dlg = StyledQuestionBox(parent, title, message, yes_text, no_text)
    return dlg.exec() == QDialog.DialogCode.Accepted


def show_incoming_call(parent, caller_name, call_type="video"):
    """Show incoming call dialog. Returns True if accepted."""
    dlg = IncomingCallDialog(parent, caller_name, call_type)
    return dlg.exec() == QDialog.DialogCode.Accepted


def show_exit_confirm(parent):
    """Show exit confirmation dialog. Returns True if exit confirmed."""
    dlg = ExitConfirmDialog(parent)
    return dlg.exec() == QDialog.DialogCode.Accepted


def show_profile_update(parent, message="Hồ sơ đã được cập nhật!"):
    """Show profile update notification."""
    dlg = ProfileUpdateDialog(parent, message)
    dlg.exec()
