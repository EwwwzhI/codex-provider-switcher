import os
import time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, QSettings
from PySide6.QtGui import QMouseEvent, QTextOption
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QDialog, QMessageBox, QLabel, QTableWidget, QPushButton
from PySide6.QtTest import QTest
import pytest

from provider_switcher import __version__, core, processes
from provider_switcher.exit_dialog import ExitDialog
from provider_switcher.gui import MainWindow, PathDisplay, STYLE, app_icon, configure_app
from conftest import IDS, snapshot


def can_preview(window, provider):
    item = window.target.providers[provider]
    return not item.isHidden() and bool(item.flags() & Qt.ItemFlag.ItemIsEnabled)


def click_provider(window, provider):
    picker = window.target
    item = picker.providers[provider]
    picker.scrollToItem(item)
    QApplication.processEvents()
    QTest.mouseClick(picker.viewport(), Qt.MouseButton.LeftButton, pos=picker.visualItemRect(item).center())


def hover(widget, pos=None):
    # Deliver a genuine Qt mouse event without moving the desktop cursor.
    pos = pos if pos is not None else widget.rect().center()
    event = QMouseEvent(QEvent.Type.MouseMove, pos, widget.mapToGlobal(pos),
                        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


def wait_for_jobs(window):
    for _ in range(400):
        QApplication.processEvents()
        time.sleep(.025)  # Release the GIL for the Python QThread worker.
        if window.worker is None:
            return
    pytest.fail(window.status.text())


@pytest.fixture
def window(home):
    app = QApplication.instance() or QApplication([])
    configure_app(app)
    w = MainWindow(home, autoload=False, persist_settings=False)
    data = core.catalog(home)
    data["running"] = ["codex.exe"]
    w.loaded(data)
    w.show()
    app.processEvents()
    yield w
    w.close()
    w.deleteLater()
    QTest.qWait(10)


def test_filters_copy_id_parent_does_not_select_child(window):
    assert set(window.items) == {IDS[0], IDS[3]}
    window.agents.setChecked(True)
    assert IDS[1] in window.items
    assert window.items[IDS[1]].parent() == window.items[IDS[0]]
    window.items[IDS[0]].setCheckState(0, Qt.CheckState.Checked)
    assert window.checked == {IDS[0]}
    assert window.items[IDS[1]].checkState(0) == Qt.CheckState.Unchecked
    window.tree.setCurrentItem(window.items[IDS[0]])
    window.copy_id()
    assert QApplication.clipboard().text() == IDS[0]
    window.search.setText("独立任务")
    assert set(window.items) == {IDS[3]}
    assert "1 个被筛选隐藏" in window.selection_label.text()
    window.clear_selection()
    assert not window.checked


def test_archived_provider_filter_and_empty_projects(window):
    window.archived.setChecked(True)
    assert IDS[2] in window.items
    index = window.provider_filter.findData("retired")
    window.provider_filter.setCurrentIndex(index)
    assert set(window.items) == {IDS[2]}
    assert "retired" in window.target.providers and not can_preview(window, "retired")
    assert "retired" not in window.configured_providers
    assert can_preview(window, "openai")
    window.provider_filter.setCurrentIndex(0)
    assert any("空项目" in window.tree.topLevelItem(i).text(0) for i in range(window.tree.topLevelItemCount()))


def test_pending_operation_disables_switch(window):
    window.pending_ops = [{"id": "test"}]
    window.items[IDS[0]].setCheckState(0, Qt.CheckState.Checked)
    assert not any(can_preview(window, key) for key in window.target.providers)


def test_typography_icon_and_control_geometry(window):
    assert "font-size: 14px" in STYLE
    assert "font-weight: 600" not in STYLE
    assert "QPushButton#primary" in STYLE and "font-weight: bold" in STYLE
    assert window.selection_label.font().pixelSize() == 14
    assert window.selection_label.font().bold()
    assert QApplication.applicationName() == QApplication.applicationDisplayName() == window.windowTitle() == "Codex Switch"
    assert not window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert not window.findChildren(QLabel, "title")
    assert window.browser.y() < 12 and window.control.y() == window.browser.y()
    assert window.tree.visualItemRect(window.items[IDS[0]]).height() == 36
    row = window.target.visualItemRect(window.target.providers["wzh"])
    assert 39 <= row.height() <= 42 and row.width() > 240
    assert {16, 20, 24, 28, 32, 40, 48, 256} <= {size.width() for size in app_icon().availableSizes()}
    assert window.windowIcon().cacheKey() == QApplication.windowIcon().cacheKey()


def test_footer_tools_keep_labels_and_fit_narrow_windows(window):
    for width in (500, 849, 850, 1000):
        window.resize(width, 560)
        QApplication.processEvents()
        assert window.width() == width
        for tool in window.tools:
            assert tool.isVisible() and not tool.icon().isNull()
            assert tool.accessibleName() in tool.toolTip()
            assert tool.text() == ("" if width < 850 else tool.accessibleName())
            assert tool.mapTo(window, QPoint()).y() > window.control.geometry().bottom()
        assert str(window.home) in window.home_button.toolTip()
        assert window.banner.width() >= window.banner.sizeHint().width()
        assert window.exit_button.width() >= window.exit_button.sizeHint().width()


def test_busy_window_rejects_close_and_restores_footer(window):
    window.resize(500, 560)
    window.run_job("读取中", lambda: None, lambda _: None)
    assert not window.close() and window.isVisible()
    assert window.status.isVisible() and "等待" in window.status.text()
    assert not any(tool.isEnabled() for tool in window.tools)
    wait_for_jobs(window)
    assert not window.status.isVisible() and window.exit_button.isVisible()
    assert all(tool.isEnabled() for tool in window.tools)


@pytest.fixture
def tray_window(window, tmp_path, monkeypatch):
    from provider_switcher import gui

    class TestTray(gui.QSystemTrayIcon):
        available = True
        visible = False

        @staticmethod
        def isSystemTrayAvailable():
            return TestTray.available

        def show(self):
            self.visible = True

        def hide(self):
            self.visible = False

        def isVisible(self):
            return self.visible

        def showMessage(self, title, message):
            hints.append((title, message))

    hints = []
    monkeypatch.setattr(gui, "QSystemTrayIcon", TestTray)
    window.settings = QSettings(str(tmp_path / "tray.ini"), QSettings.Format.IniFormat)
    window.persist_settings = True
    window.enable_tray()
    yield window, hints
    window.tray.hide()
    window.persist_settings = False


def test_tray_hide_and_restore_once_per_wake(tray_window, monkeypatch):
    window, hints = tray_window
    tray = window.tray
    assert tray.isVisible() and tray.toolTip() == window.windowTitle()
    assert tray.icon().cacheKey() == window.windowIcon().cacheKey()
    assert tray.contextMenu().actions()[-1].text() == "退出 Codex Switch"
    window.search.setText("独立任务")
    window.set_checks({IDS[3]}, True)
    window.showMaximized()
    calls = []
    monkeypatch.setattr(window, "refresh", lambda: calls.append("refresh"))
    assert not window.close() and window.isHidden()
    assert len(hints) == 1 and tray.isVisible()
    tray.activated.emit(tray.ActivationReason.Context)
    assert window.isHidden() and not calls
    tray.activated.emit(tray.ActivationReason.Trigger)
    tray.activated.emit(tray.ActivationReason.DoubleClick)
    assert window.isVisible() and window.isMaximized() and len(calls) == 1
    assert window.checked == {IDS[3]} and window.search.text() == "独立任务"
    window.close()
    tray.contextMenu().defaultAction().trigger()
    assert window.isVisible() and len(calls) == 2 and len(hints) == 1
    window.close()
    tray.messageClicked.emit()
    assert window.isVisible() and len(calls) == 3


def test_tray_opt_out_survives_restart(tray_window, monkeypatch):
    from provider_switcher import gui
    window, _ = tray_window
    window.close_to_tray.trigger()
    assert window.close() and not window.tray.isVisible()
    monkeypatch.setattr(gui, "QSettings", lambda *_: window.settings)
    other = MainWindow(window.home, autoload=False)
    other.enable_tray()
    other.show()
    assert not other.close_to_tray.isChecked()
    assert other.close() and not other.tray.isVisible()


def test_preferences_sync_both_ways_even_when_tray_close_is_off(tray_window, monkeypatch):
    window, _ = tray_window
    assert window.settings_button is window.tools[-1]
    window.close_to_tray.trigger()
    window.settings_button.click()
    panel = window.preferences
    assert panel.isVisible() and not panel.close_to_tray.isChecked()
    assert any(label.text() == f"Codex Switch  v{__version__}" for label in panel.findChildren(QLabel))
    panel.close_to_tray.click()
    assert window.close_to_tray.isChecked() and window.settings.value("closeToTray", type=bool)
    window.close_to_tray.trigger()
    assert not panel.close_to_tray.isChecked() and not window.settings.value("closeToTray", type=bool)
    panel.close_to_tray.click()
    assert not window.close() and not panel.isVisible()
    calls = []
    monkeypatch.setattr(window, "refresh", lambda: calls.append("refresh"))
    menu = window.tray.contextMenu()
    next(action for action in menu.actions() if action.text() == "设置…").trigger()
    assert window.isVisible() and panel.isVisible() and window.preferences is panel
    assert calls == ["refresh"]
    panel.reject()
    assert window.isVisible() and window.close_to_tray.isChecked()


def test_preferences_missing_filter_sync_and_reset(tray_window):
    window, _ = tray_window
    window.rows[IDS[0]]["error"] = core.MISSING_FILE
    window.settings_button.click()
    panel = window.preferences
    panel.hide_missing.click()
    assert window.hide_missing.isChecked() and IDS[0] not in window.items
    assert window.settings.value("hideMissing", type=bool)
    window.hide_missing.click()
    assert not panel.hide_missing.isChecked() and IDS[0] in window.items
    window.hide_missing.click()
    window.reset_filters()
    assert not panel.hide_missing.isChecked() and not window.settings.value("hideMissing", type=bool)
    window.run_job("读取中", lambda: None, lambda _: None)
    assert not panel.hide_missing.isEnabled()
    wait_for_jobs(window)
    assert panel.hide_missing.isEnabled()


def test_preferences_login_is_opt_in_and_preserves_other_entries(tray_window, monkeypatch, tmp_path):
    import sys
    from provider_switcher import APP_NAME, preferences
    window, _ = tray_window
    startup = QSettings(str(tmp_path / "login.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(preferences, "login_settings", lambda: startup)
    window.settings_button.click()
    panel = window.preferences
    assert not panel.start_in_tray.isChecked() and not panel.login.isChecked() and not startup.allKeys()
    panel.start_in_tray.click()
    assert window.settings.value("startInTray", type=bool) and not startup.allKeys()
    panel.login.click()
    assert startup.value(APP_NAME) == f'"{sys.executable}"'
    panel.accept()
    window.settings_button.click()
    assert panel.login.isChecked()
    panel.login.click()
    assert not startup.contains(APP_NAME)
    startup.setValue(APP_NAME, "other.exe")
    panel.login.click()
    assert startup.value(APP_NAME) == "other.exe" and not panel.login.isChecked()
    assert panel.notice.isVisible() and "其他程序" in panel.notice.text()


@pytest.mark.parametrize("available", [False, True])
def test_start_in_tray_delays_loading_and_falls_back_when_unavailable(tray_window, monkeypatch, available):
    from types import SimpleNamespace
    from provider_switcher import gui
    window, _ = tray_window
    window.start_in_tray.setChecked(True)
    type(window.tray).available = available
    monkeypatch.setattr(gui, "QSettings", lambda *_: window.settings)
    created = []
    calls = []
    class TestWindow(MainWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created.append(self)

        def refresh(self):
            calls.append("refresh")
    monkeypatch.setattr(gui, "MainWindow", TestWindow)
    app = QApplication.instance()
    monkeypatch.setattr(app, "exec", lambda: 0)
    gui.run_window(app, SimpleNamespace(codex_home=window.home, smoke_test=None))
    app.processEvents()
    other, = created
    assert other.isHidden() == available
    if available:
        assert not calls and other.tray.isVisible()
        other.restore_window()
    assert other.isVisible() and calls == ["refresh"]
    other.settings_button.click()
    assert other.preferences.start_in_tray.isEnabled() == available
    assert other.preferences.close_to_tray.isEnabled() == available
    other.close_to_tray.setChecked(False)
    other.close()


def test_lost_tray_falls_back_to_normal_close(tray_window):
    window, hints = tray_window
    type(window.tray).available = False
    assert window.close() and not window.tray.isVisible() and not hints
    other = MainWindow(window.home, autoload=False, persist_settings=False)
    other.enable_tray()
    assert other.tray is None and other.close()


def test_tray_quit_while_hidden_only_quits_switcher(tray_window, monkeypatch):
    window, _ = tray_window
    calls = []
    monkeypatch.setattr(QApplication, "quit", lambda: calls.append("quit"))
    window.close()
    window.tray.contextMenu().actions()[-1].trigger()
    assert calls == ["quit"] and not window.tray.isVisible() and window.worker is None


def test_tray_quit_respects_worker_and_modal_guard(tray_window):
    window, hints = tray_window
    quit_action = window.tray.contextMenu().actions()[-1]
    window.run_job("读取中", lambda: None, lambda _: None)
    quit_action.trigger()
    assert window.isVisible() and window.tray.isVisible() and "等待" in window.status.text()
    wait_for_jobs(window)
    dialog = QDialog(window)
    dialog.open()
    quit_action.trigger()
    assert window.isVisible() and dialog.isVisible() and window.tray.isVisible()
    dialog.reject()
    window.activateWindow()
    QApplication.processEvents()
    QTest.keyClick(window, Qt.Key.Key_Q, Qt.KeyboardModifier.ControlModifier)
    assert window.isHidden() and not window.tray.isVisible() and not hints


def test_compact_summary_and_expansion_follow_current_item(window):
    assert (window.width(), window.height()) == (1000, 680)
    assert window.browser.width() > window.detail.width() * 1.5
    assert window.scroll.verticalScrollBar().maximum() == 0
    assert window.detail.height() < 190
    for name, field in window.fields.items():
        assert field.isVisible() == (name in {"model", "project_name", "updated"})
    assert window.copy_button.isVisible() and window.check_button.isVisible()
    window.more_button.click()
    QApplication.processEvents()
    assert window.more_button.isChecked() and all(field.isVisible() for field in window.fields.values())
    window.tree.setCurrentItem(window.items[IDS[3]])
    assert window.fields["id"].text() == IDS[3]
    assert window.fields["provider"].text() == "wzh"
    window.more_button.click()
    window.resize(1620, 900)
    QApplication.processEvents()
    assert window.browser.width() > 1100
    assert window.control.width() == window.detail.width() <= 404
    assert window.control.height() < 280 and window.detail.height() < 190
    assert not window.fields["id"].isVisible()
    window.copy_button.click()
    assert QApplication.clipboard().text() == IDS[3]
    window.more_button.click()
    QTest.qWait(35)
    assert window.detail.height() < window.browser.height() * .65
    assert window.scroll.verticalScrollBar().maximum() == 0
    window.more_button.click()
    window.resize(850, 640)
    QApplication.processEvents()
    assert window.browser.isVisible() and window.detail.isVisible() and window.control.isVisible()
    window.resize(500, 640)
    window.detail_tab.click()
    QApplication.processEvents()
    assert not window.more_button.isVisible() and window.fields["id"].isVisible()
    window.resize(1000, 680)
    QApplication.processEvents()
    assert not window.fields["id"].isVisible() and window.more_button.isVisible()


def test_full_check_reveals_result_without_writing(window):
    before = snapshot(window.home)
    assert not window.fields["check"].isVisible()
    window.check_button.click()
    wait_for_jobs(window)
    assert window.fields["check"].isVisible() and "检查通过" in window.fields["check"].text()
    assert snapshot(window.home) == before


def test_title_hover_only_when_elided_with_delay_and_no_focus_change(window):
    tree = window.tree
    title = "定位 PowerShell 代理连接问题，检测站点连通性并记录每次测试的状态和结果"
    window.rows[IDS[3]]["name"] = title
    window.render_tree()
    window.search.setFocus()
    QApplication.processEvents()
    hover(tree.viewport(), tree.visualItemRect(window.items[IDS[0]]).center())
    assert tree.preview is None
    pos = tree.visualItemRect(window.items[IDS[3]]).center()
    box = QPoint(tree.visualItemRect(window.items[IDS[3]]).left() + 17, pos.y())
    hover(tree.viewport(), box)
    assert tree.preview is None
    hover(tree.viewport(), pos)
    assert tree.preview.timer.interval() == 400 and tree.preview.timer.isActive()
    QTest.qWait(160)
    assert not tree.preview.isVisible()
    hover(tree.viewport(), pos + QPoint(3, 0))
    QTest.qWait(330)
    assert tree.preview.isVisible() and tree.preview.body.toPlainText() == title
    assert window.search.hasFocus() and window.selected_ids() == [IDS[0]]
    assert window.rect().contains(tree.preview.geometry()) and tree.preview.width() <= 418
    hover(tree.viewport(), box)
    assert not tree.preview.isVisible()
    hover(tree.viewport(), tree.visualItemRect(window.items[IDS[0]]).center())
    assert not tree.preview.isVisible()
    # The very same text fits after resizing. Even a literal "..." is just content.
    window.resize(1620, 900)
    window.rows[IDS[3]]["name"] = title + "..."
    window.render_tree()
    QApplication.processEvents()
    hover(tree.viewport(), tree.visualItemRect(window.items[IDS[3]]).center())
    assert not tree.preview.timer.isActive() and not tree.preview.isVisible()


def test_preview_preserves_full_plain_text_wraps_and_scrolls_with_keyboard(window):
    tree = window.tree
    title = "<b>原始文本</b>  中文\n" + "long-session-title-" * 150 + "尾部可查"
    window.rows[IDS[0]]["name"] = title
    window.loaded(window.data)
    tree.setFocus()
    QApplication.processEvents()
    assert window.items[IDS[0]].text(0) == " ".join(title.split())
    QTest.keyClick(tree, Qt.Key.Key_F2)
    preview = tree.preview
    assert preview.isVisible() and preview.body.toPlainText() == title
    assert preview.width() <= 418 and preview.height() <= 215
    assert preview.body.horizontalScrollBar().maximum() == 0
    bar = preview.body.verticalScrollBar()
    assert bar.maximum() > 0 and bar.value() == 0
    hover(preview.body.viewport())
    assert preview.isVisible() and tree.hasFocus()
    QTest.keyClick(tree, Qt.Key.Key_PageDown)
    assert bar.value() > 0 and preview.isVisible()
    QTest.keyClick(tree, Qt.Key.Key_PageUp)
    assert bar.value() == 0
    QTest.keyClick(tree, Qt.Key.Key_Escape)
    assert not preview.isVisible()
    window.search.setText("尾部可查")
    assert window.selected_ids() == [IDS[0]]


def test_preview_dismissed_on_scope_change_scroll_click_reset_and_resize(window):
    tree = window.tree
    window.data["threads"].extend(dict(window.rows[IDS[3]], id=f"chat-{i}",
                                      name=str(i) + "这是一条会自动折行的会话标题" * 6) for i in range(24))
    window.loaded(window.data)
    window.scopes["chat"].click()
    tree.setCurrentItem(window.items["chat-23"])
    tree.scrollToBottom()
    QApplication.processEvents()
    rect = tree.visualItemRect(tree.currentItem())
    QTest.keyClick(tree, Qt.Key.Key_F2)
    preview = tree.preview
    assert preview.geometry().bottom() < tree.viewport().mapTo(window, rect.topLeft()).y()
    tree.verticalScrollBar().setValue(0)
    assert not preview.isVisible()
    pos = tree.visualItemRect(window.items["chat-0"]).center()
    hover(tree.viewport(), pos)
    assert preview.timer.isActive()
    window.render_tree()
    assert not preview.timer.isActive()
    tree.setCurrentItem(window.items["chat-0"])
    QTest.keyClick(tree, Qt.Key.Key_F2)
    assert preview.isVisible()
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=tree.visualItemRect(tree.currentItem()).center())
    assert not preview.isVisible()
    QTest.keyClick(tree, Qt.Key.Key_F2)
    window.resize(850, 640)
    QApplication.processEvents()
    assert not preview.isVisible()
    QTest.keyClick(tree, Qt.Key.Key_F2)
    window.scopes["project"].click()
    assert not preview.isVisible() and not preview.timer.isActive()


def test_selected_title_preview_stays_in_window_and_tracks_changes(window):
    title = "右侧显示完整的选中会话名称" * 3
    window.rows[IDS[0]]["name"] = title
    window.render_tree()
    QApplication.processEvents()
    selected = window.selection_label
    hover(selected)
    QTest.qWait(485)
    assert selected.preview.isVisible() and selected.preview.body.toPlainText() == title
    assert window.rect().contains(selected.preview.geometry())
    window.tree.setCurrentItem(window.items[IDS[3]])
    assert not selected.preview.isVisible()
    hover(selected)
    assert not selected.preview.timer.isActive()


def test_title_hover_cancels_on_leave_and_does_not_block_adjacent_sessions(window):
    tree = window.tree
    window.rows[IDS[0]]["name"] = "检查工具的长会话标题有没有遮挡下一条" * 3
    window.rows[IDS[3]]["name"] = "第二个会话的完整标题" * 6
    window.render_tree()
    QApplication.processEvents()
    first = tree.visualItemRect(window.items[IDS[0]]).center()
    second = tree.visualItemRect(window.items[IDS[3]]).center()
    hover(tree.viewport(), first)
    assert tree.preview.timer.isActive()
    QApplication.sendEvent(tree.viewport(), QEvent(QEvent.Type.Leave))
    assert not tree.preview.timer.isActive()
    hover(tree.viewport(), first)
    hover(tree.viewport(), second)
    QTest.qWait(475)
    assert tree.preview.isVisible()
    assert tree.preview.body.toPlainText() == window.rows[IDS[3]]["name"]
    assert tree.preview.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    QApplication.sendEvent(tree.viewport(), QEvent(QEvent.Type.Leave))
    assert not tree.preview.isVisible()


def test_compact_copy_feedback_clears_on_row_change_and_search_has_own_copy(window):
    window.resize(500, 640)
    window.detail_tab.click()
    window.copy_button.click()
    assert window.copy_button.isVisible() and "已复制" in window.copy_button.text()
    assert QApplication.clipboard().text() == IDS[0]
    window.focus_search()
    window.search.setText("独立任务")
    window.search.selectAll()
    QTest.keyClick(window.search, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert QApplication.clipboard().text() == "独立任务"
    assert window.copy_button.text() == "复制任务 ID"
    window.tree.setFocus()
    QTest.keyClick(window.tree, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert QApplication.clipboard().text() == IDS[3]


def test_extended_cwd_is_displayed_without_prefix(window):
    row = window.rows[IDS[0]]
    # Exercise wrapping even when the detail pane is wide enough for a short path.
    cwd = r"C:\Users\demo\Projects\Codex 工具" + r"\another-long-folder" * 5
    row["cwd"] = core.display_path("\\\\?\\" + cwd)
    row["rollout_path"] = (
        r"\\?\C:\Users\demo\.codex\sessions\2026\09\09"
        r"\rollout-2026-09-09T17-47-00-long-session-name.jsonl"
    )
    window.tree.setCurrentItem(window.items[IDS[0]])
    window.on_current(window.items[IDS[0]])
    assert not window.fields["cwd"].isVisible()
    window.more_button.click()
    # Showing the previously hidden paths can add a scrollbar and rewrap
    # both fields, so let the queued height adjustments finish.
    QTest.qWait(30)
    assert window.fields["cwd"].text() == cwd
    assert window.fields["rollout_path"].text() == (
        r"C:\Users\demo\.codex\sessions\2026\09\09"
        r"\rollout-2026-09-09T17-47-00-long-session-name.jsonl"
    )
    for key in ("cwd", "rollout_path"):
        field = window.fields[key]
        assert isinstance(field, PathDisplay)
        assert field.document().defaultTextOption().wrapMode() == QTextOption.WrapMode.WrapAnywhere
        layout = field.document().firstBlock().layout()
        assert layout.lineCount() >= 2
        assert layout.lineAt(0).textLength() > 2
        assert field.height() >= field.fontMetrics().lineSpacing() * 2
        assert field.height() >= field.heightForWidth(field.width())
        assert field.verticalScrollBar().maximum() == 0


def test_gui_preview_apply_worker_and_refresh(window, monkeypatch):
    monkeypatch.setattr(QDialog, 'exec', lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: QMessageBox.StandardButton.Ok)
    errors = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: errors.append(args[-1]))
    window.items[IDS[0]].setCheckState(0, Qt.CheckState.Checked)
    click_provider(window, 'wzh')
    assert window.target.choice == 'wzh'
    assert window.plan_box.isVisible()
    window.apply_button.click()
    wait_for_jobs(window)
    assert not errors
    assert window.last_result is not None, window.status.text()
    assert window.last_result['state'] == 'committed'
    assert window.rows[IDS[0]]['provider'] == 'wzh'
    assert not window.checked
    assert window.target.choice is None


def test_row_pointer_keyboard_and_clear_without_rebuild(window):
    tree = window.tree
    row = window.items[IDS[3]]
    tree.scrollToItem(row)
    QApplication.processEvents()
    rect = tree.visualItemRect(row)
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert window.current_row()["id"] == IDS[3]
    assert not window.checked
    assert window.selected_ids() == [IDS[3]]
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(rect.left() + 17, rect.center().y()))
    assert window.checked == {IDS[3]}
    QTest.keyClick(tree, Qt.Key.Key_Space)
    assert not window.checked and not window.selected_ids()
    tree.setCurrentItem(row)
    QTest.keyClick(tree, Qt.Key.Key_Space)
    window.clear_button.click()
    assert window.items[IDS[3]] is row
    assert row.checkState(0) == Qt.CheckState.Unchecked
    assert not window.selected_ids()
    assert not can_preview(window, "seu")
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert window.selected_ids() == [IDS[3]]


def click_session(window, tid, *, box=False, modifier=Qt.KeyboardModifier.NoModifier):
    tree = window.tree
    row = window.items[tid]
    tree.scrollToItem(row)
    QApplication.processEvents()
    rect = tree.visualItemRect(row)
    pos = QPoint(rect.left() + 17, rect.center().y()) if box else rect.center()
    assert tree.viewport().rect().contains(pos)
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, modifier, pos)


def click_project(window, folder):
    tree = window.tree
    rect = tree.visualItemRect(folder)
    pos = QPoint(rect.left() + 17, rect.center().y())
    assert tree.viewport().rect().contains(pos)
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=pos)


def test_project_checkbox_includes_older_sessions_and_keeps_folder_collapsed(window):
    window.tree.setAnimated(False)
    older = {f"old-{i}" for i in range(8)}
    window.data["threads"].extend(dict(window.rows[IDS[0]], id=tid) for tid in sorted(older))
    window.loaded(window.data)
    folder = window.items[IDS[0]].parent()
    assert "old-7" not in window.items
    click_session(window, IDS[0], box=True)
    assert folder.checkState(0) == Qt.CheckState.PartiallyChecked
    folder.setExpanded(False)
    click_project(window, folder)
    assert not folder.isExpanded()
    assert window.checked == older | {IDS[0]}
    assert folder.checkState(0) == Qt.CheckState.Checked
    assert window.select_all.checkState() == Qt.CheckState.PartiallyChecked
    folder.setExpanded(True)
    window.show_more("project-1")
    assert window.items["old-7"].checkState(0) == Qt.CheckState.Checked
    window.tree.setCurrentItem(window.items[IDS[0]].parent())
    QTest.keyClick(window.tree, Qt.Key.Key_Space)
    assert not window.checked and not window.selected_ids()


def test_select_all_respects_scope_filters_and_preserves_other_checks(window):
    window.agents.click()
    click_session(window, IDS[3], box=True)
    window.scopes["project"].click()
    assert window.select_all.checkState() == Qt.CheckState.Unchecked
    window.select_all.click()
    assert window.checked == {IDS[0], IDS[1], IDS[3]}
    window.provider_filter.setCurrentIndex(window.provider_filter.findData("seu"))
    assert window.select_all.checkState() == Qt.CheckState.Checked
    folder = window.items[IDS[1]].parent()
    click_project(window, folder)
    assert window.checked == {IDS[0], IDS[3]}
    assert folder.checkState(0) == Qt.CheckState.Unchecked
    window.provider_filter.setCurrentIndex(0)
    assert window.select_all.checkState() == Qt.CheckState.PartiallyChecked
    QTest.mouseClick(window.select_all, Qt.MouseButton.LeftButton)
    assert window.checked == {IDS[0], IDS[1], IDS[3]}
    assert window.select_all.checkState() == Qt.CheckState.Checked
    window.select_all.click()
    assert window.checked == {IDS[3]}
    window.scopes["chat"].click()
    window.select_all.click()
    assert not window.checked and not window.selected_ids()
    assert not can_preview(window, "openai")


def test_select_all_skips_invalid_rows_and_disables_empty_groups(window):
    window.rows[IDS[0]]["error"] = core.MISSING_FILE
    window.data["threads"].append(dict(window.rows[IDS[3]], id="remote", error="仅支持本机会话"))
    window.loaded(window.data)
    folder = window.items[IDS[0]].parent()
    assert not folder.flags() & Qt.ItemFlag.ItemIsUserCheckable
    click_project(window, folder)
    assert not window.checked
    window.select_all.click()
    assert window.checked == {IDS[3]}
    assert window.select_all.checkState() == Qt.CheckState.Checked
    window.scopes["project"].click()
    assert not window.select_all.isEnabled()
    window.search.setText("无匹配结果")
    assert not window.select_all.isEnabled() and window.checked == {IDS[3]}


def test_select_all_shortcut_and_pending_search(window):
    window.data["threads"].extend(dict(window.rows[IDS[0]], id=f"row-{i}") for i in range(260))
    window.loaded(window.data)
    window.search.setFocus()
    window.search.setText("独立任务")
    assert window.search_timer.isActive()
    QTest.keyClick(window.search, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert window.search.selectedText() == "独立任务" and not window.checked
    window.select_all.click()
    assert window.checked == {IDS[3]} and not window.search_timer.isActive()
    window.search.clear()
    window.tree.setFocus()
    QApplication.processEvents()
    for _ in range(2):
        QTest.keyClick(window.tree, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        assert len(window.checked) == 262
    window.clear_button.click()
    assert not window.checked and window.select_all.checkState() == Qt.CheckState.Unchecked


def test_filtered_project_selection_previews_only_matching_sessions(window, monkeypatch):
    before = snapshot(window.home)
    window.agents.click()
    window.search.setText("优化本地")
    click_project(window, window.items[IDS[0]].parent())
    assert window.checked == {IDS[0]}
    window.search.clear()
    assert window.items[IDS[0]].parent().checkState(0) == Qt.CheckState.PartiallyChecked
    previews = []
    monkeypatch.setattr(window, "show_preview", previews.append)
    click_provider(window, "wzh")
    window.details_button.click()
    wait_for_jobs(window)
    assert [entry["id"] for entry in previews[0]["entries"]] == [IDS[0]]
    assert snapshot(window.home) == before


def test_direct_checks_ctrl_click_browsing_and_escape(window):
    click_session(window, IDS[3], box=True)
    assert window.checked == {IDS[3]}
    click_session(window, IDS[0])
    assert window.fields["id"].text() == IDS[0] and window.selected_ids() == [IDS[3]]
    assert window.detail_title.isVisible() and window.clear_button.isVisible()
    click_session(window, IDS[0], modifier=Qt.KeyboardModifier.ControlModifier)
    assert window.checked == {IDS[0], IDS[3]}
    click_session(window, IDS[3], modifier=Qt.KeyboardModifier.ControlModifier)
    assert window.checked == {IDS[0]}
    window.scopes["chat"].click()
    assert "1 个被筛选隐藏" in window.selection_label.text()
    QTest.keyClick(window.tree, Qt.Key.Key_F2)
    QTest.keyClick(window.tree, Qt.Key.Key_Escape)
    assert window.checked == {IDS[0]}
    QTest.keyClick(window.tree, Qt.Key.Key_Escape)
    assert not window.selected_ids() and not window.clear_button.isVisible()
    assert not can_preview(window, "openai")


def test_shift_range_skips_unavailable_and_collapsed_rows(window):
    window.tree.setAnimated(False)
    sample = window.rows[IDS[0]]
    window.data["threads"].extend([
        dict(sample, id="missing", error=core.MISSING_FILE),
        dict(sample, id="extra"),
        dict(sample, id="collapsed", project_id="second", project_name="另一个项目"),
    ])
    window.loaded(window.data)
    window.items["collapsed"].parent().setExpanded(False)
    click_session(window, IDS[0], box=True)
    click_session(window, IDS[3], modifier=Qt.KeyboardModifier.ShiftModifier)
    assert window.checked == {IDS[0], "extra", IDS[3]}
    click_session(window, "extra", box=True)
    click_session(window, IDS[0], box=True, modifier=Qt.KeyboardModifier.ShiftModifier)
    assert window.checked == {IDS[0], "extra", IDS[3]}
    click_session(window, "missing", box=True)
    assert window.current_row()["id"] == "missing"
    assert window.checked == {IDS[0], "extra", IDS[3]}


def test_compact_check_double_click_does_not_open_detail(window):
    window.resize(500, 560)
    click_session(window, IDS[0], box=True)
    rect = window.tree.visualItemRect(window.items[IDS[0]])
    QTest.mouseDClick(window.tree.viewport(), Qt.MouseButton.LeftButton,
                      pos=QPoint(rect.left() + 17, rect.center().y()))
    assert window.browser.isVisible() and window.checked == {IDS[0]}


def test_refresh_losing_last_check_does_not_target_another_session(window):
    click_session(window, IDS[3], box=True)
    click_session(window, IDS[0])
    window.rows[IDS[3]]["error"] = core.MISSING_FILE
    window.loaded(window.data)
    assert not window.checked and not window.selected_ids()
    assert not can_preview(window, "seu")
    click_session(window, IDS[0])
    assert window.selected_ids() == [IDS[0]]


def test_compact_tabs_keep_target_selection_and_focus(window):
    window.items[IDS[0]].setCheckState(0, Qt.CheckState.Checked)
    window.resize(500, 640)
    QApplication.processEvents()
    assert window.tabs.isVisible() and window.browser.isVisible()
    assert not window.detail.isVisible()
    assert window.tree.viewport().height() >= 150
    assert window.target.width() > 110
    window.detail_tab.click()
    QApplication.processEvents()
    assert not window.browser.isVisible() and window.detail.isVisible()
    assert window.fields["id"].text() == IDS[0]
    assert window.target.isVisible()
    window.focus_search()
    assert window.browser.isVisible() and not window.detail.isVisible()
    window.resize(1180, 840)
    QApplication.processEvents()
    assert window.browser.isVisible() and window.detail.isVisible()
    assert window.checked == {IDS[0]} and can_preview(window, "wzh")
    assert not can_preview(window, "openai")


def test_switches_empty_results_and_error_refresh(window):
    assert window.archived.isVisible()
    QTest.mouseClick(window.archived, Qt.MouseButton.LeftButton)
    assert IDS[2] in window.items
    QTest.qWait(220)
    assert window.archived.position == 1
    window.items[IDS[0]].setCheckState(0, Qt.CheckState.Checked)
    window.search.setText("没有这样的会话")
    assert window.empty.isVisible() and not window.tree.isVisible()
    assert not window.check_button.isEnabled()
    assert window.checked == {IDS[0]}
    window.rows[IDS[0]]["error"] = "会话文件缺失"
    window.loaded(window.data)
    assert not window.checked
    window.search.clear()
    assert not window.items[IDS[0]].flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert not can_preview(window, "wzh")


def test_large_search_coalesces_and_preserves_matching_children(window):
    data = window.data
    data["threads"].extend(dict(data["threads"][0], id=f"x-{i}") for i in range(260))
    window.loaded(data)
    window.agents.setChecked(True)
    window.search.setText("检查")
    window.search.setText("子会话")
    assert window.search_timer.isActive()
    QTest.qWait(200)
    assert set(window.items) == {IDS[1]}
    assert window.items[IDS[1]].parent().parent() is None
    window.search.clear()
    assert window.items[IDS[1]].parent() == window.items[IDS[0]]


def test_chat_scope_merges_unassigned_without_mutating_catalog(window):
    data = window.data
    row = dict(window.rows[IDS[3]], id="unassigned", name="未分组的记录", project_name="未归属项目")
    data["threads"].append(row)
    # A real project named like a virtual category must remain a project.
    data["projects"][0]["name"] = "聊天"
    window.loaded(data)
    assert window.items[IDS[0]].parent() is not None
    assert window.items[IDS[3]].parent() is None
    assert window.items["unassigned"].parent() is None
    window.scopes["chat"].click()
    assert set(window.items) == {IDS[3], "unassigned"}
    assert window.fields["project_name"].text() == "聊天"
    window.search.setText("未分组")
    assert window.selected_ids() == ["unassigned"]
    window.scopes["project"].click()
    assert window.empty.isVisible()
    assert window.selected_ids() == []
    window.search.clear()
    assert set(window.items) == {IDS[0]}
    assert row["project_name"] == "未归属项目" and row["project_id"] is None


def test_folder_click_remembered_and_search_temporarily_expands(window):
    tree = window.tree
    tree.setAnimated(False)
    folder = window.items[IDS[0]].parent()
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=tree.visualItemRect(folder).center())
    assert not folder.isExpanded()
    assert not window.selected_ids()
    window.search.setText("优化本地")
    assert window.items[IDS[0]].parent().isExpanded()
    assert window.selected_ids() == [IDS[0]]
    window.search.clear()
    assert not window.items[IDS[0]].parent().isExpanded()
    window.scopes["chat"].click()
    window.scopes["project"].click()
    assert not window.items[IDS[0]].parent().isExpanded()


def test_single_click_previews_only_active_without_writing(window, monkeypatch):
    dialogs = []
    def cancel(dialog):
        dialogs.append([widget.text() for widget in dialog.findChildren(QLabel)])
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog, "exec", cancel)
    before = snapshot(window.home)
    window.scopes["chat"].click()
    assert not window.checked
    assert not can_preview(window, "wzh")
    click_provider(window, "wzh")
    assert window.target.choice is None and window.worker is None
    click_provider(window, "openai")
    assert window.target.choice == "openai" and not dialogs and window.worker is None
    window.details_button.click()
    wait_for_jobs(window)
    assert len(dialogs) == 1
    message = "\n".join(dialogs[0])
    assert IDS[3] in message and IDS[0] not in message
    assert "wzh" in message and "openai" in message and "独立任务" in message
    assert snapshot(window.home) == before
    assert not core.operations(window.home)


def test_single_without_checkbox_applies_and_restores_only_chat(window, monkeypatch):
    before = snapshot(window.home)
    monkeypatch.setattr(QDialog, "exec", lambda _: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    window.scopes["chat"].click()
    assert window.selected_ids() == [IDS[3]]
    assert not window.checked
    click_provider(window, "seu")
    window.apply_button.click()
    wait_for_jobs(window)
    assert window.last_result["state"] == "committed"
    assert window.rows[IDS[3]]["provider"] == "seu"
    assert window.rows[IDS[0]]["provider"] == "openai"
    assert window.selected_ids() == [IDS[3]]
    assert not can_preview(window, "seu")
    core.restore(window.home, window.last_result["id"])
    assert snapshot(window.home) == before


def test_batch_across_scopes_never_falls_back_to_active_row(window, monkeypatch):
    previews = []
    def cancel(dialog):
        table = dialog.findChild(QTableWidget)
        previews.append([table.item(i, 4).text() for i in range(table.rowCount())])
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog, "exec", cancel)
    window.tree.setCurrentItem(window.items[IDS[0]])
    QTest.keyClick(window.tree, Qt.Key.Key_Space)
    assert window.checked == {IDS[0]} and window.clear_button.isVisible()
    window.scopes["chat"].click()
    assert "1 个被筛选隐藏" in window.selection_label.text()
    assert window.selected_ids() == [IDS[0]]
    QTest.keyClick(window.tree, Qt.Key.Key_Space)
    assert window.checked == {IDS[0], IDS[3]}
    click_provider(window, "wzh")
    assert "1 个已在使用" in window.plan_summary.text()
    assert "被筛选隐藏" in window.plan_note.text()
    window.apply_button.click()
    wait_for_jobs(window)
    assert previews == [[IDS[0], IDS[3]]]
    window.clear_button.click()
    assert not window.selected_ids()
    click_provider(window, "seu")
    assert window.target.choice is None and window.worker is None
    click_session(window, IDS[3])
    assert not window.checked
    assert window.selected_ids() == [IDS[3]]


def test_provider_search_keyboard_and_disabled_current(window):
    data = window.data
    data["providers"].extend([
        {"name": "Internal Studio", "id": "studio-test"},
        {"name": "Another Studio", "id": "another"},
        {"name": "Studio", "id": "Studio"},
    ])
    window.loaded(data)
    assert window.provider_search.isVisible()
    requested = []
    window.target.requested.disconnect()
    window.target.requested.connect(requested.append)
    window.provider_search.setText("STUDIO-test")
    assert [key for key in window.target.providers if can_preview(window, key)] == ["studio-test"]
    window.provider_search.setFocus()
    QTest.keyClick(window.provider_search, Qt.Key.Key_Return)
    QTest.keyClick(window.target, Qt.Key.Key_Return)
    assert window.target.choice == "studio-test" and requested == []
    QTest.keyClick(window.target, Qt.Key.Key_Return)
    assert requested == ["studio-test"]
    window.provider_search.setText("找不到")
    assert window.no_providers.isVisible()
    window.provider_search.clear()
    click_provider(window, "openai")
    assert window.target.choice == "studio-test"
    click_provider(window, "another")
    assert window.target.choice == "another"


def test_search_pending_prevents_stale_preview(window):
    data = window.data
    data["threads"].extend(dict(data["threads"][0], id=f"x-{i}") for i in range(260))
    window.loaded(data)
    window.search.setText("独立任务")
    window.make_preview("seu")
    assert window.worker is None
    assert window.selected_ids() == [IDS[3]]


def test_recent_projects_expand_and_search_past_the_limit(window):
    data = window.data
    data["threads"].extend(dict(window.rows[IDS[0]], id=f"older-{i}", name=f"History {i}") for i in range(15))
    window.loaded(data)
    tree = window.tree
    tree.setAnimated(False)
    folder = window.items[IDS[0]].parent()
    assert folder.childCount() == 6 and "older-14" not in window.items
    more = folder.child(5)
    assert "16" in more.text(0)
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=tree.visualItemRect(more).center())
    assert "older-14" in window.items
    assert not window.checked
    last = window.items["older-14"]
    last.setCheckState(0, Qt.CheckState.Checked)
    tree.setCurrentItem(last.parent().child(16))
    QTest.keyClick(tree, Qt.Key.Key_Return)
    assert "older-14" not in window.items
    assert window.selected_ids() == ["older-14"]
    assert "1 个未展开" in window.selection_label.text()
    window.search.setText("History 14")
    assert set(window.items) == {"older-14"}
    assert window.items["older-14"].checkState(0) == Qt.CheckState.Checked
    window.search.clear()
    window.scopes["project"].click()
    assert "older-14" in window.items


