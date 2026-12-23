"""Process control tests. Never discover or signal any user program."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

from provider_switcher import core, processes


@pytest.mark.parametrize("path,expected", [
    (r"C:\Program Files\WindowsApps\OpenAI.Codex_1_x64\app\ChatGPT.exe", "Codex 桌面端"),
    (r"C:\Program Files\WindowsApps\OpenAI.Codex_2_x64\app\resources\codex.exe", "Codex 桌面后端"),
    (r"C:\Local\Programs\Codex\Codex.exe", "Codex 桌面端"),
    (r"C:\.vscode\extensions\openai.chatgpt-9\bin\windows\CODEX.EXE", "编辑器扩展后端"),
    (r"C:\.cursor\extensions\openai.chatgpt-10\bin\codex-app-server.exe", "编辑器扩展后端"),
    (r"C:\node_modules\@openai\codex-win32-x64\vendor\x64\codex\codex.exe", "Codex CLI 与后端"),
    (r"C:\.codex\bin\codex.exe", "Codex CLI 与后端"),
    (r"C:\Program Files\WindowsApps\OpenAI.ChatGPT_1\app\ChatGPT.exe", ""),
    (r"C:\Unrelated\codex.exe", ""),
    (r"C:\Other\Codex\ChatGPT.exe", ""),
    (r"C:\.codex\bin\Code.exe", ""),
    (r"C:\.codex\bin\codex-provider.exe", ""),
    (r"C:\.codex\bin\CodexProviderSwitcher.exe", ""),
    (r"C:\.codex\bin\Codex 换源.exe", ""),
    (r"C:\.codex\bin\Codex Switch.exe", ""),
    (r"C:\.codex\bin\node.exe", ""),
    (r"C:\.codex\bin\WindowsTerminal.exe", ""),
])
def test_classify_exact_executable_and_known_install(path, expected):
    assert processes.category(path) == expected


@pytest.mark.skipif(os.name != "nt", reason="Windows inventory")
def test_inventory_preserves_pids_and_existing_guard(monkeypatch):
    rows = (f'"python.exe","{os.getpid()}"\r\n'
            '"Codex.exe","900001"\r\n"CODEX.EXE","900002"\r\n"codex-app-server.exe","900003"\r\n'
            '"ChatGPT.exe","900004"\r\n"code.exe","900005"\r\n"codex-provider.exe","900006"\r\n')
    result = subprocess.CompletedProcess([], 0, stdout=rows.encode())
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: result)
    assert core.process_ids() == {900001: "codex.exe", 900002: "codex.exe", 900003: "codex-app-server.exe",
                                  900004: "chatgpt.exe"}
    assert core.running_processes() == ["chatgpt.exe", "codex-app-server.exe", "codex.exe"]
    with pytest.raises(core.SwitchError, match="退出"):
        core.require_stopped()
    for broken in (b"", b'"codex.exe","not-a-number"', b'"codex.exe","22"'):
        result.stdout = broken
        with pytest.raises(core.SwitchError, match="阻止写入"):
            core.require_stopped()


def test_scan_does_not_grant_access_to_inaccessible_processes(monkeypatch):
    def denied(*args, **kwargs):
        raise PermissionError
    monkeypatch.setattr(core, "process_ids", lambda: {700: "chatgpt.exe"})
    monkeypatch.setattr(processes, "_open", denied)
    plan = processes.scan()
    assert not plan.targets and plan.skipped == ("chatgpt.exe",)
    assert plan.names == ["chatgpt.exe"]


# A transparent, non-activating, off-screen Windows test window. The built-in
# STATIC window class uses DefWindowProc to handle WM_CLOSE. No GUI toolkit needed.
WINDOW_CHILD = r"""
import ctypes as ct, os, time
from ctypes import wintypes as wt
u = ct.WinDLL("user32", use_last_error=True)
u.CreateWindowExW.restype = wt.HWND
u.IsWindow.argtypes = [wt.HWND]
hwnd = u.CreateWindowExW(0x08000080, "STATIC", "Isolated test", 0x90000000,
                        -32000, -32000, 1, 1, None, None, None, None)
if not hwnd:
    raise ct.WinError(ct.get_last_error())
print(os.getpid(), flush=True)
msg = wt.MSG()
deadline = time.monotonic() + 20
while u.IsWindow(hwnd):
    if time.monotonic() > deadline:
        raise SystemExit(2)
    while u.PeekMessageW(ct.byref(msg), None, 0, 0, 1):
        u.DispatchMessageW(ct.byref(msg))
    time.sleep(.01)
"""


@pytest.mark.skipif(os.name != "nt", reason="Windows process and window handles")
@pytest.mark.parametrize("force", [False, True])
def test_native_shutdown_only_our_disposable_child(monkeypatch, force):
    exe = Path(sys._base_executable).resolve()
    code = "import os,time; print(os.getpid(),flush=True); time.sleep(20)" if force else WINDOW_CHILD
    with subprocess.Popen([str(exe), "-I", "-c", code], creationflags=subprocess.CREATE_NO_WINDOW,
                          stdout=subprocess.PIPE, text=True) as child:
        try:
            assert int(child.stdout.readline()) == child.pid
            # The inventory is isolated to the child we own, even when Codex is running.
            monkeypatch.setattr(core, "process_ids", lambda: (
                {child.pid: exe.name.casefold()} if child.poll() is None else {}))
            monkeypatch.setattr(processes, "category", lambda path: (
                processes.DESKTOP if Path(path).resolve() == exe else ""))
            plan = processes.scan()
            assert len(plan.targets) == 1
            target, = plan.targets
            assert target.pid == child.pid and target.started > 0
            stale = processes.Target(child.pid, target.path, target.started - 1)
            assert processes.stop((stale,), force=force) == plan
            assert child.poll() is None
            assert not processes.stop(plan.targets, force=force).names
            assert child.wait(timeout=4) == int(force)
        finally:
            if child.poll() is None:
                child.terminate()
