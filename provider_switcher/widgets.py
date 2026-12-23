"""Shared Qt presentation components. No session or database access here."""
from __future__ import annotations

from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import (
    QEvent, QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize,
    Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QPolygonF, QTextOption,
)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QGraphicsDropShadowEffect, QLabel,
    QPushButton, QSizePolicy, QToolTip, QVBoxLayout,
    QListView, QListWidget, QListWidgetItem, QStyle, QStyleOptionComboBox, QStyledItemDelegate, QTextEdit, QTreeWidget,
)

from .core import MISSING_FILE


CANVAS_TOP = "#edf3fb"
STYLE = """
QWidget { font-family: 'Segoe UI', 'Microsoft YaHei UI'; font-size: 14px; color: #1d2536; }
QWidget#canvas, QDialog { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
    stop:0 %s, stop:0.52 #f2f4fa, stop:1 #eceef8); }
QLabel, QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
QLabel#section { font-size: 15px; font-weight: bold; }
QLabel#muted, QLabel#banner, QLabel#status { color: #626e84; font-size: 13px; }
QLabel#count { color: #1766cc; background: #eaf3ff; border-radius: 10px; padding: 2px 9px; font-size: 13px; }
QFrame#card { background: rgba(255,255,255,246); border: 1px solid #e3e9f3; border-radius: 15px; }
QFrame#titlePreview { background: white; border: 1px solid #d5dfef; border-radius: 10px; }
QTextEdit#fullTitle { background: transparent; border: none; padding: 0; selection-background-color: #1478ed; }
QFrame#tabs { background: #dae2f0; border-radius: 10px; }
QFrame#scope { background: #edf1f7; border-radius: 10px; }
QFrame#summary { background: white; border-radius: 16px; }
QFrame#toast { background: #e8f7f1; border: 1px solid #bce6d7; border-radius: 10px; }
QLabel#toastText { color: #08634a; font-size: 13px; font-weight: bold; }
QLabel#context { font-size: 14px; font-weight: bold; }
QLabel#warning { color: #99500b; font-size: 13px; }
QFrame#rule { background: #e9edf4; max-height: 1px; min-height: 1px; }
QPushButton { background: #eef2f8; border: 1px solid transparent; border-radius: 11px;
    padding: 6px 13px; min-height: 22px; }
QFrame#tools { background: rgba(255,255,255,200); border: 1px solid #dfe5f0; border-radius: 10px; }
QMenu#trayMenu { background: white; padding: 5px; border: 1px solid #dce6f2; }
QMenu#trayMenu::item { padding: 6px 22px; border-radius: 6px; }
QMenu#trayMenu::item:selected { background: #eaf3ff; color: #075fc9; }
QMenu#trayMenu::separator { height: 1px; margin: 4px 7px; background: #e2e9f2; }
QPushButton#tool { background: transparent; color: #34445e;
    padding: 1px 8px; border-radius: 7px; font-size: 13px; }
QPushButton#link { color: #0969da; padding: 1px 4px; background: transparent; font-size: 13px; border-radius: 8px; }
QPushButton#link:checked { background: #e6f1ff; }
QPushButton#tab { border-radius: 7px; background: transparent; padding: 1px 9px; font-size: 13px; }
QPushButton#tab:checked { background: white; color: #0969da; font-weight: bold; }
QPushButton:hover, QPushButton#tool:hover, QPushButton#link:hover { background: #e0edff; color: #065fc7; }
QPushButton:pressed, QPushButton#tool:pressed { background: #ccdef8; }
QPushButton#primary { background: #0876ed; color: white; font-weight: bold; min-height: 28px; }
QPushButton#primary:hover { background: #0066dc; }
QPushButton#primary:pressed { background: #0055bd; }
QPushButton#quitCodex { background: rgba(255,255,255,215); color: #884500; border-color: #edcfaa;
    padding: 2px 9px; font-size: 13px; border-radius: 9px; }
QPushButton#quitCodex:hover { background: #fff6e6; border-color: #d2a064; }
QPushButton#quitCodex:pressed { background: #ffebc9; }
QPushButton#danger { background: #bc342e; color: white; font-weight: bold; }
QPushButton#danger:hover { background: #a72824; }
QPushButton#danger:pressed { background: #91211d; }
QPushButton:disabled, QPushButton#link:disabled { color: #8994a5; }
QPushButton#primary:disabled { background: #e4edfb; color: #607da5; }
QLineEdit, QComboBox { border: 1px solid transparent; background: #f0f3f8;
    border-radius: 9px; padding: 4px 8px; min-height: 23px; selection-background-color: #1478ed; }
QComboBox { padding-right: 30px; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: none; }
QComboBox:hover, QLineEdit:hover { background: #ebeff6; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus, QPushButton#tool:focus,
QPushButton#tab:focus, QPushButton#link:focus, QPushButton#quitCodex:focus,
QPushButton#danger:focus { border-color: #408ff7; }
QComboBox QListView { background: white; border: 1px solid #dce6f2; padding: 4px; outline: none; }
QComboBox QListView::item { min-height: 30px; border-radius: 7px; padding: 3px 8px; }
QComboBox QListView::item:selected { background: #e6f1ff; color: #075fc9; }
QListWidget#providers { background: transparent; border: 0; outline: none; }
QTreeWidget, QTableWidget { border: none; background: transparent; outline: none; }
QTreeWidget { selection-background-color: transparent; }
QTableWidget { background: white; border-radius: 14px; padding: 10px; }
QTableWidget::item:selected { background: #e2efff; color: #115ab4; }
QHeaderView::section { background: white; color: #626e84; border: none;
    border-bottom: 1px solid #e2e9f2; padding: 9px 7px; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #cdd5e2; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #a7b3c7; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QProgressBar { max-height: 3px; border: none; background: #e4ecfb; }
QProgressBar::chunk { background: #0876ed; }
QToolTip { background: #232c3d; color: white; border: none; padding: 6px; }
""" % CANVAS_TOP