def test_invalid_and_pending_state_block_single_and_batch(window):
    window.pending_ops = [{"id": "pending"}]
    window.update_selection()
    click_provider(window, "seu")
    assert window.worker is None
    window.pending_ops.clear()
    window.rows[IDS[0]]["error"] = "会话文件缺失"
    window.loaded(window.data)
    window.tree.setCurrentItem(window.items[IDS[0]])
    assert window.current_provider.text() == "会话文件缺失"
    assert not window.selected_ids()
    assert not can_preview(window, "wzh")
    QTest.keyClick(window.tree, Qt.Key.Key_Space)
    assert not window.checked
    window.make_preview("seu")
    assert window.worker is None


def test_colliding_names_and_provider_ids_use_stable_ids(window):
    data = window.data
    data["providers"][1]["name"] = data["providers"][2]["name"] = "Shared"
    window.loaded(data)
    chosen = []
    window.target.chosen.connect(chosen.append)
    click_provider(window, "wzh")
    click_provider(window, "seu")
    assert chosen == ["wzh", "seu"]


def test_inline_confirm_commits_without_dialog_when_safe(window, monkeypatch):
    window.data["running"] = []
    window.update_banner()
    dialogs = []
    monkeypatch.setattr(QDialog, "exec", lambda self: dialogs.append(self) or QDialog.DialogCode.Rejected)
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    click_session(window, IDS[0], box=True)
    click_session(window, IDS[3], box=True)
    assert "1 条在用" in window.target.providers["wzh"].data(Qt.ItemDataRole.AccessibleDescriptionRole)
    click_provider(window, "wzh")
    assert window.plan_box.isVisible()
    assert "将 1 个会话切换到 WZH API，1 个已在使用" == window.plan_summary.text()
    window.apply_button.click()
    wait_for_jobs(window)
    assert not dialogs
    assert window.last_result["state"] == "committed"
    assert window.rows[IDS[0]]["provider"] == "wzh"


