"""Windows process control for the explicit, confirmed GUI action only."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import os
from pathlib import PureWindowsPath
import time

from . import core

DESKTOP = "Codex 桌面端"


def category(path: str) -> str:
    """Restrict closure to recognized Codex installs. The write guard is broader."""
    exe = PureWindowsPath(path.casefold())
    if not exe.is_absolute() or exe.name not in core.PROCESS_NAMES:
        return ""
    folders = exe.parts[:-1]
    packaged = exe.parent.name == "app" and exe.parent.parent.name.startswith("openai.codex_")
    installed = exe.parent.name == "codex" and exe.parent.parent.name in {"programs", "program files", "local"}
    desktop = packaged or installed
    if desktop and exe.name in {"chatgpt.exe", "codex.exe"}:
        return DESKTOP
    if exe.name == "chatgpt.exe":
        return ""
    if any(part.startswith(("openai.chatgpt-", "openai.codex-")) for part in folders):
        return "编辑器扩展后端"
    if (any(part.startswith("openai.codex_") for part in folders)
            or folders[-2:] == ("codex", "resources") or installed):
        return "Codex 桌面后端"
    if (".codex" in folders or "@openai" in folders or exe.parent.name == "codex"
            or folders[-2:] == ("codex", "bin")):
        return "Codex CLI 与后端"
    return ""


@dataclass(frozen=True)
class Target:
    pid: int
    path: str
    started: int

    @property
    def kind(self):
        return category(self.path)


@dataclass(frozen=True)
class Inventory:
    targets: tuple[Target, ...]
    skipped: tuple[str, ...]

    @property
    def names(self):
        return sorted(set(self.skipped) | {PureWindowsPath(t.path).name.casefold() for t in self.targets})


if os.name == "nt":
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    security = ct.WinDLL("advapi32", use_last_error=True)
    user = ct.WinDLL("user32", use_last_error=True)
    enum_proc = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, wt.LPDWORD]
    kernel.GetProcessTimes.argtypes = [wt.HANDLE] + [ct.POINTER(wt.FILETIME)] * 4
    kernel.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    kernel.WaitForSingleObject.restype = wt.DWORD
    kernel.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
    security.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ct.POINTER(wt.HANDLE)]
    security.GetTokenInformation.argtypes = [wt.HANDLE, ct.c_int, wt.LPVOID, wt.DWORD, wt.LPDWORD]
    security.GetLengthSid.argtypes = [wt.LPVOID]
    security.GetLengthSid.restype = wt.DWORD
    user.EnumWindows.argtypes = [enum_proc, wt.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [wt.HWND, wt.LPDWORD]
    user.IsWindowVisible.argtypes = [wt.HWND]
    user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]


def _check(ok):
    if not ok:
        raise ct.WinError(ct.get_last_error())


def _owner(handle):
    """Match the Windows user SID and logon session, even when run elevated."""
    token = wt.HANDLE()
    _check(security.OpenProcessToken(handle, 0x0008, ct.byref(token)))  # TOKEN_QUERY
    try:
        count, session = wt.DWORD(), wt.DWORD()
        # TOKEN_USER starts with a PSID and includes the variable-length SID.
        buf = ct.create_string_buffer(256)
        _check(security.GetTokenInformation(token, 1, buf, ct.sizeof(buf), ct.byref(count)))
        sid = ct.c_void_p.from_buffer(buf).value
        _check(security.GetTokenInformation(token, 12, ct.byref(session), ct.sizeof(session), ct.byref(count)))
        return session.value, ct.string_at(sid, security.GetLengthSid(sid))
    finally:
        kernel.CloseHandle(token)


@contextmanager
def _open(pid, *, terminate=False):
    # PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, plus PROCESS_TERMINATE
    # only after the separate force confirmation. No debug privileges.
    handle = kernel.OpenProcess(0x1000 | 0x100000 | int(terminate), False, pid)
    _check(handle)
    try:
        yield handle
    finally:
        kernel.CloseHandle(handle)


def _identify(handle, pid):
    if pid == os.getpid() or _owner(handle) != _owner(wt.HANDLE(-1)):
        return None
    size = wt.DWORD(32768)
    path = ct.create_unicode_buffer(size.value)
    _check(kernel.QueryFullProcessImageNameW(handle, 0, path, ct.byref(size)))
    if not category(path.value):
        return None
    created, exited, system, cpu = (wt.FILETIME() for _ in range(4))
    _check(kernel.GetProcessTimes(handle, ct.byref(created), ct.byref(exited), ct.byref(system), ct.byref(cpu)))
    return Target(pid, path.value, (created.dwHighDateTime << 32) | created.dwLowDateTime)


def scan():
    targets, skipped = [], []
    for pid, name in core.process_ids().items():
        try:
            with _open(pid) as handle:
                target = _identify(handle, pid)
                if target and PureWindowsPath(target.path).name.casefold() == name:
                    targets.append(target)
                    continue
        except OSError:
            pass  # Inaccessible and unrecognized processes remain write blockers.
        skipped.append(name)
    return Inventory(tuple(targets), tuple(skipped))


def _request_windows(handles):
    @enum_proc
    def close_window(hwnd, _):
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        handle = handles.get(pid.value)
        if handle and user.IsWindowVisible(hwnd) and _alive(handle):
            user.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE, never broadcast
        return True

    _check(user.EnumWindows(close_window, 0))


def _alive(handle):
    return kernel.WaitForSingleObject(handle, 0) == 258  # WAIT_TIMEOUT


def stop(approved: tuple[Target, ...], *, force: bool):
    """Act on exactly the confirmed instances. Reopened processes require a new review."""
    with ExitStack() as stack:
        handles = {}
        for target in approved:
            try:
                handle = stack.enter_context(_open(target.pid, terminate=force))
                if _identify(handle, target.pid) == target and _alive(handle):
                    handles[target.pid] = handle
            except OSError:
                continue
        if force:
            for handle in handles.values():
                # Any denied operation will be reflected in the fresh inventory.
                kernel.TerminateProcess(handle, 1)
        elif handles:
            _request_windows({t.pid: handles[t.pid] for t in approved if t.kind == DESKTOP and t.pid in handles})
        deadline = time.monotonic() + (2 if force else 4)
        while time.monotonic() < deadline and any(_alive(h) for h in handles.values()):
            time.sleep(.1)
    return scan()