BLUE = "#0876ed"
MUTED = "#657289"
ROLE = Qt.ItemDataRole.UserRole
CENTER = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
NO_PEN = Qt.PenStyle.NoPen


def stroke(color, width=1.8):
    return QPen(QColor(color), width, Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def line(p, *points):
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))


@lru_cache(maxsize=32)
def glyph(name, color=BLUE):
    """Small line icons rendered once at high DPI without an SVG dependency."""
    pix = QPixmap(72, 72)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(3, 3)
    p.setPen(stroke(color))
    if name == "folder":
        line(p, (4, 20), (2, 18), (2, 6), (4, 4), (9, 4), (12, 7),
             (20, 7), (22, 9), (22, 18), (20, 20), (4, 20))
        p.drawLine(3, 10, 21, 10)
    elif name in ("history", "refresh"):
        p.drawArc(3, 3, 18, 18, 190 * 16, 320 * 16)
        line(p, (3, 4), (3, 9), (8, 9))
        if name == "history":
            line(p, (12, 7), (12, 12), (16, 14))
    elif name == "settings":
        p.translate(12, 12)
        p.drawEllipse(-3, -3, 6, 6)
        for _ in range(8):
            line(p, (-3, -7.25), (-2, -8), (-1.5, -10), (1.5, -10), (2, -8), (3, -7.25))
            p.rotate(45)
    elif name == "search":
        p.drawEllipse(3, 3, 14, 14)
        p.drawLine(15, 15, 21, 21)
    elif name == "missing":
        line(p, (5, 3), (14, 3), (19, 8), (19, 21), (5, 21), (5, 3))
        line(p, (14, 3), (14, 8), (19, 8))
        p.drawLine(9, 14, 15, 14)
    elif name == "power":
        p.drawLine(12, 2, 12, 11)
        p.drawArc(3, 4, 18, 18, 125 * 16, 290 * 16)
    elif name == "cloud":
        p.drawEllipse(3, 3, 18, 18)
        p.drawEllipse(8, 3, 8, 18)
        p.drawLine(3, 12, 21, 12)
    elif name == "server":
        for y in (4, 14):
            p.drawRoundedRect(3, y, 18, 6, 2, 2)
            p.drawPoint(7, y + 3)
    elif name == "copy":
        p.drawRoundedRect(8, 8, 13, 13, 3, 3)
        line(p, (5, 16), (3, 14), (3, 5), (5, 3), (14, 3), (16, 5))
    elif name == "check":
        p.drawEllipse(3, 3, 18, 18)
        line(p, (8, 12), (11, 15), (16, 9))
    elif name == "down":
        line(p, (6, 9), (12, 15), (18, 9))
    elif name == "up":
        line(p, (6, 15), (12, 9), (18, 15))
    elif name == "info":
        p.drawEllipse(3, 3, 18, 18)
        p.drawLine(12, 11, 12, 17)
        p.drawPoint(12, 7)
    elif name == "swap":
        line(p, (3, 7), (21, 7), (17, 3))
        line(p, (21, 17), (3, 17), (7, 21))
    p.end()
    pix.setDevicePixelRatio(3)
    return QIcon(pix)


def label(text, name=None):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        w.setObjectName(name)
    return w


def button(text, callback, primary=False, *, icon=None, kind=None):
    w = QPushButton(text)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary or kind:
        w.setObjectName("primary" if primary else kind)
    if icon:
        w.setIcon(glyph(icon))
        w.setIconSize(QSize(16, 16))
    w.clicked.connect(callback)
    return w


class ElidedLabel(QLabel):
    """Keep a complete accessible value while painting only what fits."""

    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(1)
        self.preview = None
        self.full_text = ""
        self.setMouseTracking(True)

    def setText(self, text, *, full_text=None):
        if self.preview:
            self.preview.dismiss()
        self.full_text = full_text if full_text is not None else text
        super().setText(text)

    def visible_text(self):
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())

    def mouseMoveEvent(self, event):
        if not event.buttons() and self.visible_text() != self.text():
            if self.preview is None:
                self.preview = TitlePreview(self)
            self.preview.schedule(self.full_text, self.rect())
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(self.palette().windowText().color())
        p.drawText(self.rect(), LEFT, self.visible_text())
        p.end()