def test_only_provider_actions_and_config_auto_reload(window, monkeypatch):
    cfg = window.home / "config.toml"
    cfg.write_text('model_provider = "openai"\n', encoding="utf-8")
    window.reload_providers()
    assert window.only_current.isVisible()
    assert window.config_button.isVisible() and window.template_button.isVisible()
    opened = []
    monkeypatch.setattr("provider_switcher.gui.QDesktopServices.openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    window.config_button.click()
    assert len(opened) == 1 and os.path.normpath(opened[0]) == str(cfg)
    window.template_button.click()
    text = QApplication.clipboard().text()
    assert "[model_providers.my-provider]" in text and "env_key" in text
    assert window.template_button.text() == "已复制模板"
    # 编辑中途语法错误时不清空现有列表。
    cfg.write_text('[model_providers.broken\n', encoding="utf-8")
    window.reload_providers()
    assert window.configured_providers == {"openai"}
    assert "暂时无法读取" in window.status.text()
    # 保存有效配置后自动刷新出新服务商。
    cfg.write_text('[model_providers.studio]\nname = "Studio API"\n', encoding="utf-8")
    window.reload_providers()
    assert "studio" in window.target.providers
    assert not window.only_current.isVisible()


def test_unconfigured_providers_are_shown_disabled_and_readonly(window):
    window.data["providers"] = window.data["providers"][:1]
    window.loaded(window.data)
    # 历史会话中的 wzh 和 seu 会以灰色未配置项展示，但不可选为目标。
    assert "wzh" in window.target.providers and "seu" in window.target.providers
    assert not can_preview(window, "wzh") and not can_preview(window, "seu")
    assert "未配置" in window.target.providers["wzh"].data(Qt.ItemDataRole.AccessibleDescriptionRole)
    assert window.only_current.isVisible()
    click_provider(window, "wzh")
    assert window.target.choice is None
    window.scopes["chat"].click()
    assert "当前使用，未配置" in window.target.providers["wzh"].data(Qt.ItemDataRole.AccessibleDescriptionRole)
    assert can_preview(window, "openai") and not can_preview(window, "wzh")


def test_context_menu_switches_session_and_project_with_undo_toast(window):
    before = snapshot(window.home)
    window.data["running"] = []
    window.update_banner()
    # 右键单个会话：切换并验证就近撤销提示条。
    menu = window.build_tree_menu(window.items[IDS[0]])
    assert menu is not None
    sub = menu.actions()[0].menu()
    assert sub.title() == "切换到"
    openai_act = next(a for a in sub.actions() if "OpenAI" in a.text())
    wzh_act = next(a for a in sub.actions() if "WZH" in a.text())
    assert not openai_act.isEnabled() and wzh_act.isEnabled()
    wzh_act.trigger()
    wait_for_jobs(window)
    assert window.rows[IDS[0]]["provider"] == "wzh"
    assert window.toast.isVisible() and window.undo_button.isVisible()
    # 点击撤销条直接恢复，且完全回到初始快照。
    window.undo_button.click()
    wait_for_jobs(window)
    assert window.rows[IDS[0]]["provider"] == "openai"
    assert window.toast.isVisible() and not window.undo_button.isVisible()
    assert snapshot(window.home) == before
    window.toast_close.click()
    assert not window.toast.isVisible()
    # 右键项目文件夹：批量切换该项目下所有会话。
    folder = window.items[IDS[0]].parent()
    project_menu = window.build_tree_menu(folder)
    project_sub = project_menu.actions()[0].menu()
    assert "项目" in project_sub.title()
    next(a for a in project_sub.actions() if "SEU" in a.text()).trigger()
    wait_for_jobs(window)
    assert window.rows[IDS[0]]["provider"] == "seu"
    # 勾选多条后右键其中一条：作用域自动覆盖全部已勾选会话。
    click_session(window, IDS[0], box=True)
    click_session(window, IDS[3], box=True)
    batch_menu = window.build_tree_menu(window.items[IDS[0]])
    assert "已选 2 个会话" in batch_menu.actions()[0].menu().title()


def test_subagent_cycle_and_cross_group_links_do_not_hide_rows(window):
    window.rows[IDS[0]]["parent_id"] = IDS[1]
    window.rows[IDS[3]]["parent_id"] = IDS[0]
    window.agents.setChecked(True)
    assert window.items[IDS[3]].parent() is None
    for tid in [IDS[0], IDS[1]]:
        parent = window.items[tid].parent()
        if parent.parent():
            parent = parent.parent()
        assert "项目 · 中文路径" in parent.text(0)


def test_scope_switch_returns_to_last_session_and_keeps_no_implicit_batch(window):
    data = window.data
    data["threads"].append(dict(window.rows[IDS[3]], name="另一条聊天", id="chat2"))
    window.loaded(data)
    window.scopes["chat"].click()
    window.tree.setCurrentItem(window.items["chat2"])
    window.scopes["project"].click()
    assert window.selected_ids() == [IDS[0]]
    window.scopes["chat"].click()
    assert window.selected_ids() == ["chat2"]
    assert not window.checked


def test_single_confirmation_esc_and_long_fields(window):
    before = snapshot(window.home)
    plan = core.preview(window.home, [IDS[0]], "wzh")
    entry = plan["entries"][0]
    entry["name"] = "long-unbroken-title" * 20
    entry["after_provider"] = "long-provider-" * 12
    seen = []

    def dismiss():
        dialog = QApplication.activeModalWidget()
        seen.append((dialog.width(), dialog.height(), [f.text() for f in dialog.findChildren(PathDisplay)]))
        QTest.keyClick(dialog, Qt.Key.Key_Escape)

    QTimer.singleShot(50, dismiss)
    window.show_preview(plan)
    assert len(seen) == 1 and seen[0][0] <= 520 and seen[0][1] <= 550
    assert entry["name"] in seen[0][2]
    assert window.worker is None
    assert snapshot(window.home) == before


def test_only_provider_gives_setup_hint_and_retired_session_can_migrate(window):
    window.data["providers"] = window.data["providers"][:1]
    window.loaded(window.data)
    assert window.only_current.isVisible()
    assert not can_preview(window, "openai")
    window.scopes["chat"].click()
    assert can_preview(window, "openai")
    assert not window.only_current.isVisible()
    assert "已移除" in window.current_provider.text()


def test_missing_file_grey_and_filter_keeps_children_and_remote_records(window):
    # Remove one synthetic rollout while retaining its local child and database entry.
    (window.home / "sessions" / (IDS[0] + ".jsonl")).unlink()
    data = core.catalog(window.home)
    data["threads"].append(dict(window.rows[IDS[3]], id="remote", error="仅支持本机会话"))
    before = snapshot(window.home)
    window.loaded(data)
    window.agents.setChecked(True)
    window.tree.setAnimated(False)
    window.tree.setCurrentItem(window.items[IDS[3]])
    QApplication.processEvents()
    item = window.items[IDS[0]]
    assert not item.flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert core.MISSING_FILE in item.toolTip(0)
    rect = window.tree.visualItemRect(item)
    pix = window.tree.viewport().grab()
    dpr = pix.devicePixelRatio()
    color = pix.toImage().pixelColor(int(rect.center().x() * dpr), int((rect.top() + 5) * dpr))
    assert color.name() in {"#eff1f4", "#e6e9ee"}
    window.tree.setCurrentItem(item)
    assert window.fields["check"].text() == core.MISSING_FILE
    assert not window.selected_ids()
    window.hide_missing.click()
    assert set(window.items) == {IDS[1], IDS[3], "remote"}
    assert window.items[IDS[1]].parent().text(0) == "项目 · 中文路径"
    assert window.scopes["all"].text().endswith("3")
    assert window.scopes["project"].text().endswith("1")
    assert window.scopes["chat"].text().endswith("2")
    assert window.agents.isChecked() and window.hide_missing.isChecked()
    window.search.setText("优化本地")
    assert window.empty.isVisible()
    window.hide_missing.click()
    assert set(window.items) == {IDS[0]}
    assert snapshot(window.home) == before


def test_hide_missing_empty_reset_and_recent_limit(window):
    data = window.data
    for row in data["threads"]:
        row["error"] = core.MISSING_FILE
    window.loaded(data)
    window.hide_missing.setChecked(True)
    assert not window.items and window.empty.isVisible() and window.reset_button.isVisible()
    assert not window.selected_ids() and not can_preview(window, "wzh")
    window.reset_button.click()
    assert not window.hide_missing.isChecked() and window.hide_missing.position == 0
    assert set(window.items) == {IDS[0], IDS[3]}
    data["threads"].extend(dict(window.rows[IDS[0]], id=f"good-{i}", error="") for i in range(8))
    window.loaded(data)
    window.hide_missing.click()
    assert len(window.items) == 5 and "good-4" in window.items
    assert window.scopes["all"].text().endswith("8")
    window.scopes["project"].click()
    assert len(window.items) == 8
    window.scopes["chat"].click()
    assert window.empty.isVisible()


def test_hide_missing_persists_without_touching_actual_settings(window, monkeypatch, tmp_path):
    from provider_switcher import gui
    settings = QSettings(str(tmp_path / "ui.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(gui, "QSettings", lambda *_: settings)
    first = MainWindow(window.home, autoload=False)
    first.hide_missing.click()
    first.close()
    second = MainWindow(window.home, autoload=False)
    assert second.hide_missing.isChecked() and second.hide_missing.position == 1
    second.close()
    untracked = MainWindow(window.home, autoload=False, persist_settings=False)
    assert not untracked.hide_missing.isChecked()
    untracked.close()
    assert settings.value("hideMissing", False, type=bool)


def test_compact_filters_fit_and_keep_selected_session_visible(window):
    window.tree.setCurrentItem(window.items[IDS[3]])
    window.resize(500, 640)
    QApplication.processEvents()
    assert window.tree.viewport().height() >= 100
    assert window.tree.viewport().rect().contains(window.tree.visualItemRect(window.items[IDS[3]]))
    for toggle in (window.agents, window.archived, window.hide_missing):
        assert toggle.isVisible()
        assert toggle.width() >= toggle.sizeHint().width()
    combo = window.provider_filter
    assert combo.isVisible()
    assert combo.width() >= combo.fontMetrics().horizontalAdvance(combo.currentText()) + 42
    assert window.exit_button.width() == window.exit_button.sizeHint().width()


DESKTOP = processes.Target(42, r"C:\WindowsApps\OpenAI.Codex_1\app\ChatGPT.exe", 100)
CLI = processes.Target(43, r"C:\.codex\bin\codex.exe", 101)


def test_exit_shortcut_cancel_default_and_escape_leave_data_unchanged(window, monkeypatch):
    before = snapshot(window.home)
    calls = []
    monkeypatch.setattr(processes, "scan", lambda: processes.Inventory((DESKTOP, CLI), ()))
    monkeypatch.setattr(processes, "stop", lambda *a, **kw: calls.append("unexpected stop"))
    original = QDialog.exec

    def dismiss(dialog):
        calls.append([w.text() for w in dialog.findChildren(QPushButton) if w.isDefault()])
        QTimer.singleShot(25, lambda: QTest.keyClick(dialog, Qt.Key.Key_Return if len(calls) == 1 else Qt.Key.Key_Escape))
        return original(dialog)

    monkeypatch.setattr(ExitDialog, "exec", dismiss)
    assert window.exit_button.isVisible() and window.exit_shortcut.isEnabled()
    window.activateWindow()
    window.tree.setFocus()
    QTest.qWait(30)
    QTest.keyClick(window.tree, Qt.Key.Key_Q, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    assert window.worker is not None and not window.exit_shortcut.isEnabled()
    wait_for_jobs(window)
    window.exit_button.click()
    wait_for_jobs(window)
    assert calls == [["取消"], ["取消"]]
    assert window.exit_button.isVisible()
    assert snapshot(window.home) == before


def test_exit_graceful_force_reviews_survivors_only_and_refreshes(window, monkeypatch):
    before = snapshot(window.home)
    reopened = processes.Target(CLI.pid, CLI.path, CLI.started + 1)
    initial = processes.Inventory((DESKTOP, CLI), ())
    remaining = processes.Inventory((DESKTOP, reopened), ("chatgpt.exe",))
    calls, prompts = [], []
    monkeypatch.setattr(processes, "scan", lambda: initial)

    def confirm(dialog):
        prompts.append(" ".join(w.text() for w in dialog.findChildren(QLabel)))
        return QDialog.DialogCode.Accepted

    def stop(targets, *, force):
        calls.append((targets, force))
        return processes.Inventory((), ()) if force else remaining

    monkeypatch.setattr(ExitDialog, "exec", confirm)
    monkeypatch.setattr(processes, "stop", stop)
    window.items[IDS[3]].setCheckState(0, Qt.CheckState.Checked)
    window.exit_button.click()
    wait_for_jobs(window)
    assert calls == [((DESKTOP, CLI), False), ((DESKTOP,), True)]
    assert "请求桌面端正常退出" in prompts[0] and "codex.exe" in prompts[0]
    assert "强制结束" in prompts[1] and "codex.exe" not in prompts[1] and "另有 2 个" in prompts[1]
    assert not window.exit_button.isVisible() and not window.exit_shortcut.isEnabled()
    assert "可离线切换" in window.banner.text()
    assert window.checked == {IDS[3]}
    assert snapshot(window.home) == before and not core.operations(window.home)


def test_exit_declining_force_keeps_guard_and_does_not_retry(window, monkeypatch):
    calls = []
    inventory = processes.Inventory((DESKTOP, CLI), ())
    monkeypatch.setattr(processes, "scan", lambda: inventory)
    monkeypatch.setattr(processes, "stop", lambda targets, force: calls.append(force) or inventory)
    choices = iter((QDialog.DialogCode.Accepted, QDialog.DialogCode.Rejected))
    monkeypatch.setattr(ExitDialog, "exec", lambda _: next(choices))
    window.request_exit()
    wait_for_jobs(window)
    assert calls == [False]
    assert window.exit_button.isVisible() and "运行中" in window.banner.text()


def test_exit_cli_only_requires_explicit_force_and_reports_restart(window, monkeypatch):
    events = []
    monkeypatch.setattr(processes, "scan", lambda: processes.Inventory((CLI,), ()))
    def confirm(dialog):
        events.append([w.text() for w in dialog.findChildren(QPushButton)])
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ExitDialog, "exec", confirm)
    monkeypatch.setattr(processes, "stop", lambda targets, force: events.append(force) or processes.Inventory((CLI,), ()))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: events.append(args[-1]))
    window.request_exit()
    wait_for_jobs(window)
    assert events[0] == ["取消", "强制结束"] and events[1] is True
    assert "自动重启" in events[2]
    assert window.exit_shortcut.isEnabled()
    assert len(events) == 3


def test_exit_unrecognized_or_failed_scan_does_not_offer_force(window, monkeypatch):
    warnings, unsafe = [], []
    monkeypatch.setattr(processes, "scan", lambda: processes.Inventory((), ("chatgpt.exe",)))
    monkeypatch.setattr(processes, "stop", lambda *args, **kw: unsafe.append("stop"))
    monkeypatch.setattr(ExitDialog, "exec", lambda _: unsafe.append("dialog"))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args[-1]))
    window.request_exit()
    wait_for_jobs(window)
    assert "chatgpt.exe" in warnings[-1]
    def fail():
        raise core.SwitchError("无法检查进程")
    monkeypatch.setattr(processes, "scan", fail)
    window.request_exit()
    wait_for_jobs(window)
    assert warnings[-1] == "无法检查进程"
    assert "请刷新" in window.banner.text()
    assert not window.exit_shortcut.isEnabled() and window.exit_button.isHidden()
    assert not unsafe
