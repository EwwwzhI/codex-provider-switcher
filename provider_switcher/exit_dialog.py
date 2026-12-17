"""Review the exact set of processes before each stage of a manual shutdown."""
from __future__ import annotations

from pathlib import PureWindowsPath

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout

from .processes import DESKTOP
from .widgets import button, glyph, label


class ExitDialog(QDialog):
    def __init__(self, parent, targets, *, force, excluded):
        super().__init__(parent)
        self.setWindowTitle("退出 Codex")
        self.setFixedWidth(456)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(14)
        heading = QHBoxLayout()
        mark = label("")
        mark.setPixmap(glyph("power", "#bc342e" if force else "#98500b").pixmap(23, 23))
        heading.addWidget(mark)
        heading.addWidget(label("强制结束仍在运行的进程？" if force else "退出 Codex 和相关后端？", "section"), 1)
        layout.addLayout(heading)

        def note(text, kind="muted"):
            message = label(text, kind)
            message.setWordWrap(True)
            layout.addWidget(message)

        if force:
            note("正在执行的任务会中断，未保存的内容可能丢失。请先保存工作，或取消并手动退出。", "warning")
        else:
            note("请先保存工作，等待任务完成。工具会请求桌面端正常退出，仍在运行的进程需要再次确认才能强制结束。")
        groups = {}
        for target in targets:
            groups.setdefault(target.kind, []).append(target)
        panel = QFrame()
        panel.setObjectName("summary")
        summary = QGridLayout(panel)
        summary.setContentsMargins(15, 13, 15, 13)
        summary.setSpacing(12)
        summary.setColumnStretch(1, 1)
        for row, kind in enumerate(sorted(groups, key=lambda k: (k != DESKTOP, k))):
            members = groups[kind]
            title = label(kind)
            title.setToolTip("\n".join(f"PID {t.pid}  ·  {t.path}" for t in members))
            summary.addWidget(title, row, 0)
            names = sorted({PureWindowsPath(t.path).name for t in members})
            exe = label("、".join(names), "muted")
            exe.setWordWrap(True)
            exe.setToolTip(title.toolTip())
            summary.addWidget(exe, row, 1)
            summary.addWidget(label(f"{len(members)} 个", "count"), row, 2)
        layout.addWidget(panel)
        if excluded:
            note(f"另有 {excluded} 个进程未列入本次操作，请手动检查。", "warning")
        note("只处理当前用户在本次 Windows 登录中运行的上述进程。编辑器和终端会保留，服务商仍需手动切换。")
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("取消", self.reject)
        cancel.setDefault(True)
        actions.addWidget(cancel)
        confirm = button("强制结束" if force else "请求退出", self.accept,
                         kind="danger" if force else "primary")
        confirm.setAutoDefault(False)
        actions.addWidget(confirm)
        layout.addLayout(actions)
        cancel.setFocus(Qt.FocusReason.OtherFocusReason)