class Combo(QComboBox):
    def __init__(self, title):
        super().__init__()
        self.setAccessibleName(title)
        self.setView(QListView())
        self.setMaxVisibleItems(7)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.currentTextChanged.connect(self.setToolTip)

    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        p = QPainter(self)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        self.style().drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opt, p, self)
        text = self.rect().adjusted(10, 0, -32, 0)
        p.setPen(self.palette().text().color())
        p.drawText(text, LEFT, self.fontMetrics().elidedText(
            self.currentText(), Qt.TextElideMode.ElideRight, text.width()))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(stroke(MUTED))
        p.translate(self.width() - 18, self.height() // 2)
        line(p, (-4, -2), (0, 2), (4, -2))
        p.end()


class Switch(QCheckBox):
    def __init__(self, title):
        super().__init__(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(160)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.slide.valueChanged.connect(self.update_position)
        self.position = 0.
        self.toggled.connect(self.animate)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 48, 28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def animate(self, checked):
        self.slide.stop()
        if not self.isVisible() or not self.style().styleHint(QStyle.StyleHint.SH_Widget_Animate):
            self.update_position(float(checked))
            return
        self.slide.setStartValue(self.position)
        self.slide.setEndValue(float(checked))
        self.slide.start()

    def update_position(self, position):
        self.position = position
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor("#354055"))
        p.drawText(self.rect().adjusted(45, 0, 0, 0), LEFT, self.text())
        p.translate(3, self.height() / 2 - 10)
        if self.hasFocus():
            p.setPen(stroke("#74afff", 1.5))
            p.drawRoundedRect(-2, -2, 38, 24, 12, 12)
        p.setPen(NO_PEN)
        if not self.isEnabled():
            p.setOpacity(.5)
        p.setBrush(QColor(BLUE if self.isChecked() else "#bbc6d7" if self.underMouse() else "#ced5e0"))
        p.drawRoundedRect(0, 0, 34, 20, 10, 10)
        p.setBrush(Qt.GlobalColor.white)
        p.drawEllipse(QRectF(2 + 14 * self.position, 2, 16, 16))
        p.end()


class ProviderPicker(QListWidget):
    """单击只选中目标服务商；在已选中的行上按回车才请求切换。"""

    chosen = Signal(str)  # 选中的目标变化，空字符串表示未选择
    requested = Signal(str)  # 键盘确认切换到已选中的目标

    def __init__(self):
        super().__init__()
        self.setObjectName("providers")
        self.setAccessibleName("选择目标服务商，再次按回车确认切换")
        self.setSelectionMode(self.SelectionMode.NoSelection)
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(self.ScrollMode.ScrollPerPixel)
        self.setItemDelegate(ProviderDelegate(self))
        self.itemClicked.connect(self.activate)
        self.compact = False
        self.providers = {}
        self.choice = None
        self.row_height = 40

    def populate(self, providers):
        self.clear()
        self.providers.clear()
        for provider in providers:
            key = provider["id"]
            configured = bool(provider.get("configured", True))
            name = " ".join(provider["name"].split()) or key
            item = QListWidgetItem(name, self)
            item.setData(ROLE, key)
            item.setData(ROLE + 3, configured)
            tip = name if name == key else f"{name}\n{key}"
            if not configured:
                tip += "\n未在 config.toml 中配置，仅显示历史会话来源"
            item.setToolTip(tip)
            self.providers[key] = item
        if self.choice not in self.providers or not self.providers[self.choice].data(ROLE + 3):
            self.clear_choice()
        self.fit_rows()

    def choice_name(self):
        return self.providers[self.choice].text() if self.choice in self.providers else ""

    def choose(self, key):
        if key == self.choice:
            return
        self.choice = key or None
        self.viewport().update()
        self.chosen.emit(self.choice or "")

    def clear_choice(self):
        self.choose(None)

    def fit_rows(self):
        visible = sum(not item.isHidden() for item in self.providers.values())
        self.setFixedHeight(max(1, min(visible, 2 if self.compact else 4)) * self.row_height)
        self.doItemsLayout()

    def filter_names(self, text):
        query = text.casefold().strip()
        for key, item in self.providers.items():
            item.setHidden(query not in f"{item.text()} {key}".casefold())
        self.fit_rows()
        self.scrollToTop()
        self.reset_cursor()

    def set_scope(self, counts, available):
        """counts：所选会话中各服务商的使用条数。"""
        counts = dict(counts)
        for key, item in self.providers.items():
            configured = bool(item.data(ROLE + 3))
            current = set(counts) == {key}
            used = 0 if current else counts.get(key, 0)
            enabled = configured and available and not current
            if not configured:
                if current:
                    action = "当前使用，未配置"
                elif used:
                    action = f"{used} 条在用，未配置"
                else:
                    action = "未配置"
            elif current:
                action = "当前使用"
            elif not available:
                action = "不可切换"
            else:
                action = (f"{used} 条在用，" if used else "") + "可选择"
            item.setData(ROLE + 1, current)
            item.setData(ROLE + 2, used)
            item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, f"{key} {action}")
            flags = Qt.ItemFlag.ItemIsSelectable
            if enabled:
                flags |= Qt.ItemFlag.ItemIsEnabled
            item.setFlags(flags)
        if self.choice and not self.providers[self.choice].flags() & Qt.ItemFlag.ItemIsEnabled:
            self.clear_choice()
        self.reset_cursor()
        self.viewport().update()

    def reset_cursor(self):
        self.setCurrentItem(None)
        if self.hasFocus():
            self.focus_first()

    def focus_first(self):
        chosen = self.providers.get(self.choice)
        if chosen and not chosen.isHidden():
            self.setCurrentItem(chosen)
            return
        for item in self.providers.values():
            if not item.isHidden() and item.flags() & Qt.ItemFlag.ItemIsEnabled:
                self.setCurrentItem(item)
                break

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() != Qt.FocusReason.MouseFocusReason:
            self.focus_first()

    def activate(self, item):
        if item and not item.isHidden() and item.flags() & Qt.ItemFlag.ItemIsEnabled:
            self.choose(item.data(ROLE))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            item = self.currentItem()
            if not event.isAutoRepeat() and item and item.flags() & Qt.ItemFlag.ItemIsEnabled:
                # 第一次回车选中，对已选中的行再按回车才请求切换。
                if item.data(ROLE) == self.choice and event.key() != Qt.Key.Key_Space:
                    self.requested.emit(self.choice)
                else:
                    self.activate(item)
            return
        super().keyPressEvent(event)

    def mouseMoveEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        active = item and item.flags() & Qt.ItemFlag.ItemIsEnabled
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if active else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)


class ProviderDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(0, self.parent().row_height)

    def paint(self, p, option, index):
        key = index.data(ROLE)
        name = index.data()
        current = index.data(ROLE + 1)
        used = index.data(ROLE + 2) or 0
        configured = index.data(ROLE + 3) is not False
        chosen = key == self.parent().choice
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        hot = enabled and (focused or option.state & QStyle.StateFlag.State_MouseOver)
        rect = option.rect.adjusted(1, 2, -2, -2)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipRect(rect)
        if chosen and enabled:
            p.setPen(stroke(BLUE, 1.4))
            p.setBrush(QColor("#e5f1ff"))
        else:
            p.setPen(stroke("#8fc0ff", 1) if focused and enabled else NO_PEN)
            p.setBrush(QColor("#edf5ff" if hot else "#f3f6fb"))
        p.drawRoundedRect(QRectF(rect).adjusted(.7, .7, -.7, -.7), 9, 9)
        x, y = rect.left(), rect.center().y()
        icon_color = "#8c97aa" if not configured else "#087e77" if key == "openai" else "#725acf"
        glyph("cloud" if key == "openai" else "server", icon_color).paint(
            p, QRect(x + 9, y - 8, 17, 17))
        font = QFont(option.font)
        font.setPixelSize(13)
        p.setFont(font)
        right = rect.right() - 8
        if not configured:
            hint = "当前 · 未配置" if current else f"{used} 条在用 · 未配置" if used else "未配置"
            hint_width = p.fontMetrics().horizontalAdvance(hint)
            p.setPen(QColor("#965313" if current else MUTED))
            p.drawText(QRect(right - hint_width, rect.top(), hint_width, rect.height()), LEFT, hint)
            right -= hint_width + 8
        elif current:
            hint = "当前使用"
            hint_width = p.fontMetrics().horizontalAdvance(hint)
            hint_box = QRect(right - hint_width - 19, rect.top(), hint_width, rect.height())
            p.setPen(QColor("#087558"))
            p.drawText(hint_box, LEFT, hint)
            p.setPen(stroke("#087558", 1.7))
            line(p, (right - 12, y), (right - 8, y + 4), (right - 1, y - 4))
            right = hint_box.left() - 8
        elif enabled:
            # 单选圆点：空心表示可选，实心表示已选中的目标。
            p.setPen(stroke(BLUE if chosen else "#9aa7bb", 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(right - 7, y), 7, 7)
            if chosen:
                p.setPen(NO_PEN)
                p.setBrush(QColor(BLUE))
                p.drawEllipse(QPointF(right - 7, y), 3.6, 3.6)
            right -= 22
            if used:
                hint = f"{used} 条在用"
                hint_width = p.fontMetrics().horizontalAdvance(hint)
                p.setPen(QColor(MUTED))
                p.drawText(QRect(right - hint_width, rect.top(), hint_width, rect.height()), LEFT, hint)
                right -= hint_width + 8
        box = QRect(x + 34, rect.top(), right - x - 34, rect.height())
        font.setPixelSize(14)
        p.setFont(font)
        p.setPen(QColor("#1d2536" if configured and (enabled or current) else MUTED))
        show_id = name.casefold() != key.casefold()
        width = box.width()
        if show_id:
            width -= min(width // 2, p.fontMetrics().horizontalAdvance(key) + 10)
        title = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, width)
        p.drawText(box, LEFT, title)
        if show_id:
            box.setLeft(box.left() + p.fontMetrics().horizontalAdvance(title) + 8)
            font.setPixelSize(13)
            p.setFont(font)
            p.setPen(QColor(MUTED))
            p.drawText(box, LEFT, p.fontMetrics().elidedText(key, Qt.TextElideMode.ElideMiddle, box.width()))
        p.restore()



class TitlePreview(QFrame):
    """A non-activating overlay inside the window, including on high-DPI displays."""

    def __init__(self, source):
        super().__init__(source.window())
        self.source = source
        self.anchor = QRect()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self.show_title)
        self.setObjectName("titlePreview")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setOffset(0, 3)
        shadow.setBlurRadius(18)
        shadow.setColor(QColor(30, 55, 96, 38))
        self.setGraphicsEffect(shadow)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        self.body = QTextEdit()
        self.body.setObjectName("fullTitle")
        self.body.setAccessibleName("完整内容")
        self.body.setReadOnly(True)
        self.body.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.body.setMinimumSize(1, 1)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.body.document().setDocumentMargin(0)
        layout.addWidget(self.body)

    def schedule(self, text, rect, *, immediate=False):
        anchor = QRect(self.source.mapTo(self.parentWidget(), rect.topLeft()), rect.size())
        if self.anchor == anchor and not immediate:
            return
        self.dismiss()
        self.anchor = anchor
        self.text = text
        QApplication.instance().installEventFilter(self)
        if immediate:
            self.show_title()
        else:
            self.timer.start()

    def dismiss(self):
        if self.anchor.isEmpty():
            return
        self.timer.stop()
        QApplication.instance().removeEventFilter(self)
        self.anchor = QRect()
        self.hide()

    def eventFilter(self, obj, event):
        # Keep the original focus while letting the user move into the popup and scroll.
        kind = event.type()
        host = self.parentWidget()
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.Wheel):
            point = host.mapFromGlobal(event.globalPosition().toPoint())
            if self.isVisible() and self.geometry().contains(point) and self.body.verticalScrollBar().maximum():
                return False
            if kind != QEvent.Type.MouseMove or not self.anchor.contains(point):
                self.dismiss()
        elif kind == QEvent.Type.KeyPress:
            if (self.isVisible() and self.body.verticalScrollBar().maximum()
                    and event.key() in (Qt.Key.Key_PageDown, Qt.Key.Key_PageUp)):
                bar = self.body.verticalScrollBar()
                step = 1 if event.key() == Qt.Key.Key_PageDown else -1
                bar.setValue(bar.value() + step * bar.pageStep())
                return True
            consume = self.isVisible() and event.key() == Qt.Key.Key_Escape
            self.dismiss()
            return consume
        elif obj is host and kind in (QEvent.Type.WindowDeactivate, QEvent.Type.Leave, QEvent.Type.Move):
            self.dismiss()
        elif obj in (self.source, host) and kind in (
                QEvent.Type.Resize, QEvent.Type.Hide, QEvent.Type.EnabledChange):
            self.dismiss()
        elif (obj is self.source and kind == QEvent.Type.Leave
              and (self.timer.isActive() or not self.body.verticalScrollBar().maximum())):
            self.dismiss()
        return False

    def show_title(self):
        if not self.source.isVisible() or not self.source.isEnabled():
            self.dismiss()
            return
        host = self.parentWidget()
        anchor = self.anchor
        bounds = host.rect().adjusted(10, 10, -10, -10)
        screen = QApplication.screenAt(host.mapToGlobal(anchor.center()))
        if screen:
            available = screen.availableGeometry().translated(-host.mapToGlobal(QPoint()))
            bounds = bounds.intersected(available)
        self.body.ensurePolished()
        self.body.setPlainText(self.text)
        self.body.moveCursor(self.body.textCursor().MoveOperation.Start)
        # QTextEdit resets the live document width to its viewport. Measure an
        # independent copy so the first hover wraps just like subsequent ones.
        doc = self.body.document().clone()
        limit = min(418, bounds.width())
        doc.setTextWidth(limit - 28)
        width = min(limit, max(200, int(doc.idealWidth()) + 28))
        below = bounds.bottom() - anchor.bottom()
        above = anchor.top() - bounds.top()
        height = min(215, max(below, above), int(doc.size().height()) + 23)
        x = min(max(anchor.left() + 8, bounds.left()), bounds.right() - width + 1)
        y = anchor.bottom() + 1 if below >= height else anchor.top() - height
        self.setGeometry(x, y, width, height)
        self.show()
        self.raise_()
        self.body.verticalScrollBar().setValue(0)
        # A two-line preview must not block the next session when scanning the list.
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                          self.body.verticalScrollBar().maximum() == 0)


