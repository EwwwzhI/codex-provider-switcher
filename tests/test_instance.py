"""Use isolated event names so these tests never activate a user's running GUI."""
import os
import subprocess
import sys
import uuid

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from provider_switcher.gui import MainWindow
from provider_switcher.instance import activate_existing, single_instance


pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows desktop activation")


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def name():
    return "Local\\ProviderSwitcher.Test." + uuid.uuid4().hex


def test_other_process_wakes_primary_before_event_loop_and_releases_on_close(app, name):
    child = """
from provider_switcher.instance import single_instance
import sys
with single_instance(sys.argv[1]) as notifier:
    assert notifier is None
"""
    wakes = []
    with single_instance(name) as primary:
        assert primary.isEnabled()
        primary.activated.connect(lambda: wakes.append(True))
        for i in range(2):
            subprocess.run([sys.executable, "-c", child, name], check=True, timeout=15)
            for _ in range(100):
                QTest.qWait(10)
                if len(wakes) > i:
                    break
            assert len(wakes) == i + 1
    with single_instance(name) as restarted:
        assert restarted.isEnabled()


def test_abrupt_exit_leaves_no_stale_instance(app, name):
    child = """
from PySide6.QtWidgets import QApplication
from provider_switcher.instance import single_instance
import os, sys
app = QApplication([])
with single_instance(sys.argv[1]) as primary:
    assert primary.isEnabled()
    os._exit(17)
"""
    result = subprocess.run([sys.executable, "-c", child, name], timeout=15)
    assert result.returncode == 17
    with single_instance(name) as restarted:
        assert restarted.isEnabled()


@pytest.mark.parametrize("maximized", [False, True])
def test_restore_keeps_geometry_mode_and_search(app, home, maximized):
    window = MainWindow(home, autoload=False, persist_settings=False)
    try:
        window.search.setText("保留原搜索")
        if maximized:
            window.showMaximized()
        else:
            window.show()
        window.showMinimized()
        app.processEvents()
        assert window.isMinimized()
        activate_existing(window)
        app.processEvents()
        assert window.isVisible() and not window.isMinimized()
        assert window.isMaximized() == maximized
        assert window.search.text() == "保留原搜索"
    finally:
        window.close()


def test_existing_confirmation_is_activated_without_accepting(app, home, monkeypatch):
    window = MainWindow(home, autoload=False, persist_settings=False)
    window.show()
    dialog = QDialog(window)
    dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
    calls = []
    monkeypatch.setattr(dialog, "activateWindow", lambda: calls.append("activate"))
    dialog.show()
    try:
        app.processEvents()
        activate_existing(window)
        assert calls == ["activate"] and dialog.isVisible()
    finally:
        dialog.reject()
        window.close()
