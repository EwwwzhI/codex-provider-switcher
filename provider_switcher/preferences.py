"""User preferences for the desktop app. Changes take effect as they are made."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QSettings
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QVBoxLayout

from . import APP_NAME, __version__
from .widgets import Switch, button, label


def login_settings():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    startup = QSettings(r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run",
                        QSettings.Format.NativeFormat)
    startup.setFallbacksEnabled(False)
    return startup


def set_login_enabled(startup, enabled):
    """Change only the current user's entry for this executable."""
    command = f'"{sys.executable}"'
    if startup.value(APP_NAME, "") not in ("", command):
        raise OSError("同名启动项指向其他程序，请先在 Windows 中检查。")
    if enabled:
        startup.setValue(APP_NAME, command)
    else:
        startup.remove(APP_NAME)
    startup.sync()
    if startup.status() != QSettings.Status.NoError or startup.value(APP_NAME, "") != (command if enabled else ""):
        raise OSError("无法更新启动项，请检查 Windows 权限。")


class Preferences(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("设置")
        self.setFixedWidth(388)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(12)

        def group():
            frame = QFrame()
            frame.setObjectName("card")
            outer.addWidget(frame)
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(16, 8, 16, 8)
            layout.setSpacing(4)
            return layout

        def option(layout, title, description=""):
            if layout.count():
                divider = QFrame()
                divider.setObjectName("rule")
                layout.addWidget(divider)
            row = QHBoxLayout()
            row.setContentsMargins(0, 6, 0, 6)
            text = QVBoxLayout()
            text.setSpacing(3)
            text.addWidget(label(title, "context"))
            if description:
                text.addWidget(label(description, "muted"))
            row.addLayout(text, 1)
            toggle = Switch("")
            toggle.setAccessibleName(title)
            toggle.setAccessibleDescription(description)
            toggle.setFixedWidth(40)
            row.addWidget(toggle)
            layout.addLayout(row)
            return toggle

        behavior = group()
        self.close_to_tray = option(behavior, "关闭时收起到托盘", "点击 × 后继续在后台运行")
        self.login = option(behavior, "开机自动启动", "登录 Windows 后自动运行")
        self.start_in_tray = option(behavior, "启动时收起到托盘", "启动后单击托盘图标打开主窗口")
        self.hide_missing = option(group(), "隐藏文件缺失的会话", "与会话列表中的“隐藏缺失”同步")
        self.notice = label("", "warning")
        self.notice.setWordWrap(True)
        self.notice.hide()
        outer.addWidget(self.notice)
        footer = QHBoxLayout()
        icon = label("")
        icon.setPixmap(window.windowIcon().pixmap(24, 24))
        footer.addWidget(icon)
        footer.addWidget(label(f"{APP_NAME}  v{__version__}", "muted"))
        footer.addStretch()
        done = button("完成", self.accept, True)
        done.setDefault(True)
        footer.addWidget(done)
        outer.addLayout(footer)

        for toggle, source in ((self.close_to_tray, window.close_to_tray),
                               (self.start_in_tray, window.start_in_tray),
                               (self.hide_missing, window.hide_missing)):
            toggle.setChecked(source.isChecked())
            toggle.toggled.connect(source.setChecked)
            source.toggled.connect(toggle.setChecked)
        self.login.clicked.connect(self.change_login)

    def prepare(self, tray_available):
        self.startup = login_settings()
        self.login.setEnabled(self.startup is not None)
        self.login.setChecked(self.startup is not None and
                              self.startup.value(APP_NAME, "") == f'"{sys.executable}"')
        self.close_to_tray.setEnabled(tray_available)
        self.start_in_tray.setEnabled(tray_available)
        self.update_notice()

    def update_notice(self, error=""):
        if not error and not self.start_in_tray.isEnabled():
            error = "系统托盘不可用，关闭窗口将直接退出。"
        if not error and self.startup is None:
            error = "开机自动启动仅适用于 Windows 打包版。"
        self.notice.setText(error)
        self.notice.setVisible(bool(error))
        self.adjustSize()

    def change_login(self, enabled):
        try:
            set_login_enabled(self.startup, enabled)
        except OSError as error:
            self.login.setChecked(not enabled)
            self.update_notice(str(error))
        else:
            self.update_notice()
