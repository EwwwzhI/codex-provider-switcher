"""One interactive GUI per Windows logon session, independent of data directory."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes as ct
from ctypes import wintypes as wt
import mmap
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


INSTANCE_NAME = r"Local\LocalTools.CodexProviderSwitcher.GUI"
ERROR_ALREADY_EXISTS = 183


@contextmanager
def single_instance(name=INSTANCE_NAME):
    """Yield the primary's wake notifier, or signal it and yield None to a duplicate."""
    from PySide6.QtCore import QWinEventNotifier
    from shiboken6 import VoidPtr

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.argtypes = [wt.LPVOID, wt.BOOL, wt.BOOL, wt.LPCWSTR]
    kernel.CreateEventW.restype = wt.HANDLE
    kernel.SetEvent.argtypes = [wt.HANDLE]
    kernel.CloseHandle.argtypes = [wt.HANDLE]

    # Atomic creation elects one owner. An auto-reset event also retains a wake
    # request arriving before the first window starts processing Qt events.
    ct.set_last_error(0)
    handle = kernel.CreateEventW(None, False, False, name)
    error = ct.get_last_error()
    if not handle:
        raise ct.WinError(error)
    try:
        # Only a PID is shared. A second launch never sends commands or paths.
        with mmap.mmap(-1, 4, tagname=name + ".pid") as pid:
            if error == ERROR_ALREADY_EXISTS:
                owner = int.from_bytes(pid[:], "little")
                if 0 < owner < 0xFFFFFFFF:  # Never grant ASFW_ANY.
                    # Windows may let the newly launched process transfer focus
                    # permission to the original window. Restoration works either way.
                    user = ct.WinDLL("user32")
                    user.AllowSetForegroundWindow.argtypes = [wt.DWORD]
                    user.AllowSetForegroundWindow(owner)
                if not kernel.SetEvent(handle):
                    raise ct.WinError(ct.get_last_error())
                yield None
                return

            pid[:] = os.getpid().to_bytes(4, "little")
            notifier = QWinEventNotifier(VoidPtr(handle))
            try:
                yield notifier
            finally:
                notifier.setEnabled(False)
    finally:
        kernel.CloseHandle(handle)


def activate_existing(window):
    """Restore the user's window state and keep any modal confirmation in front."""
    if window.isMinimized():
        window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
    if not window.isVisible():
        window.show()
    target = QApplication.activeModalWidget() or window
    target.raise_()
    target.activateWindow()
    if not target.isActiveWindow():
        QApplication.alert(target)
