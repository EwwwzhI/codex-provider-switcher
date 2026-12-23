from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QEvent, QFileSystemWatcher, QSize, Qt, QThread, QTimer, QSettings, QSignalBlocker, QUrl
from PySide6.QtGui import (
    QAction, QColor, QFont, QIcon, QShortcut, QKeySequence, QDesktopServices,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QFrame, QFormLayout, QMessageBox, QDialog,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QFileDialog,
    QProgressBar, QScrollArea, QSizePolicy, QLayout, QMenu, QSystemTrayIcon,
)

from . import APP_NAME, core, processes
from .exit_dialog import ExitDialog
from .instance import activate_existing, single_instance
from .preferences import Preferences
from .sidebar import populate_tree, search_key, timestamp
from .widgets import (
    CANVAS_TOP, ROLE, STYLE, Combo, ElidedLabel, PathDisplay, ProviderPicker, SelectAllBox, SessionTree, Switch,
    button, glyph, label,
)

MAX_WIDGET_SIZE = 16_777_215  # Qt's unrestricted widget dimension (QWIDGETSIZE_MAX).

# 复制到剪贴板的服务商配置模板，只写环境变量名，不包含任何密钥。
CONFIG_TEMPLATE = """\
[model_providers.my-provider]
name = "My Provider"
base_url = "https://api.example.com/v1"
env_key = "MY_PROVIDER_API_KEY"
wire_api = "responses"
"""


def rule():
    line = QFrame()
    line.setObjectName("rule")
    return line


def card():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(8)
    heading = QHBoxLayout()
    heading.setSpacing(6)
    layout.addLayout(heading)
    return frame, layout, heading


def card_title(heading, title, icon, color, tint):
    mark = label("")
    mark.setFixedSize(24, 24)
    mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
    mark.setStyleSheet(f"background: {tint}; border-radius: 7px;")
    mark.setPixmap(glyph(icon, color).pixmap(16, 16))
    heading.addWidget(mark)
    heading.addWidget(label(title, "section"))
    heading.addStretch()


def app_icon():
    # Use the same pre-sized images as the Windows executable, including at tray DPI.
    return QIcon(str(Path(__file__).with_name("assets") / "app-icon.ico"))


def configure_app(app):
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    font = QFont("Microsoft YaHei UI")
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.PreferQuality)
    app.setFont(font)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(app_icon())


def style_window_frame(window):
    """Tint the native Windows 11 frame without replacing its non-client controls."""
    if QApplication.platformName() != "windows" or sys.getwindowsversion().build < 22000:
        return
    import ctypes

    # DWM takes COLORREF values (0x00bbggrr). Unsupported attributes are ignored.
    set_attribute = ctypes.WinDLL("dwmapi.dll").DwmSetWindowAttribute
    set_attribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    hwnd = window.winId()
    colors = {
        34: "#c9d5e6",  # DWMWA_BORDER_COLOR
        35: CANVAS_TOP,  # DWMWA_CAPTION_COLOR
        36: "#24344f",  # DWMWA_TEXT_COLOR
    }
    for attribute, color in colors.items():
        r, g, b, _ = QColor(color).getRgb()
        value = ctypes.c_uint32(r | (g << 8) | (b << 16))
        set_attribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))


class Worker(QThread):
    def __init__(self, fn, parent):
        super().__init__(parent)
        self.fn = fn
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.fn()
        except Exception as e:
            self.error = str(e)


class DetailScroll(QScrollArea):
    """On tall windows, stop growing as soon as the wrapped fields fit."""

    def sizeHint(self):
        return self.widget().sizeHint() if self.widget() else super().sizeHint()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.LayoutRequest and obj is self.widget():
            self.updateGeometry()
        return super().eventFilter(obj, event)