def paint_check(p, x, y, state, enabled=True):
    marked = state != Qt.CheckState.Unchecked
    p.setBrush(QColor(BLUE if marked else "white" if enabled else "#f0f3f8"))
    p.setPen(stroke(BLUE if marked else "#adbdd2" if enabled else "#dce3ed", 1.3))
    p.drawRoundedRect(QRectF(x, y - 7, 15, 15), 4, 4)
    if marked:
        p.setPen(stroke("white", 1.8))
        if state == Qt.CheckState.PartiallyChecked:
            line(p, (x + 4, y + .5), (x + 11, y + .5))
        else:
            line(p, (x + 3.5, y), (x + 6.5, y + 3), (x + 11.5, y - 2.5))


class SelectAllBox(QCheckBox):
    def __init__(self):
        super().__init__("全选")
        self.setAccessibleName("全选当前分区的筛选结果")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setEnabled(False)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 36, 32)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def nextCheckState(self):
        # A partial selection always fills the group on the next click.
        self.setCheckState(Qt.CheckState.Unchecked if self.checkState() == Qt.CheckState.Checked
                           else Qt.CheckState.Checked)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.hasFocus() or self.underMouse():
            p.setPen(stroke("#74afff", 1) if self.hasFocus() else NO_PEN)
            p.setBrush(QColor("#eef5ff"))
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        paint_check(p, 7, self.rect().center().y(), self.checkState(), self.isEnabled())
        p.setPen(QColor("#354055" if self.isEnabled() else "#8994a5"))
        p.drawText(self.rect().adjusted(29, 0, 0, 0), LEFT, self.text())
        p.end()


class SessionTree(QTreeWidget):
    more_requested = Signal(str)
    range_requested = Signal(list)
    project_requested = Signal(object)
    clear_requested = Signal()
    CHECK_WIDTH = 32

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setIndentation(15)
        self.setExpandsOnDoubleClick(False)
        self.setMouseTracking(True)
        self.setAnimated(bool(self.style().styleHint(QStyle.StyleHint.SH_Widget_Animate)))
        self.setVerticalScrollMode(self.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        delegate = SessionDelegate(self)
        self.setItemDelegate(delegate)
        self.currentItemChanged.connect(delegate.highlight)
        self.setAccessibleName("会话列表")
        self.setAccessibleDescription("空格勾选会话或项目，Ctrl+A 全选筛选结果，Shift 连选，F2 查看完整标题，Esc 关闭浮窗或清空勾选")
        self.preview = None
        self.model().modelAboutToBeReset.connect(self.dismiss_preview)
        self.verticalScrollBar().valueChanged.connect(self.dismiss_preview)
        self.currentItemChanged.connect(self.dismiss_preview)
        self.itemExpanded.connect(self.dismiss_preview)
        self.itemCollapsed.connect(self.dismiss_preview)

    def dismiss_preview(self):
        if self.preview:
            self.preview.dismiss()

    def preview_title(self, index, *, immediate=False):
        if not index.data(ROLE):
            return
        rect = self.visualRect(index)
        visible = rect.intersected(self.viewport().rect())
        if visible.isEmpty():
            return
        if not immediate:
            layout = self.itemDelegate().session_layout(index, rect, self.selectionModel().isSelected(index))
            if layout.elided == layout.title:
                return
        if self.preview is None:
            self.preview = TitlePreview(self.viewport())
        self.preview.schedule(index.data(ROLE + 4) or index.data(), visible, immediate=immediate)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.ToolTip:
            item = self.itemAt(event.pos())
            if item and item.data(0, ROLE):
                if self.over_check(item, event.pos()):
                    area = self.visualItemRect(item)
                    area.setWidth(self.CHECK_WIDTH)
                    QToolTip.showText(event.globalPos(), "勾选会话 · Ctrl 点击增减 · Shift 连选", self.viewport(), area)
                # Never layer a native tooltip over the title preview.
                return True
        return super().viewportEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if not event.buttons():
            pos = event.position().toPoint()
            if self.over_check(self.itemAt(pos), pos):
                self.dismiss_preview()
            elif self.preview is None or self.preview.anchor.isEmpty():
                self.preview_title(self.indexAt(pos))

    def resizeEvent(self, event):
        self.dismiss_preview()
        item = self.currentItem()
        before = self.visualItemRect(item) if item else QRect()
        super().resizeEvent(event)
        if item and 0 <= before.top() < event.oldSize().height():
            # QRect.bottom() is inclusive. EnsureVisible can leave the final
            # pixel outside the viewport after switching to the tabbed layout.
            overflow = self.visualItemRect(item).bottom() + 1 - self.viewport().height()
            if overflow > 0:
                bar = self.verticalScrollBar()
                bar.setValue(bar.value() + overflow)

    @staticmethod
    def checkable(item):
        return bool(item and item.data(0, ROLE) and item.flags() & Qt.ItemFlag.ItemIsUserCheckable)

    def over_check(self, item, pos):
        return self.checkable(item) and 0 <= pos.x() - self.visualItemRect(item).left() < self.CHECK_WIDTH

    def toggle(self, item):
        if self.checkable(item):
            checked = item.checkState(0) == Qt.CheckState.Checked
            item.setCheckState(0, Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)

    def visible_range(self, start, end):
        # itemBelow follows the displayed order, skipping collapsed branches.
        if not self.checkable(start) or self.visualItemRect(start).isEmpty():
            return [end]
        if self.visualItemRect(start).top() > self.visualItemRect(end).top():
            start, end = end, start
        items = []
        while start:
            if self.checkable(start):
                items.append(start)
            if start is end:
                return items
            start = self.itemBelow(start)
        return [end]

    def keyPressEvent(self, event):
        item = self.currentItem()
        self.dismiss_preview()
        if event.key() == Qt.Key.Key_Escape:
            if not event.isAutoRepeat():
                self.clear_requested.emit()
            return
        if event.key() == Qt.Key.Key_F2 and item and item.data(0, ROLE):
            self.preview_title(self.currentIndex(), immediate=True)
            return
        if (item and item.data(0, ROLE + 2) == "more"
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)):
            self.more_requested.emit(item.data(0, ROLE + 3))
            return
        if event.key() == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                if item and item.data(0, ROLE + 2) == "folder":
                    self.project_requested.emit(item.data(0, ROLE + 3))
                else:
                    self.toggle(item)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        self.dismiss_preview()
        pos = event.position().toPoint()
        item = self.itemAt(pos)
        if self.checkable(item) and event.button() == Qt.MouseButton.LeftButton:
            mods = event.modifiers()
            if mods & Qt.KeyboardModifier.ShiftModifier:
                items = self.visible_range(self.currentItem(), item)
                self.setCurrentItem(item)
                self.range_requested.emit(items)
                event.accept()
                return
            if self.over_check(item, pos) or mods & Qt.KeyboardModifier.ControlModifier:
                self.setCurrentItem(item)
                self.toggle(item)
                event.accept()
                return
        if item and not item.data(0, ROLE) and event.button() == Qt.MouseButton.LeftButton:
            if item.data(0, ROLE + 2) == "more":
                self.more_requested.emit(item.data(0, ROLE + 3))
            elif (item.data(0, ROLE + 2) == "folder"
                  and 0 <= pos.x() - self.visualItemRect(item).left() < self.CHECK_WIDTH):
                self.project_requested.emit(item.data(0, ROLE + 3))
            elif item.childCount():
                item.setExpanded(not item.isExpanded())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        pos = event.position().toPoint()
        if self.over_check(self.itemAt(pos), pos):
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def drawBranches(self, painter, rect, index):
        if index.model().hasChildren(index):
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(stroke(MUTED, 1.6))
            painter.translate(rect.right() - 6, rect.center().y())
            if self.isExpanded(index):
                painter.rotate(90)
            line(painter, (-2, -4), (2, 0), (-2, 4))
            painter.restore()