class MainWindow(QMainWindow):
    def __init__(self, home=None, autoload=True, persist_settings=True):
        super().__init__()
        self.home = core.home_path(home)
        self.settings = QSettings("LocalTools", "CodexProviderSwitcher")
        self.persist_settings = persist_settings
        self.tray = None
        self.preferences = None
        self.close_to_tray = self.preference_action("关闭时收起到托盘", "closeToTray", True)
        self.start_in_tray = self.preference_action("启动时收起到托盘", "startInTray", False)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumSize(500, 560)
        self.resize(1000, min(680, self.screen().availableGeometry().height() - 64))
        self.worker = None
        self.data = {"threads": [], "projects": [], "providers": []}
        self.checked = set()
        self.filtered_ids = set()
        self.project_checks = {}
        self.folder_expansion = {}
        self.full_projects = set()
        self.active_scope = "all"
        self.last_session = {}
        self.search_text = {}
        self.filtering = False
        self.items = {}
        self.rows = {}
        self.configured_providers = set()
        self.pending_ops = []
        self.last_result = None
        self.undo_op_id = None
        self.build_ui()
        # 切换/恢复后的就近提示条定时收起。
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.setInterval(10000)
        self.toast_timer.timeout.connect(self.dismiss_toast)
        # config.toml 保存后自动重新读取服务商列表，无需手动按 F5。
        self.config_timer = QTimer(self)
        self.config_timer.setSingleShot(True)
        self.config_timer.setInterval(500)
        self.config_timer.timeout.connect(self.reload_providers)
        self.config_watcher = QFileSystemWatcher(self)
        self.config_watcher.fileChanged.connect(lambda _: self.config_timer.start())
        self.template_timer = QTimer(self)
        self.template_timer.setSingleShot(True)
        self.template_timer.timeout.connect(lambda: self.template_button.setText("复制配置模板"))
        QShortcut(QKeySequence("Ctrl+F"), self, self.focus_search)
        QShortcut(QKeySequence("F5"), self, self.refresh)
        copy_shortcut = QShortcut(QKeySequence("Ctrl+C"), self.tree, self.copy_id)
        copy_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        select_shortcut = QShortcut(QKeySequence("Ctrl+A"), self.tree, self.select_filtered)
        select_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        select_shortcut.setAutoRepeat(False)
        # Start the smaller layout at its designed size once, then remember user resizes.
        saved = self.settings.value("compactGeometry") if persist_settings else None
        if saved:
            self.restoreGeometry(saved)
        if autoload:
            QTimer.singleShot(0, self.refresh)

    def preference_action(self, title, key, default):
        action = QAction(title, self)
        action.setCheckable(True)
        action.setChecked(self.settings.value(key, default, type=bool) if self.persist_settings else default)
        action.toggled.connect(lambda checked: self.save_preference(key, checked))
        return action

    def save_preference(self, key, checked):
        if self.persist_settings:
            self.settings.setValue(key, checked)

    def show_preferences(self):
        if QApplication.activeModalWidget() is not None:
            activate_existing(self)
            return
        if self.isHidden() or self.isMinimized():
            self.restore_window()
        self.enable_tray()
        if self.preferences is None:
            self.preferences = Preferences(self)
        self.preferences.hide_missing.setEnabled(not self.worker)
        self.preferences.prepare(bool(self.tray and self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable()))
        self.preferences.show()
        style_window_frame(self.preferences)
        self.preferences.raise_()
        self.preferences.activateWindow()

    def enable_tray(self):
        if self.tray or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu(self)
        menu.setObjectName("trayMenu")
        show = menu.addAction("打开主窗口")
        show.triggered.connect(self.restore_window)
        menu.setDefaultAction(show)
        menu.addAction("设置…").triggered.connect(self.show_preferences)
        menu.addAction(self.close_to_tray)
        menu.addSeparator()
        quit_action = menu.addAction(f"退出 {APP_NAME}")
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.setAutoRepeat(False)
        quit_action.triggered.connect(self.quit_switcher)
        self.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.tray_activated)
        self.tray.messageClicked.connect(self.restore_window)
        self.tray.show()

    def tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restore_window()

    def restore_window(self):
        was_hidden = self.isHidden()
        activate_existing(self)
        if was_hidden:
            self.refresh()

    def quit_switcher(self):
        if QApplication.activeModalWidget() is not None:
            activate_existing(self)
            return
        if self.worker:
            self.close()  # Use the same busy guard as the title bar.
            return
        self.tray.hide()
        if self.isHidden():
            # A hidden window cannot emit lastWindowClosed.
            QApplication.quit()
        else:
            self.close()

    def build_ui(self):
        root = QWidget()
        root.setObjectName("canvas")
        self.setCentralWidget(root)
        self.page = QVBoxLayout(root)
        self.page.setSpacing(10)

        self.tabs = QFrame()
        self.tabs.setObjectName("tabs")
        bar = QHBoxLayout(self.tabs)
        bar.setContentsMargins(3, 3, 3, 3)
        self.list_tab = button("会话列表", self.change_page, kind="tab")
        self.detail_tab = button("会话详情", self.change_page, kind="tab")
        for tab in (self.list_tab, self.detail_tab):
            tab.setCheckable(True)
            tab.setAutoExclusive(True)
            bar.addWidget(tab)
        self.list_tab.setChecked(True)
        self.page.addWidget(self.tabs)
        self.workspace = QGridLayout()
        self.workspace.setSpacing(12)
        self.page.addLayout(self.workspace, 1)
        self.build_browser()
        self.build_detail()
        self.build_switcher()

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.page.addWidget(self.progress)
        footer = QHBoxLayout()
        footer.setSpacing(7)
        toolbar = QFrame()
        toolbar.setObjectName("tools")
        actions = QHBoxLayout(toolbar)
        actions.setContentsMargins(2, 2, 2, 2)
        actions.setSpacing(2)
        self.home_button = button("数据目录", self.choose_home, kind="tool", icon="folder")
        self.restore_button = button("备份与恢复", self.show_operations, kind="tool", icon="history")
        self.refresh_button = button("刷新", self.refresh, kind="tool", icon="refresh")
        self.settings_button = button("设置", self.show_preferences, kind="tool", icon="settings")
        self.tools = (self.home_button, self.restore_button, self.refresh_button, self.settings_button)
        for tool in self.tools:
            tool.setAccessibleName(tool.text())
            tool.setToolTip(tool.text())
            actions.addWidget(tool)
        self.refresh_button.setToolTip("刷新  (F5)")
        footer.addWidget(toolbar, 0, Qt.AlignmentFlag.AlignLeft)
        self.status = label(str(self.home), "status")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.setToolTip(str(self.home))
        footer.addWidget(self.status, 1)
        footer.addStretch()
        self.banner = label("正在读取本地会话…", "banner")
        self.banner.setWordWrap(True)
        footer.addWidget(self.banner)
        self.exit_button = button("退出 Codex…", self.request_exit, kind="quitCodex")
        self.exit_button.setIcon(glyph("power", "#97510b"))
        self.exit_button.setToolTip("退出 Codex、CLI 和扩展后端  (Ctrl+Shift+Q)")
        self.exit_button.setAccessibleName("退出 Codex、CLI 和扩展后端")
        self.exit_button.hide()
        footer.addWidget(self.exit_button, 0, Qt.AlignmentFlag.AlignRight)
        self.exit_shortcut = QShortcut(QKeySequence("Ctrl+Shift+Q"), self, self.request_exit)
        self.exit_shortcut.setAutoRepeat(False)
        self.exit_shortcut.setEnabled(False)
        self.page.addLayout(footer)
        self.compact = None
        self.adapt_layout()

    def build_browser(self):
        self.browser, lv, heading = card()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索会话、项目、路径或任务 ID    Ctrl+F")
        self.search.addAction(glyph("search", "#758299"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("搜索会话")
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(120)
        self.search_timer.timeout.connect(self.render_tree)
        self.search.textChanged.connect(self.search_changed)
        self.search.returnPressed.connect(self.focus_results)
        heading.addWidget(self.search, 1)
        self.select_all = SelectAllBox()
        self.select_all.clicked.connect(lambda: self.select_filtered(toggle=True))
        heading.addWidget(self.select_all)
        filters = QHBoxLayout()
        filters.setContentsMargins(0, 0, 0, 0)
        filters.setSpacing(6)
        self.provider_filter = Combo("按当前服务商筛选")
        self.provider_filter.addItem("所有服务商", "")
        self.provider_filter.currentIndexChanged.connect(self.render_tree)
        self.archived = Switch("含归档")
        self.agents = Switch("含子会话")
        self.hide_missing = Switch("隐藏缺失")
        self.hide_missing.setAccessibleName("隐藏会话文件缺失的会话")
        if self.persist_settings:
            self.hide_missing.setChecked(self.settings.value("hideMissing", False, type=bool))
        self.hide_missing.toggled.connect(lambda checked: self.save_preference("hideMissing", checked))
        filters.addWidget(self.provider_filter, 1)
        for toggle in (self.archived, self.agents, self.hide_missing):
            toggle.toggled.connect(self.render_tree)
            toggle.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
            filters.addWidget(toggle)
        lv.addLayout(filters)
        scopes = QFrame()
        scopes.setObjectName("scope")
        bar = QHBoxLayout(scopes)
        bar.setContentsMargins(3, 3, 3, 3)
        bar.setSpacing(2)
        self.scopes = {}
        for key, title in (("all", "全部"), ("project", "项目"), ("chat", "聊天")):
            tab = button(title, self.render_tree, kind="tab")
            tab.setAccessibleName(title)
            tab.setCheckable(True)
            tab.setAutoExclusive(True)
            bar.addWidget(tab, 1)
            self.scopes[key] = tab
        self.scopes["all"].setChecked(True)
        lv.addWidget(scopes)
        self.tree = SessionTree()
        self.tree.itemChanged.connect(self.on_checked)
        self.tree.range_requested.connect(lambda items: self.set_checks({i.data(0, ROLE) for i in items}, True))
        self.tree.project_requested.connect(self.toggle_project)
        self.tree.clear_requested.connect(self.clear_selection)
        self.tree.currentItemChanged.connect(self.on_current)
        self.tree.itemDoubleClicked.connect(self.open_details)
        self.tree.itemExpanded.connect(self.remember_folder)
        self.tree.itemCollapsed.connect(self.remember_folder)
        self.tree.more_requested.connect(self.show_more)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_tree_menu)
        lv.addWidget(self.tree, 1)
        self.empty = QWidget()
        message = QVBoxLayout(self.empty)
        message.addStretch()
        self.empty_title = label("没有匹配的会话", "muted")
        message.addWidget(self.empty_title, 0, Qt.AlignmentFlag.AlignCenter)
        self.reset_button = button("查看全部会话", self.reset_filters, kind="link")
        message.addWidget(self.reset_button, 0, Qt.AlignmentFlag.AlignCenter)
        message.addStretch()
        self.empty.hide()
        lv.addWidget(self.empty, 1)

    def reset_filters(self, *, keep_missing=False):
        controls = (self.provider_filter, self.archived, self.agents, self.search)
        for w in controls:
            w.blockSignals(True)
        self.provider_filter.setCurrentIndex(0)
        for toggle in (self.archived, self.agents):
            toggle.setChecked(False)
            toggle.animate(False)
        self.search.clear()
        for w in controls:
            w.blockSignals(False)
        self.scopes["all"].setChecked(True)
        if not keep_missing and self.hide_missing.isChecked():
            self.hide_missing.setChecked(False)  # Also updates preferences and renders the tree.
        else:
            self.render_tree()

    def build_detail(self):
        self.detail, dv, heading = card()
        card_title(heading, "会话详情", "info", "#7455d5", "#efeaff")
        self.more_button = button("更多详情", self.sync_detail, kind="link", icon="down")
        self.more_button.setCheckable(True)
        heading.addWidget(self.more_button)
        self.no_detail = label("选择一个会话查看详情", "muted")
        self.no_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dv.addWidget(self.no_detail, 1)
        self.scroll = DetailScroll()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        fields_widget = QWidget()
        self.detail_form = form = QFormLayout(fields_widget)
        form.setContentsMargins(1, 2, 1, 2)
        form.setVerticalSpacing(5)
        form.setHorizontalSpacing(10)
        form.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.detail_title = ElidedLabel("context")
        form.addRow(self.detail_title)
        self.fields = {}
        for key, title in [("model", "模型"), ("project_name", "所属项目"), ("updated", "最近更新"),
                           ("provider", "服务商"), ("state", "会话状态"), ("check", "文件检查"),
                           ("id", "任务 ID"), ("cwd", "工作目录"), ("rollout_path", "会话文件")]:
            if key == "provider":
                self.extra_start = form.rowCount()
                form.addRow(rule())
            if key in {"id", "cwd", "rollout_path"}:
                w = PathDisplay("—")
            elif key in {"state", "check"}:
                w = label("—")
                w.setWordWrap(True)
                w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            else:
                w = ElidedLabel("value")
            w.setAccessibleName(title)
            if key == "id":
                w.setStyleSheet("background: transparent; border: none; font-family: Consolas; font-size: 12px;")
            elif key in {"cwd", "rollout_path"}:
                w.setStyleSheet("background: transparent; border: none; font-size: 13px;")
            form.addRow(label(title, "muted"), w)
            self.fields[key] = w
        self.scroll.setWidget(fields_widget)
        self.scroll.hide()
        dv.addWidget(self.scroll, 1)
        self.actions = QWidget()
        actions = QHBoxLayout(self.actions)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(6)
        self.copy_button = button("复制任务 ID", self.copy_id, kind="link", icon="copy")
        self.copy_button.setToolTip("复制任务 ID  (Ctrl+C)")
        self.copy_button.setMinimumWidth(self.copy_button.sizeHint().width())
        self.copy_timer = QTimer(self)
        self.copy_timer.setSingleShot(True)
        self.copy_timer.timeout.connect(self.reset_copy_button)
        self.check_button = button("完整检查", self.inspect_current, kind="link", icon="check")
        for action in (self.copy_button, self.check_button):
            action.setEnabled(False)
            actions.addWidget(action)
        actions.addStretch()
        dv.addWidget(self.actions)

    def sync_detail(self):
        has_row = self.current_row() is not None
        expanded = self.compact or self.more_button.isChecked()
        self.more_button.setVisible(has_row and not self.compact)
        self.more_button.setText("收起详情" if expanded else "更多详情")
        self.more_button.setIcon(glyph("up" if expanded else "down"))
        self.actions.setVisible(has_row)
        self.scroll.setVisible(has_row)
        self.no_detail.setVisible(not has_row)
        form = self.detail_form
        form.setRowVisible(self.detail_title, bool(self.checked))
        for i in range(self.extra_start, form.rowCount()):
            form.setRowVisible(i, expanded)
        # Only expanded details need to scroll. Let the list use the full height
        # without stretching the small summary to the bottom of a tall window.
        self.scroll.setMinimumHeight(72 if expanded else form.sizeHint().height())
        self.scroll.updateGeometry()
        self.scroll.verticalScrollBar().setValue(0)

    def build_switcher(self):
        self.control, cv, heading = card()
        card_title(heading, "切换服务商", "swap", "#007d78", "#dcf7f2")
        self.provider_search = QLineEdit()
        self.provider_search.setPlaceholderText("搜索服务商")
        self.provider_search.setAccessibleName("搜索目标服务商名称或 ID")
        self.provider_search.addAction(glyph("search", "#758299"), QLineEdit.ActionPosition.LeadingPosition)
        self.provider_search.setClearButtonEnabled(True)
        self.provider_search.setMaximumWidth(165)
        self.provider_search.hide()
        heading.addWidget(self.provider_search)
        context = QHBoxLayout()
        self.selection_label = ElidedLabel("context")
        context.addWidget(self.selection_label, 1)
        self.clear_button = button("清空勾选", self.clear_selection, kind="link")
        self.clear_button.setToolTip("清空所有勾选，包括被筛选隐藏的会话（列表中按 Esc）")
        self.clear_button.hide()
        context.addWidget(self.clear_button)
        self.current_provider = ElidedLabel("muted")
        self.current_provider.setMaximumWidth(160)
        context.addWidget(self.current_provider)
        cv.addLayout(context)
        self.target = ProviderPicker()
        self.target.chosen.connect(lambda _: self.update_plan())
        self.target.requested.connect(lambda _: self.apply_choice())
        self.provider_search.textChanged.connect(self.filter_providers)
        self.provider_search.returnPressed.connect(self.target.setFocus)
        cv.addWidget(self.target)
        self.no_providers = label("", "muted")
        self.no_providers.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_providers.setWordWrap(True)
        self.no_providers.hide()
        cv.addWidget(self.no_providers)
        self.idle_hint = label("选择目标服务商后，这里会显示变更摘要。", "muted")
        self.idle_hint.setWordWrap(True)
        self.idle_hint.hide()
        cv.addWidget(self.idle_hint)
        # 变更摘要：在卡片内直接确认，只有高风险情况才弹窗。
        self.plan_box = QFrame()
        plan = QVBoxLayout(self.plan_box)
        plan.setContentsMargins(0, 2, 0, 0)
        plan.setSpacing(5)
        self.plan_summary = label("", "context")
        self.plan_summary.setWordWrap(True)
        plan.addWidget(self.plan_summary)
        self.plan_note = label("", "muted")
        self.plan_note.setWordWrap(True)
        plan.addWidget(self.plan_note)
        actions = QHBoxLayout()
        self.details_button = button("查看明细", self.show_details, kind="link")
        self.details_button.setToolTip("在对话框中逐条核对会话、当前与目标服务商")
        actions.addWidget(self.details_button)
        actions.addStretch()
        self.apply_button = button("确认切换", self.apply_choice, True)
        actions.addWidget(self.apply_button)
        plan.addLayout(actions)
        self.plan_box.hide()
        cv.addWidget(self.plan_box)
        # 只有一个服务商时，给出可以直接操作的入口。
        self.only_current = QFrame()
        setup = QVBoxLayout(self.only_current)
        setup.setContentsMargins(0, 0, 0, 0)
        setup.setSpacing(4)
        hint = label("目前只有这一个服务商。在 config.toml 中添加 [model_providers.<ID>] 并保存，列表会自动刷新。", "muted")
        hint.setWordWrap(True)
        setup.addWidget(hint)
        links = QHBoxLayout()
        links.setSpacing(4)
        self.config_button = button("打开 config.toml", self.open_config, kind="link", icon="folder")
        self.template_button = button("复制配置模板", self.copy_template, kind="link", icon="copy")
        self.template_button.setToolTip(CONFIG_TEMPLATE.strip())
        links.addWidget(self.config_button)
        links.addWidget(self.template_button)
        links.addStretch()
        setup.addLayout(links)
        self.only_current.hide()
        cv.addWidget(self.only_current)
        # 切换或恢复完成后的非阻塞提示条，支持就近一键撤销。
        self.toast = QFrame()
        self.toast.setObjectName("toast")
        toast_bar = QHBoxLayout(self.toast)
        toast_bar.setContentsMargins(10, 6, 8, 6)
        toast_bar.setSpacing(6)
        self.toast_label = label("", "toastText")
        self.toast_label.setWordWrap(True)
        toast_bar.addWidget(self.toast_label, 1)
        self.undo_button = button("撤销", self.undo_last, kind="link")
        self.undo_button.setToolTip("立即从本次切换的备份恢复")
        toast_bar.addWidget(self.undo_button)
        self.toast_close = button("×", self.dismiss_toast, kind="tool")
        self.toast_close.setAccessibleName("关闭提示")
        self.toast_close.setFixedWidth(24)
        toast_bar.addWidget(self.toast_close)
        self.toast.hide()
        cv.addWidget(self.toast)

    def filter_providers(self, query):
        self.target.filter_names(query)
        found = any(not item.isHidden() for item in self.target.providers.values())
        self.target.setVisible(found)
        self.no_providers.setVisible(not found)
        self.no_providers.setText("没有匹配的服务商" if query else "没有可用的服务商")
        self.no_providers.setFixedHeight(self.target.height())

    def apply_providers(self, providers):
        configured = [dict(p, configured=True) for p in providers]
        self.configured_providers = {p["id"] for p in configured}
        # 将历史会话里出现过、但当前 config.toml 未配置的服务商以只读灰色项展示。
        extras = sorted({r["provider"] for r in self.data.get("threads", [])
                         if r.get("provider") and r["provider"] not in self.configured_providers})
        combined = configured + [{"id": key, "name": key, "configured": False} for key in extras]
        self.target.populate(combined)
        many = self.target.count() > 4
        self.provider_search.setVisible(many)
        if not many:
            self.provider_search.clear()
        self.filter_providers(self.provider_search.text())

    def watch_config(self):
        path = str(self.home / "config.toml")
        stale = [p for p in self.config_watcher.files() if p != path]
        if stale:
            self.config_watcher.removePaths(stale)
        # 编辑器原子保存会替换文件，监视会失效，需要重新加入。
        if path not in self.config_watcher.files() and Path(path).is_file():
            self.config_watcher.addPath(path)

    def reload_providers(self):
        if self.worker or QApplication.activeModalWidget():
            self.config_timer.start()
            return
        self.watch_config()
        try:
            providers = list(core.providers(self.home).values())
        except core.SwitchError as e:
            # 编辑中途或语法有误时保留原列表。
            self.status.setText(f"config.toml 暂时无法读取：{e}")
            return
        if providers == self.data.get("providers"):
            return
        self.data["providers"] = providers
        self.apply_providers(providers)
        self.update_selection()
        self.status.setText(f"已重新读取 config.toml，共 {len(providers)} 个服务商")

    def open_config(self):
        path = self.home / "config.toml"
        if not path.is_file():
            QMessageBox.warning(self, "找不到配置文件", f"{path} 不存在。")
            return
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            return
        try:
            # .toml 没有关联程序时退回到记事本。
            subprocess.Popen(["notepad.exe", str(path)])
        except OSError as e:
            QMessageBox.warning(self, "无法打开配置文件", f"{path}\n\n{e}")

    def copy_template(self):
        QApplication.clipboard().setText(CONFIG_TEMPLATE)
        self.template_button.setText("已复制模板")
        self.template_timer.start(1400)

    def showEvent(self, event):
        super().showEvent(event)
        style_window_frame(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "compact"):
            self.adapt_layout()

    def adapt_layout(self):
        compact = self.width() < 850
        if self.compact == compact:
            return
        self.compact = compact
        margin = 10 if compact else 14
        self.page.setContentsMargins(margin, 7, margin, 9)
        self.workspace.setSpacing(8 if compact else 12)
        self.tabs.setVisible(compact)
        self.status.setVisible(not compact or bool(self.worker))
        for panel in (self.detail, self.control):
            panel.setMinimumWidth(0 if compact else 340)
            panel.setMaximumWidth(MAX_WIDGET_SIZE if compact else 404)
        self.target.compact = compact
        self.target.fit_rows()
        self.no_providers.setFixedHeight(self.target.height())
        for tool in self.tools:
            tool.setText("" if compact else tool.accessibleName())
            tool.setMaximumWidth(32 if compact else MAX_WIDGET_SIZE)
        if not self.worker and "running" in self.data:
            self.update_banner()
        for widget in (self.browser, self.detail, self.control):
            self.workspace.removeWidget(widget)
        self.workspace.setColumnStretch(0, 63)
        self.workspace.setColumnStretch(1, 0 if compact else 37)
        self.workspace.setRowStretch(0, int(compact))
        self.workspace.setRowStretch(1, int(not compact))
        self.workspace.addWidget(self.browser, 0, 0, 1 if compact else 2, 1)
        self.workspace.addWidget(self.detail, int(not compact), int(not compact),
                                 Qt.AlignmentFlag(0) if compact else Qt.AlignmentFlag.AlignTop)
        self.workspace.addWidget(self.control, int(compact), int(not compact))
        self.update_selection()
        self.change_page()
        self.sync_detail()

    def change_page(self):
        self.browser.setVisible(not self.compact or self.list_tab.isChecked())
        self.detail.setVisible(not self.compact or self.detail_tab.isChecked())

    def open_details(self, item, column):
        if self.compact and item.data(0, ROLE):
            self.detail_tab.click()

    def focus_search(self):
        if self.compact:
            self.list_tab.click()
        self.search.setFocus()
        self.search.selectAll()

    def focus_results(self):
        if self.search_timer.isActive():
            self.render_tree()
        if self.tree.isVisible():
            self.tree.setFocus()

    def search_changed(self):
        if len(self.rows) >= 250 and self.search.text():
            self.search_timer.start()
        else:
            self.render_tree()

    def run_job(self, text, fn, callback, *, process_job=False):
        if self.worker:
            return
        self.tree.dismiss_preview()
        if self.search_timer.isActive():
            self.render_tree()
        self.status.setText(text)
        self.progress.show()
        self.status.show()
        self.banner.hide()
        self.exit_button.hide()
        self.exit_shortcut.setEnabled(False)
        self.centralWidget().setEnabled(False)
        if self.preferences:
            self.preferences.hide_missing.setEnabled(False)
        w = Worker(fn, self)
        self.worker = w

        def finished():
            self.worker = None
            self.centralWidget().setEnabled(True)
            if self.preferences:
                self.preferences.hide_missing.setEnabled(True)
            self.progress.hide()
            self.status.setVisible(not self.compact)
            self.banner.show()
            self.update_banner()
            self.update_selection()
            self.status.setText(str(self.home))
            if w.error:
                self.pending_ops = core.pending(self.home)
                if process_job:
                    self.data.update(running=[], process_error="无法确认进程状态，请刷新后重试。")
                self.update_banner()
                self.update_selection()
                QMessageBox.warning(self, "操作未完成", w.error)
            else:
                callback(w.result)
            w.deleteLater()

        w.finished.connect(finished)
        w.start()

    def refresh(self):
        def load():
            data = core.catalog(self.home)
            data["operations"] = core.operations(self.home)
            try:
                data["running"] = core.running_processes()
                data["process_error"] = ""
            except core.SwitchError as e:
                data["running"] = []
                data["process_error"] = str(e)
            return data
        self.run_job("正在读取项目与会话…", load, self.loaded)

    def update_banner(self):
        running = self.data.get("running")
        error = self.data.get("process_error")
        can_exit = bool(running and not error and not self.worker)
        self.exit_button.setVisible(can_exit)
        self.exit_shortcut.setEnabled(can_exit)
        if self.pending_ops:
            self.banner.setText(f"有 {len(self.pending_ops)} 个未完成操作，请先打开“备份与恢复”。")
        elif error:
            self.banner.setText(error)
        elif running:
            self.banner.setText("●  Codex 运行中" if self.compact else "●  Codex 运行中，切换前请退出")
        elif "running" not in self.data:
            self.banner.setText("尚未检查进程状态，请刷新。")
        else:
            self.banner.setText("●  可离线切换" if self.compact else "●  可离线切换，应用前将自动备份。")
        attention = self.pending_ops or error or running or "running" not in self.data
        self.banner.setToolTip("、".join(running) if running else self.banner.text())
        self.banner.setWordWrap(bool(self.pending_ops or error))
        self.banner.setStyleSheet("color: #965313;" if attention else "color: #087558;")
        self.update_plan()

    def request_exit(self):
        if self.worker or not self.exit_shortcut.isEnabled():
            return
        self.run_job("正在核对 Codex 进程…", processes.scan, self.review_exit, process_job=True)

    def review_exit(self, inventory, previous=None, forced=False):
        self.data.update(running=inventory.names, process_error="")
        self.update_banner()
        if not inventory.names:
            self.refresh()
            return
        # A second confirmation may only include survivors of the initial review.
        targets = tuple(t for t in inventory.targets if previous is None or t in previous)
        if forced or not targets:
            names = "、".join(inventory.names)
            QMessageBox.warning(self, "仍有进程在运行",
                                f"请手动退出 {names} 后按 F5 刷新。\n\n"
                                "工具会跳过其他用户、权限不足、无法识别或新启动的进程。"
                                "如果扩展自动重启后端，请先在编辑器中停用 Codex 扩展。")
            return
        force = previous is not None or not any(t.kind == processes.DESKTOP for t in targets)
        excluded = len(inventory.skipped) + len(inventory.targets) - len(targets)
        dialog = ExitDialog(self, targets, force=force, excluded=excluded)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if accepted:
            self.run_job("正在结束已确认的进程…" if force else "正在等待 Codex 正常退出…",
                         lambda: processes.stop(targets, force=force),
                         lambda remaining: self.review_exit(remaining, targets, force), process_job=True)

    def loaded(self, data):
        self.data = data
        self.rows = {r["id"]: r for r in data["threads"]}
        had_checks = bool(self.checked)
        self.checked.intersection_update(tid for tid, r in self.rows.items() if not r["error"])
        self.search_text = {tid: search_key(row) for tid, row in self.rows.items()}
        missing = sum(r["error"] == core.MISSING_FILE for r in self.rows.values())
        self.hide_missing.setToolTip(f"隐藏会话文件缺失的记录（共 {missing} 条），不会删除数据")
        self.status.setToolTip(str(self.home))
        self.home_button.setToolTip(f"数据目录  {self.home}")
        self.pending_ops = [o for o in data.get("operations", []) if o["state"] not in core.TERMINAL]
        self.update_banner()
        old_filter = self.provider_filter.currentData()
        self.provider_filter.blockSignals(True)
        self.provider_filter.clear()
        self.provider_filter.addItem("所有服务商", "")
        for p in sorted({r["provider"] for r in data["threads"]}):
            self.provider_filter.addItem(p, p)
        self.provider_filter.setCurrentIndex(max(0, self.provider_filter.findData(old_filter)))
        self.provider_filter.blockSignals(False)
        self.provider_filter.setToolTip(self.provider_filter.currentText())
        self.apply_providers(data["providers"])
        self.watch_config()
        self.render_tree()
        if had_checks and not self.checked:
            self.tree.setCurrentItem(None)

    def render_tree(self, *_):
        self.search_timer.stop()
        previous = self.tree.currentItem()
        current_id = previous.data(0, ROLE) if previous else None
        scope = next(key for key, tab in self.scopes.items() if tab.isChecked())
        if scope != self.active_scope:
            if current_id:
                self.last_session[self.active_scope] = current_id
            current_id = self.last_session.get(scope, current_id)
            self.active_scope = scope
        query = self.search.text().casefold().strip()
        provider = self.provider_filter.currentData()
        archived, agents = self.archived.isChecked(), self.agents.isChecked()
        hide_missing = self.hide_missing.isChecked()
        filtered = [r for r in self.data["threads"] if
                    (archived or not r["archived"]) and
                    (agents or not r["is_agent"]) and
                    (not hide_missing or r["error"] != core.MISSING_FILE) and
                    (not provider or r["provider"] == provider) and
                    query in self.search_text[r["id"]]]
        num_chats = sum(r["project_id"] is None for r in filtered)
        counts = {"all": len(filtered), "chat": num_chats, "project": len(filtered) - num_chats}
        for key, tab in self.scopes.items():
            tab.setText(f"{tab.accessibleName()}  {counts[key]}")
        visible = [r for r in filtered if scope == "all" or (r["project_id"] is None) == (scope == "chat")]
        self.filtered_ids = {r["id"] for r in visible if not r["error"]}
        self.select_all.setEnabled(bool(self.filtered_ids))
        self.select_all.setText(f"全选 {len(self.filtered_ids)}")
        self.select_all.setToolTip(
            f"勾选当前筛选结果中可切换的 {len(self.filtered_ids)} 个会话，包含未展开的会话。\n"
            "跳过文件缺失等异常记录。取消全选会保留范围外的勾选。\n列表快捷键 Ctrl+A"
        )
        self.filtering = bool(query or provider)
        self.list_tab.setText(f"会话  {len(visible)} / {len(self.rows)}")
        self.tree.blockSignals(True)
        try:
            self.tree.clear()
            self.items, chosen, has_content, self.project_checks = populate_tree(
                self.tree, self.data["projects"], visible, self.checked, scope, self.filtering,
                self.folder_expansion, current_id, self.full_projects, hide_empty=hide_missing,
            )
        finally:
            self.tree.blockSignals(False)
        self.sync_checks()
        self.empty.setVisible(not has_content)
        self.tree.setVisible(has_content)
        self.empty_title.setText("没有匹配的会话" if self.filtering or hide_missing else "这里还没有会话")
        self.reset_button.setVisible(scope != "all" or self.filtering or hide_missing)
        if chosen:
            self.tree.setCurrentItem(chosen)
        else:
            self.on_current(None)

    def show_more(self, project_id):
        scroll = self.tree.verticalScrollBar().value()
        if project_id in self.full_projects:
            self.full_projects.remove(project_id)
        else:
            self.full_projects.add(project_id)
        self.folder_expansion[project_id] = True
        self.render_tree()
        self.tree.verticalScrollBar().setValue(scroll)

    def remember_folder(self, item):
        if item.data(0, ROLE + 2) == "folder" and not self.filtering:
            self.folder_expansion[item.data(0, ROLE + 3)] = item.isExpanded()
        if not item.isExpanded():
            child = self.tree.currentItem()
            while child:
                child = child.parent()
                if child is item:
                    self.tree.setCurrentItem(item)
                    break

    def sync_checks(self):
        def state(ids):
            if not ids or self.checked.isdisjoint(ids):
                return Qt.CheckState.Unchecked
            if ids <= self.checked:
                return Qt.CheckState.Checked
            return Qt.CheckState.PartiallyChecked

        self.select_all.setCheckState(state(self.filtered_ids))
        with QSignalBlocker(self.tree):
            for folder, ids in self.project_checks.values():
                folder.setCheckState(0, state(ids))

    def select_filtered(self, *, toggle=False):
        if self.search_timer.isActive():
            self.render_tree()
        self.set_checks(self.filtered_ids, not toggle or not self.filtered_ids.issubset(self.checked))

    def toggle_project(self, project_id):
        if self.search_timer.isActive():
            self.render_tree()
        if project_id in self.project_checks:
            _, ids = self.project_checks[project_id]
            self.set_checks(ids, not ids.issubset(self.checked))

    def set_checks(self, ids, checked):
        changed = ids - self.checked if checked else ids & self.checked
        if not changed:
            return
        self.tree.dismiss_preview()
        with QSignalBlocker(self.tree):
            for tid in changed:
                if tid in self.items:
                    self.items[tid].setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        if checked:
            self.checked.update(changed)
        else:
            self.checked.difference_update(changed)
            if not self.checked:
                # Never silently replace an empty batch with the last viewed session.
                self.tree.setCurrentItem(None)
        self.sync_checks()
        self.update_selection()
        self.sync_detail()

    def on_checked(self, item, column):
        tid = item.data(0, ROLE)
        if not tid or column != 0 or self.rows[tid]["error"]:
            return
        self.set_checks({tid}, item.checkState(0) == Qt.CheckState.Checked)

    def selected_ids(self):
        if self.checked:
            return sorted(self.checked)
        row = self.current_row()
        return [row["id"]] if row and not row["error"] else []

    def update_selection(self):
        ids = self.selected_ids()
        counts = Counter(self.rows[tid]["provider"] for tid in ids)
        current = set(counts)
        row = self.current_row()
        self.clear_button.setVisible(bool(self.checked))
        self.current_provider.setVisible(not self.checked and bool(row) and
                                         (bool(row["error"]) or row["provider"] not in self.configured_providers
                                          or self.target.count() > (2 if self.compact else 4)))
        if self.checked:
            hidden = len(self.checked - self.filtered_ids)
            limited = sum(tid not in self.items for tid in self.checked & self.filtered_ids)
            title = f"已选 {len(ids)} 个会话"
            if hidden:
                title += f"（{hidden} 个被筛选隐藏）"
            elif limited:
                title += f"（{limited} 个未展开）"
        elif row:
            title = " ".join(row["name"].split())
            prefix = "当前 · " if row["provider"] in self.configured_providers else "已移除 · "
            self.current_provider.setText(row["error"] or prefix + row["provider"])
        else:
            title = "请先选择一个会话"
        self.selection_label.setText(title, full_text=row["name"] if row and not self.checked else title)
        self.only_current.setVisible(len(self.configured_providers) == 1 and current == self.configured_providers)
        self.target.set_scope(counts, bool(ids) and not self.pending_ops and not self.worker)
        self.update_plan()

    def update_plan(self):
        if not hasattr(self, "plan_box"):
            return
        key = self.target.choice
        ids = [tid for tid in self.selected_ids() if tid in self.rows]
        selectable = any(item.flags() & Qt.ItemFlag.ItemIsEnabled for item in self.target.providers.values())
        self.idle_hint.setVisible(selectable and not key)
        self.plan_box.setVisible(bool(key and ids))
        if not key or not ids:
            return
        name = self.target.choice_name()
        changed = sum(self.rows[tid]["provider"] != key for tid in ids)
        notes = []
        if len(ids) == 1:
            row = self.rows[ids[0]]
            summary = f"{row['provider']}  →  {name}"
            notes.append(f"保留模型 {row['model']}，写入前自动备份。")
        else:
            summary = f"将 {changed} 个会话切换到 {name}"
            if len(ids) > changed:
                summary += f"，{len(ids) - changed} 个已在使用"
            notes.append("保留各会话的原模型，写入前自动备份。")
        hidden = len(self.checked - self.filtered_ids)
        if hidden:
            notes.append(f"包含 {hidden} 个被筛选隐藏的会话，切换前会再次确认。")
        if self.data.get("running"):
            notes.append("Codex 仍在运行，请先退出再切换。")
        self.plan_summary.setText(summary)
        self.plan_note.setText("\n".join(notes))
        self.apply_button.setText(f"切换 {changed} 个会话" if len(ids) > 1 else "确认切换")
        ready = changed > 0 and not self.pending_ops and not self.worker
        self.apply_button.setEnabled(ready)
        self.details_button.setEnabled(ready)

    def clear_selection(self):
        self.set_checks(self.checked, False)

    def current_row(self):
        item = self.tree.currentItem()
        return self.rows.get(item.data(0, Qt.ItemDataRole.UserRole)) if item else None

    def on_current(self, item, previous=None):
        r = self.rows.get(item.data(0, Qt.ItemDataRole.UserRole)) if item else None
        self.update_selection()
        self.reset_copy_button()
        self.copy_button.setEnabled(bool(r))
        self.check_button.setEnabled(bool(r))
        if not r:
            self.detail_title.setText("选择一个会话查看详情")
            for w in self.fields.values():
                w.setText("—")
            self.sync_detail()
            return
        self.detail_title.setText(" ".join(r["name"].split()), full_text=r["name"])
        self.fields["project_name"].setText(r["project_name"] if r["project_id"] is not None else "聊天")
        for k in ("id", "provider", "model", "cwd"):
            self.fields[k].setText(str(r[k]))
        self.fields["rollout_path"].setText(core.display_path(r["rollout_path"]) or "未记录")
        self.fields["updated"].setText(timestamp(r))
        self.fields["state"].setText(("已归档" if r["archived"] else "未归档") + (" · 代理子会话" if r["is_agent"] else ""))
        self.fields["check"].setText(r["error"] or "文件存在 · 应用前执行完整检查")
        self.sync_detail()

    def copy_id(self):
        r = self.current_row()
        if r:
            QApplication.clipboard().setText(r["id"])
            self.copy_button.setText("已复制 ID")
            self.copy_button.setIcon(glyph("check"))
            self.copy_timer.start(1400)

    def reset_copy_button(self):
        self.copy_timer.stop()
        self.copy_button.setText("复制任务 ID")
        self.copy_button.setIcon(glyph("copy"))

    def inspect_current(self):
        r = self.current_row()
        if not r:
            return
        target = r["provider"] if r["provider"] in {p["id"] for p in self.data["providers"]} else "openai"

        def done(_):
            if self.current_row() and self.current_row()["id"] == r["id"]:
                self.fields["check"].setText("任务 ID、Provider、文件及历史索引检查通过")
                self.more_button.setChecked(True)
                self.sync_detail()
                self.scroll.ensureWidgetVisible(self.fields["check"])
        self.run_job("正在核对会话文件与历史索引…", lambda: core.preview(self.home, [r["id"]], target), done)

    def can_switch(self, ids, target):
        return bool(ids and target and not self.worker and not self.pending_ops and target in self.configured_providers
                    and any(self.rows[tid]["provider"] != target for tid in ids))

    def make_preview(self, target):
        # The list may still show the old result while the search is debouncing.
        if self.search_timer.isActive():
            self.render_tree()
            return
        ids = self.selected_ids()
        if not self.can_switch(ids, target):
            return
        self.run_job("正在生成变更清单并核对历史索引…", lambda: core.preview(self.home, ids, target), self.show_preview)

    def show_details(self):
        self.make_preview(self.target.choice)

    def switch_ids(self, ids, target, *, has_hidden=False):
        """对指定会话集执行切换：先重新校验，安全时直接提交，有风险时弹窗确认。"""
        if self.search_timer.isActive():
            self.render_tree()
            return
        if not self.can_switch(ids, target):
            return
        expected = sum(self.rows[tid]["provider"] != target for tid in ids)
        confirm = has_hidden or bool(self.data.get("running"))

        def review(plan):
            if confirm or plan["count"] != expected:
                self.show_preview(plan)
            else:
                self.commit(plan)
        self.run_job("正在核对变更清单与历史索引…", lambda: core.preview(self.home, ids, target), review)

    def apply_choice(self):
        """卡片内确认：对当前所选会话切换到已选目标。"""
        self.switch_ids(self.selected_ids(), self.target.choice, has_hidden=bool(self.checked - self.filtered_ids))

    def build_tree_menu(self, item):
        """为会话或项目文件夹构建右键快捷菜单。"""
        if not item or self.worker:
            return None
        tid = item.data(0, ROLE)
        kind = item.data(0, ROLE + 2)
        ids = []
        sub_title = "切换到"
        has_hidden = False
        if tid and tid in self.rows:
            row = self.rows[tid]
            if not row["error"]:
                if tid in self.checked:
                    ids = sorted(self.checked)
                    sub_title = f"切换到（已选 {len(ids)} 个会话）"
                    has_hidden = bool(self.checked - self.filtered_ids)
                else:
                    ids = [tid]
        elif kind == "folder":
            project_id = item.data(0, ROLE + 3)
            if project_id in self.project_checks:
                _, project_ids = self.project_checks[project_id]
                ids = sorted(project_ids)
                sub_title = f"切换到（项目 · {len(ids)} 个会话）"
        else:
            return None

        menu = QMenu(self)
        menu.setObjectName("trayMenu")
        if ids and not self.pending_ops:
            sub = QMenu(sub_title, menu)
            sub.setObjectName("trayMenu")
            menu.addMenu(sub)
            for p in self.data.get("providers", []):
                key = p["id"]
                name = " ".join(p["name"].split()) or key
                changed = sum(self.rows[i]["provider"] != key for i in ids)
                if changed == 0:
                    action = sub.addAction(f"{name}（当前使用）")
                    action.setEnabled(False)
                else:
                    text = f"{name}（切换 {changed} 条）" if len(ids) > 1 and changed < len(ids) else name
                    action = sub.addAction(text)
                    action.triggered.connect(
                        lambda _=False, target=key, batch=list(ids), hidden=has_hidden:
                        self.switch_ids(batch, target, has_hidden=hidden))
        if tid and tid in self.rows:
            if not menu.isEmpty():
                menu.addSeparator()
            copy_act = menu.addAction("复制任务 ID")
            copy_act.triggered.connect(lambda _=False, session_id=tid: QApplication.clipboard().setText(session_id))
        return None if menu.isEmpty() else menu

    def show_tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        menu = self.build_tree_menu(item)
        if not menu:
            return
        menu.exec(self.tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def commit(self, plan):
        if plan["count"] > 0:
            self.run_job("正在备份并应用变更，请保持 Codex 退出…",
                         lambda: core.switch(self.home, [e["id"] for e in plan["entries"]], plan["target"], plan["token"]),
                         self.applied)

    def show_preview(self, plan):
        dialog = QDialog(self)
        dialog.setWindowTitle("确认切换服务商")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(15)
        entries = plan["entries"]
        if len(entries) == 1:
            entry = entries[0]
            layout.addWidget(label("确认切换这个会话？", "section"))
            summary = QFrame()
            summary.setObjectName("summary")
            panel = QVBoxLayout(summary)
            panel.setContentsMargins(18, 16, 18, 16)
            panel.setSpacing(9)
            extra_height = 0
            name = " ".join(entry["name"].split())
            for text, kind in [
                (name, "context"),
                (f"任务 ID   {entry['id']}", "muted"),
                (f"{entry['before_provider']}   →   {entry['after_provider']}", "section"),
                (f"保留模型   {entry['model']}", "muted"),
            ]:
                if len(text) > (48 if kind == "muted" else 24):
                    field = PathDisplay(text)
                    if kind != "muted":
                        field.setStyleSheet("background: transparent; border: none; font-size: 16px; font-weight: bold;")
                    field.ensurePolished()
                    extra_height += max(0, field.heightForWidth(405) - 18)
                else:
                    field = label(text, kind)
                    field.setWordWrap(True)
                    field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                panel.addWidget(field)
            dialog.resize(500, min(530, 338 + extra_height))
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(summary)
            layout.addWidget(scroll, 1)
        else:
            dialog.resize(850, 490)
            unchanged = len(entries) - plan["count"]
            text = f"{plan['count']} 个会话将切换到 {plan['target']}"
            if unchanged:
                text += f" · {unchanged} 个已在使用，保持不变"
            title = ElidedLabel("section")
            title.setText(text)
            layout.addWidget(title)
            table = QTableWidget(len(entries), 5)
            table.setHorizontalHeaderLabels(["会话", "当前", "目标", "保留模型", "任务 ID"])
            table.setShowGrid(False)
            table.setWordWrap(False)
            table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
            table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            table.verticalHeader().setDefaultSectionSize(38)
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.verticalHeader().hide()
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            table.setColumnWidth(3, 135)
            table.setColumnWidth(4, 150)
            for row, entry in enumerate(entries):
                values = (" ".join(entry["name"].split()), entry["before_provider"],
                          entry["after_provider"] if entry["changed"] else "保持不变", entry["model"], entry["id"])
                for col, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setToolTip(value)
                    table.setItem(row, col, item)
            layout.addWidget(table, 1)
        note = label("应用前请完全退出 Codex、CLI 和扩展后端。工具会先自动备份。\n请确认目标服务商支持原模型。", "muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = button("取消", dialog.reject)
        cancel.setDefault(True)
        buttons.addWidget(cancel)
        apply = button("确认切换", dialog.accept, True)
        apply.setAutoDefault(False)
        apply.setEnabled(plan["count"] > 0)
        buttons.addWidget(apply)
        layout.addLayout(buttons)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if accepted:
            self.commit(plan)

    def show_toast(self, result):
        self.toast_timer.stop()
        can_undo = result.get("state") == "committed" and bool(result.get("id"))
        self.undo_op_id = result["id"] if can_undo else None
        self.toast_label.setText(result.get("message", "操作完成"))
        self.toast.setToolTip("备份：" + result["backup"] if "backup" in result else "")
        self.undo_button.setVisible(can_undo)
        self.toast.show()
        self.toast_timer.start()

    def dismiss_toast(self):
        self.toast_timer.stop()
        self.undo_op_id = None
        self.toast.hide()

    def undo_last(self):
        op_id = self.undo_op_id
        if self.worker or not op_id:
            return
        self.dismiss_toast()
        self.run_job("正在验证备份并恢复，请保持 Codex 退出…",
                     lambda: core.restore(self.home, op_id), self.applied)

    def applied(self, result):
        self.last_result = result
        self.target.clear_choice()
        self.clear_selection()
        self.show_toast(result)
        self.refresh()

    def show_operations(self):
        ops = core.operations(self.home)
        dialog = QDialog(self)
        dialog.setWindowTitle("备份与恢复")
        dialog.resize(770, 450)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        info = label("恢复只涉及本次操作选中的会话。若会话已有新增内容，工具会拒绝覆盖。", "muted")
        info.setWordWrap(True)
        layout.addWidget(info)
        table = QTableWidget(len(ops), 3)
        table.setHorizontalHeaderLabels(["操作 ID", "状态", "会话数"])
        table.setShowGrid(False)
        table.verticalHeader().setDefaultSectionSize(38)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        states = {"committed": "切换完成", "restored": "已恢复", "rolled_back": "失败后已回滚", "aborted": "未执行修改",
                  "preparing": "待清理准备状态", "prepared": "待清理准备状态", "applying": "中断 · 待恢复",
                  "restoring": "恢复中断 · 待继续", "needs_recovery": "需要恢复", "unreadable": "日志损坏 · 人工检查"}
        for row, o in enumerate(ops):
            for col, text in enumerate((o["id"], states.get(o["state"], o["state"]), str(o["count"]))):
                item = QTableWidgetItem(text)
                item.setToolTip(o.get("error", "") or text)
                table.setItem(row, col, item)
        layout.addWidget(table, 1)
        if not ops:
            layout.addWidget(label("暂无操作记录。首次切换后，备份会显示在这里。", "muted"))
        controls = QHBoxLayout()
        open_folder = button("打开备份目录", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.home / "provider-switcher" / "operations"))))
        open_folder.setEnabled(bool(ops))
        controls.addWidget(open_folder)
        controls.addStretch()
        controls.addWidget(button("关闭", dialog.reject))
        restore_button = button("恢复所选操作", dialog.accept, True)
        restore_button.setEnabled(False)
        table.itemSelectionChanged.connect(lambda: restore_button.setEnabled(table.currentRow() >= 0 and ops[table.currentRow()]["state"] not in {"restored", "rolled_back", "aborted", "unreadable"}))
        controls.addWidget(restore_button)
        layout.addLayout(controls)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if accepted:
            opid = ops[table.currentRow()]["id"]
            self.run_job("正在验证备份并恢复，请保持 Codex 退出…", lambda: core.restore(self.home, opid), self.applied)

    def choose_home(self):
        path = QFileDialog.getExistingDirectory(self, "选择 Codex 数据目录", str(self.home))
        if path:
            self.home = core.home_path(path)
            self.clear_selection()
            self.dismiss_toast()
            self.folder_expansion.clear()
            self.full_projects.clear()
            self.last_session.clear()
            self.rows = {}
            self.target.populate([])
            self.provider_search.clear()
            self.provider_search.hide()
            self.data = {"threads": [], "projects": [], "providers": []}
            self.provider_filter.clear()
            self.reset_filters(keep_missing=True)
            self.refresh()

    def closeEvent(self, event):
        if self.worker:
            self.status.setText("操作进行中，请等待完成后关闭。")
            event.ignore()
            return
        if self.preferences:
            self.preferences.hide()
        if self.persist_settings:
            self.settings.setValue("compactGeometry", self.saveGeometry())
        if (self.tray and self.tray.isVisible() and self.close_to_tray.isChecked()
                and QSystemTrayIcon.isSystemTrayAvailable() and not QApplication.instance().isSavingSession()):
            event.ignore()
            self.tree.dismiss_preview()
            self.hide()
            if not self.settings.value("trayHintShown", False, type=bool):
                self.tray.showMessage(APP_NAME, "已收起到系统托盘。单击图标打开，右键可更改关闭方式或退出。")
                self.settings.setValue("trayHintShown", True)
        else:
            if self.tray:
                self.tray.hide()
            event.accept()


def main(argv=None):
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--codex-home")
    parser.add_argument("--smoke-test", metavar="SCREENSHOT", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    app = QApplication(sys.argv[:1])
    if args.smoke_test or sys.platform != "win32":
        return run_window(app, args)
    try:
        with single_instance() as notifier:
            if notifier is None:
                return 0
            return run_window(app, args, notifier)
    except OSError as exc:
        QMessageBox.critical(None, "无法启动", f"无法打开或唤回「{APP_NAME}」。\n{exc}")
        return 1


def run_window(app, args, notifier=None):
    configure_app(app)
    window = MainWindow(args.codex_home, autoload=False, persist_settings=not bool(args.smoke_test))
    if not args.smoke_test:
        window.enable_tray()
    if notifier is not None:
        notifier.activated.connect(window.restore_window)
    if not (window.tray and window.tray.isVisible() and window.start_in_tray.isChecked()):
        window.show()
        QTimer.singleShot(0, window.refresh)
    if args.smoke_test:
        # Packaged smoke test: read-only launch, capture our own widget, then exit.
        attempts = [0]

        def capture():
            attempts[0] += 1
            if not window.worker and window.data["threads"]:
                first = next(iter(window.items.values()), None)
                if first:
                    window.tree.setCurrentItem(first)
                if window.windowIcon().pixmap(16, 16).isNull():
                    app.exit(3)
                    return
                window.grab().save(args.smoke_test)
                app.exit(0)
            elif attempts[0] > 120:
                app.exit(2)
            else:
                QTimer.singleShot(250, capture)
        QTimer.singleShot(250, capture)
    return app.exec()