class SessionLayout(NamedTuple):
    title: str
    elided: str
    font: QFont
    box: QRect
    badge: QRect
    badge_text: str
    stamp: str


class SessionDelegate(QStyledItemDelegate):
    """Keep the check target and title in fixed columns as selections change."""

    def __init__(self, tree):
        super().__init__(tree)
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(170)
        self.fade.setStartValue(QColor("#f8faff"))
        self.fade.setEndValue(QColor("#e2efff"))
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.valueChanged.connect(self.repaint_current)

    def highlight(self, current, previous):
        self.fade.stop()
        if current and previous and self.parent().isAnimated():
            self.fade.start()

    def repaint_current(self, color):
        tree = self.parent()
        if tree.currentItem():
            tree.viewport().update(tree.visualItemRect(tree.currentItem()))

    def sizeHint(self, option, index):
        return QSize(0, 36 if index.data(ROLE) else 27 if index.data(ROLE + 2) == "section" else 34)

    def editorEvent(self, event, model, option, index):
        # Native checkboxes have a different hit area. SessionTree handles pointer and space.
        return False

    def paint(self, p, option, index):
        rect = option.rect
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipRect(rect)
        if index.data(ROLE + 2) == "section":
            font = QFont(option.font)
            font.setPixelSize(13)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor(MUTED))
            p.drawText(rect.adjusted(0, 2, 0, 0), LEFT, index.data())
            p.setPen(QColor("#e8edf4"))
            p.drawLine(rect.left() + 40, rect.center().y() + 2, rect.right() - 8, rect.center().y() + 2)
            p.restore()
            return
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = option.state & QStyle.StateFlag.State_MouseOver
        state = Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole) or 0)
        session = index.data(ROLE + 1) if index.data(ROLE) else None
        missing = session and session[-1] == MISSING_FILE
        if missing:
            p.setPen(stroke("#4784ce", 1.5) if selected else NO_PEN)
            p.setBrush(QColor("#e6e9ee" if selected or hovered else "#eff1f4"))
            p.drawRoundedRect(rect.adjusted(1, 1, -2, -1), 10, 10)
        elif selected or hovered or (session and state == Qt.CheckState.Checked):
            fill = self.fade.currentValue() if self.fade.state() == self.fade.State.Running else self.fade.endValue()
            p.setPen(stroke("#9ac7ff", 1) if option.state & QStyle.StateFlag.State_HasFocus else NO_PEN)
            p.setBrush(fill if selected else QColor("#eff3fa" if hovered else "#f1f7ff"))
            p.drawRoundedRect(rect.adjusted(1, 1, -2, -1), 10, 10)
        if index.data(ROLE + 2) == "more":
            font = QFont(option.font)
            font.setPixelSize(13)
            p.setFont(font)
            p.setPen(QColor("#0969da"))
            p.drawText(rect.adjusted(10, 0, -10, 0), LEFT, index.data())
        elif session:
            self.paint_session(p, rect, index, selected, state, session)
        else:
            paint_check(p, rect.left() + 10, rect.center().y(), state,
                        bool(index.flags() & Qt.ItemFlag.ItemIsUserCheckable))
            glyph("folder", "#476487").paint(p, QRect(rect.left() + 33, rect.center().y() - 9, 19, 19))
            font = QFont(option.font)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor("#293549"))
            box = rect.adjusted(59, 0, -44, 0)
            p.drawText(box, LEFT, p.fontMetrics().elidedText(index.data(), Qt.TextElideMode.ElideMiddle, box.width()))
            font.setBold(False)
            font.setPixelSize(12)
            p.setFont(font)
            p.setPen(QColor(MUTED))
            p.drawText(rect.adjusted(0, 0, -12, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       str(index.data(ROLE + 1)))
        p.restore()

    def session_layout(self, index, rect, selected):
        """Use exactly the painted text and width to decide when a preview is needed."""
        provider, stamp, status, error = index.data(ROLE + 1)
        missing = error == MISSING_FILE
        x = rect.left() + SessionTree.CHECK_WIDTH + 2
        if missing:
            status = status.removeprefix(error).removeprefix(" · ")
        font = QFont(self.parent().font())
        font.setPixelSize(12)
        stamp = stamp if rect.width() > 306 else ""
        right = rect.right() - 10 - (56 if stamp else 0)
        badge_text = "文件缺失" if missing else provider
        width = max(46, QFontMetrics(font).horizontalAdvance(badge_text) + 17)
        if not missing:
            width = min(width, max(50, rect.width() // 4))
        badge = QRect(right - width, rect.center().y() - 10, width, 22)
        box = QRect(x, rect.top(), max(0, badge.left() - 10 - x), rect.height())
        font.setPixelSize(14)
        font.setBold(selected)
        title = f"{status} · {index.data()}" if status else index.data()
        elided = QFontMetrics(font).elidedText(title, Qt.TextElideMode.ElideRight, box.width())
        return SessionLayout(title, elided, font, box, badge, badge_text, stamp)

    def paint_session(self, p, rect, index, selected, state, session):
        layout = self.session_layout(index, rect, selected)
        provider, _, _, error = session
        missing = error == MISSING_FILE
        x, y = rect.left() + 10, rect.center().y()
        if missing:
            glyph("missing", "#586477").paint(p, QRect(x, y - 9, 18, 18))
        elif error:
            p.setPen(QColor("#b34221"))
            p.drawText(QRect(x, y - 10, 18, 20), CENTER, "!")
        else:
            paint_check(p, x, y, state)
        font = QFont(self.parent().font())
        font.setPixelSize(12)
        p.setFont(font)
        if layout.stamp:
            p.setPen(QColor(MUTED))
            p.drawText(QRect(rect.right() - 58, y - 10, 48, 21),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, layout.stamp)
        badge = layout.badge
        bg, fg = ("#dcf6ed", "#087558") if provider == "openai" else ("#eeeaff", "#6750bc")
        if missing:
            bg, fg = "#dde2e9", "#4d596c"
        p.setPen(NO_PEN)
        p.setBrush(QColor(bg))
        p.drawRoundedRect(badge, 10, 10)
        p.setPen(QColor(fg))
        p.drawText(badge, CENTER, p.fontMetrics().elidedText(
            layout.badge_text, Qt.TextElideMode.ElideRight, badge.width() - 10))
        p.setFont(layout.font)
        color = "#075fc9" if selected else "#273247"
        if error:
            color = "#505b6d" if missing else "#a94720"
        p.setPen(QColor(color))
        p.drawText(layout.box, LEFT, layout.elided)



class PathDisplay(QTextEdit):
    """Selectable label-like path display that wraps long tokens without altering them."""

    def __init__(self, text=""):
        super().__init__()
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(0)
        option = self.document().defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAnywhere)
        self.document().setDefaultTextOption(option)
        self.setStyleSheet("QTextEdit { background: transparent; border: none; padding: 0; }")
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._height_timer = QTimer(self)
        self._height_timer.setSingleShot(True)
        self._height_timer.timeout.connect(self._sync_height)
        self.setText(text)

    def text(self):
        return self.toPlainText()

    def setText(self, text):
        self.setPlainText(str(text))
        self.moveCursor(self.textCursor().MoveOperation.Start)
        self.updateGeometry()
        # Session selection happens after layout, so resize immediately for the
        # current width. Keep the queued pass for any layout change this causes.
        self._sync_height()
        self._schedule_height_sync()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_height_sync()

    def _schedule_height_sync(self):
        self._height_timer.start(0)

    def heightForWidth(self, width):
        flags = Qt.TextFlag.TextWrapAnywhere | Qt.TextFlag.TextExpandTabs
        bounds = self.fontMetrics().boundingRect(
            QRect(0, 0, max(1, width), 100000), flags, self.text()
        )
        return max(self.fontMetrics().lineSpacing(), bounds.height()) + 2

    def sizeHint(self):
        return QSize(0, self.heightForWidth(max(240, self.width())))

    def minimumSizeHint(self):
        return QSize(0, self.heightForWidth(max(1, self.width())))

    def _sync_height(self):
        height = self.heightForWidth(max(1, self.width()))
        if self.minimumHeight() == height and self.maximumHeight() == height:
            return
        self.setMinimumHeight(height)
        self.setMaximumHeight(height)
        self.updateGeometry()
        layout = self.parentWidget().layout() if self.parentWidget() else None
        if layout:
            layout.invalidate()
            layout.activate()
