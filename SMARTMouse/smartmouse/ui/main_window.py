from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import csv
import json
from pathlib import Path
from queue import Empty, Queue

from PySide6.QtCore import QEvent, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QAction, QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedLayout,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QSystemTrayIcon,
)

from smartmouse.hotkeys import HotkeyManager
from smartmouse.editing import move_steps
from smartmouse.edition import is_localized, product_name
from smartmouse.icon import app_icon, asset_url
from smartmouse.input_parsing import parse_repeat_count_input
from smartmouse.models import EventBlock, Script, SmartEvent, create_default_script, new_id
from smartmouse.player import Player
from smartmouse.platform import get_platform_adapter
from smartmouse.recorder import Recorder
from smartmouse.storage import load_script, save_script
from smartmouse.run_logger import RunLogger
from smartmouse.settings import load_settings, save_settings
from smartmouse.ui.dialogs import (
    ApplicationSettingsDialog,
    BlockEditorDialog,
    EventEditorDialog,
    HotkeySettingsDialog,
    LogViewerDialog,
    MoveStepsDialog,
    PrePlaybackValidationDialog,
)
from smartmouse.validation import DisplaySnapshot, estimate_loop_duration_seconds, estimate_total_duration_seconds


SPACING_XXS = 6
SPACING_XS = 12
SPACING_SM = 16
SPACING_MD = 20
SPACING_LG = 24
STARTUP_WIDTH = 400
STARTUP_HEIGHT = 200
LANDING_SURFACE_WIDTH = 350
EXPANDED_MAX_WIDTH = 1760


def blend_colors(start: QColor, end: QColor, progress: float) -> QColor:
    progress = max(0.0, min(1.0, progress))
    return QColor(
        int(start.red() + (end.red() - start.red()) * progress),
        int(start.green() + (end.green() - start.green()) * progress),
        int(start.blue() + (end.blue() - start.blue()) * progress),
        int(start.alpha() + (end.alpha() - start.alpha()) * progress),
    )


def apply_shadow(widget: QWidget, color: QColor | None = None, blur: int = 36, y_offset: int = 12) -> None:
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur)
    shadow.setOffset(0, y_offset)
    shadow.setColor(color or QColor(6, 12, 24, 120))
    widget.setGraphicsEffect(shadow)


class WheelGuardComboBox(QComboBox):
    """Prevent page scrolling from silently changing a selection."""

    def wheelEvent(self, event) -> None:
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class CommandButton(QPushButton):
    ROLE_COLORS = {
        "primary": {
            "fill": QColor("#1d232f"),
            "hover": QColor("#262f3d"),
            "border": QColor("#455266"),
            "glow": QColor(86, 98, 122, 110),
            "text": QColor("#f8fafc"),
        },
        "secondary": {
            "fill": QColor("#161c27"),
            "hover": QColor("#202938"),
            "border": QColor("#353f51"),
            "glow": QColor(78, 88, 108, 100),
            "text": QColor("#f3f4f6"),
        },
        "ghost": {
            "fill": QColor("#141a24"),
            "hover": QColor("#1b2432"),
            "border": QColor("#2b3647"),
            "glow": QColor(68, 78, 97, 90),
            "text": QColor("#e5e7eb"),
        },
        "record": {
            "fill": QColor("#cf3b30"),
            "hover": QColor("#e04a3f"),
            "border": QColor("#ff8c83"),
            "glow": QColor(255, 92, 80, 155),
            "text": QColor("#fff7f5"),
        },
        "danger": {
            "fill": QColor("#23181d"),
            "hover": QColor("#2d1d24"),
            "border": QColor("#6c3f49"),
            "glow": QColor(168, 72, 82, 120),
            "text": QColor("#ffecef"),
        },
    }
    LOCALIZED_ROLE_COLORS = {
        **ROLE_COLORS,
        "primary": {"fill": QColor("#236c68"), "hover": QColor("#2f8980"), "border": QColor("#68cfc2"), "glow": QColor(81, 207, 190, 120), "text": QColor("#f8fafc")},
        "secondary": {"fill": QColor("#1e3441"), "hover": QColor("#284452"), "border": QColor("#486a7b"), "glow": QColor(72, 131, 149, 100), "text": QColor("#f3f4f6")},
        "ghost": {"fill": QColor("#172630"), "hover": QColor("#203744"), "border": QColor("#365365"), "glow": QColor(63, 123, 137, 90), "text": QColor("#e5e7eb")},
        "record": {"fill": QColor("#c5424c"), "hover": QColor("#df5963"), "border": QColor("#ff9ca4"), "glow": QColor(255, 100, 111, 155), "text": QColor("#fff7f5")},
    }

    def __init__(
        self,
        text: str,
        role: str = "ghost",
        compact: bool = False,
        dense: bool = False,
        tile: bool = False,
        launcher: bool = False,
        icon_name: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.role = role if role in self.ROLE_COLORS else "ghost"
        self.compact = compact
        self.dense = dense
        self.tile = tile
        self.launcher = launcher
        self.icon_text = ""
        self.icon_name = icon_name or ""
        self.label_text = text
        if self.tile and "\n" in text and not self.icon_name:
            self.icon_text, self.label_text = text.split("\n", 1)
        self._hover_progress = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(150)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.valueChanged.connect(self._on_animation_progress)

        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(26)
        self._shadow.setOffset(0, 8)
        self._shadow.setColor(QColor(0, 0, 0, 0))
        self.setGraphicsEffect(self._shadow)

        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(False)
        self.setFlat(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        if launcher:
            self.setMinimumHeight(34)
        elif tile:
            self.setMinimumSize(68, 78)
        elif dense:
            self.setMinimumHeight(24)
        else:
            self.setMinimumHeight(34 if compact else 42)
        self.setContentsMargins(0, 0, 0, 0)

    def sizeHint(self) -> QSize:
        base = super().sizeHint()
        if self.launcher:
            width_padding = 16
            height = 34
        elif self.tile:
            width_padding = 16
            height = 78
        elif self.dense:
            width_padding = 8
            height = 24
        else:
            width_padding = 28 if self.compact else 36
            height = 34 if self.compact else 42
        return QSize(base.width() + width_padding, max(base.height() + 8, height))

    def enterEvent(self, event) -> None:
        self._animate_to(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_to(0.0)
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:
        self.update()
        super().focusOutEvent(event)

    def _animate_to(self, target: float) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._hover_progress)
        self._animation.setEndValue(target)
        self._animation.start()

    def _on_animation_progress(self, value) -> None:
        self._hover_progress = float(value)
        self.update()

    def setText(self, text: str) -> None:
        super().setText(text)
        if self.tile and "\n" in text:
            if self.icon_name:
                self.label_text = text.split("\n", 1)[-1]
            else:
                self.icon_text, self.label_text = text.split("\n", 1)
        else:
            self.label_text = text

    def paintEvent(self, event) -> None:
        palette = self.LOCALIZED_ROLE_COLORS if is_localized() else self.ROLE_COLORS
        colors = palette[self.role]
        rect = self.rect().adjusted(1, 1, -1, -1)

        if not self.isEnabled():
            fill = QColor(colors["fill"])
            fill.setAlpha(90)
            border = QColor(colors["border"])
            border.setAlpha(60)
            text = QColor(colors["text"])
            text.setAlpha(120)
            glow = QColor(colors["glow"])
            glow.setAlpha(0)
        else:
            fill = blend_colors(colors["fill"], colors["hover"], self._hover_progress)
            border = blend_colors(colors["border"], colors["hover"].lighter(120), self._hover_progress)
            text = QColor(colors["text"])
            glow = QColor(colors["glow"])
            glow.setAlpha(int(30 + 110 * self._hover_progress))

        self._shadow.setColor(glow)
        self._shadow.setBlurRadius(22 + int(self._hover_progress * 16))
        self._shadow.setOffset(0, 7 + self._hover_progress * 2)

        if self.isDown():
            rect.translate(0, 1)

        if self.launcher:
            self._paint_launcher_button(rect, fill, border, text, glow)
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(border, 1.25))
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 14, 14)

        if self.hasFocus():
            focus_color = QColor("#75d9cc" if is_localized() else "#8ab4ff")
            focus_color.setAlpha(180)
            painter.setPen(QPen(focus_color, 1.2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 12, 12)

        painter.setPen(text)
        if self.tile:
            label_font = self.font()
            label_font.setBold(False)
            label_font.setPointSizeF(8.3)
            painter.setFont(label_font)
            icon_rect = QRectF(rect.left() + 10, rect.top() + 12, rect.width() - 20, 24)
            label_rect = QRectF(rect.left() + 8, rect.top() + 40, rect.width() - 16, rect.height() - 46)
            self._paint_tile_icon(painter, icon_rect, text)
            painter.drawText(label_rect, Qt.AlignHCenter | Qt.AlignTop, self.label_text)
        else:
            font = self.font()
            font.setBold(True)
            if self.dense:
                font.setPointSizeF(7.6)
            else:
                font.setPointSizeF(9.4 if self.compact else 10.0)
            painter.setFont(font)
            painter.drawText(rect.adjusted(10, 0, -10, 0), Qt.AlignCenter, self.text())

    def _paint_launcher_button(self, rect: QRectF, fill: QColor, border: QColor, text: QColor, glow: QColor) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        inner_fill = QColor(fill)
        top_wash = QColor("#1d3440" if is_localized() else "#141b25") if self.role != "record" else QColor("#d9515b" if is_localized() else "#d94135")
        if self.role == "record":
            inner_fill = blend_colors(fill, QColor("#ee6973" if is_localized() else "#f04f42"), self._hover_progress * 0.65)
        else:
            inner_fill = blend_colors(fill, QColor("#203b48" if is_localized() else "#182231"), 0.35)

        painter.setPen(QPen(border, 1.15))
        painter.setBrush(inner_fill)
        painter.drawRoundedRect(rect, 11, 11)

        sheen_rect = QRectF(rect.left() + 1.5, rect.top() + 1.5, rect.width() - 3, rect.height() * 0.48)
        sheen_color = QColor(top_wash)
        sheen_color.setAlpha(45 if self.role != "record" else 55)
        painter.setPen(Qt.NoPen)
        painter.setBrush(sheen_color)
        painter.drawRoundedRect(sheen_rect, 10, 10)

        edge_blue = QColor("#4c7a83" if is_localized() else "#4b617e")
        edge_blue.setAlpha(105 if self.role != "record" else 70)
        edge_red = QColor("#70d4c7" if is_localized() else "#ff5547")
        edge_red.setAlpha(185 if self.role == "record" else 150)
        hover_mix = min(self._hover_progress, 1.0)
        painter.setPen(QPen(blend_colors(edge_blue, QColor("#8ae4d8" if is_localized() else "#7aa2d8"), hover_mix), 1.0, Qt.SolidLine, Qt.RoundCap))
        self._draw_edge_highlight(painter, rect, "left")
        self._draw_edge_highlight(painter, rect, "bottom")
        painter.setPen(QPen(blend_colors(edge_red, QColor("#a4f0e7" if is_localized() else "#ff9b93"), hover_mix), 1.2, Qt.SolidLine, Qt.RoundCap))
        self._draw_edge_highlight(painter, rect, "top")
        self._draw_edge_highlight(painter, rect, "right")

        if self.hasFocus():
            focus_color = QColor("#75d9cc" if is_localized() else "#8ab4ff")
            focus_color.setAlpha(180)
            painter.setPen(QPen(focus_color, 1.1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 9, 9)

        icon_rect = QRectF(rect.left() + 10, rect.top() + 9, 13, 13)
        text_rect = QRectF(rect.left() + 28, rect.top() + 3, rect.width() - 36, rect.height() - 6)
        self._paint_inline_icon(painter, icon_rect, text)

        font = self.font()
        font.setBold(True)
        font.setPointSizeF(8.6)
        painter.setFont(font)
        painter.setPen(text)
        painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, self.label_text)

    def _draw_edge_highlight(self, painter: QPainter, rect: QRectF, edge: str) -> None:
        inset = 4.5
        span = 10
        x1 = rect.left() + inset
        x2 = rect.right() - inset
        y1 = rect.top() + inset
        y2 = rect.bottom() - inset
        chamfer = 5
        if edge == "top":
            painter.drawLine(QPointF(x1 + chamfer, y1), QPointF(x1 + chamfer + span, y1))
            painter.drawLine(QPointF(x2 - chamfer - span, y1), QPointF(x2 - chamfer, y1))
            painter.drawLine(QPointF(x1, y1 + chamfer), QPointF(x1 + chamfer, y1))
            painter.drawLine(QPointF(x2 - chamfer, y1), QPointF(x2, y1 + chamfer))
        elif edge == "bottom":
            painter.drawLine(QPointF(x1 + chamfer, y2), QPointF(x1 + chamfer + span, y2))
            painter.drawLine(QPointF(x2 - chamfer - span, y2), QPointF(x2 - chamfer, y2))
            painter.drawLine(QPointF(x1, y2 - chamfer), QPointF(x1 + chamfer, y2))
            painter.drawLine(QPointF(x2 - chamfer, y2), QPointF(x2, y2 - chamfer))
        elif edge == "left":
            painter.drawLine(QPointF(x1, y1 + chamfer), QPointF(x1, y1 + chamfer + 8))
            painter.drawLine(QPointF(x1, y2 - chamfer - 8), QPointF(x1, y2 - chamfer))
        elif edge == "right":
            painter.drawLine(QPointF(x2, y1 + chamfer), QPointF(x2, y1 + chamfer + 8))
            painter.drawLine(QPointF(x2, y2 - chamfer - 8), QPointF(x2, y2 - chamfer))

    def _paint_inline_icon(self, painter: QPainter, rect: QRectF, color: QColor) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(color, 1.45, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        self._paint_icon_shape(painter, rect, color)
        painter.restore()

    def _paint_tile_icon(self, painter: QPainter, rect: QRectF, color: QColor) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)

        pen = QPen(color, 1.65, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        self._paint_icon_shape(painter, rect, color)
        painter.restore()

    def _paint_icon_shape(self, painter: QPainter, rect: QRectF, color: QColor) -> None:
        icon_key = self.icon_name
        if not icon_key:
            icon_font = self.font()
            icon_font.setBold(False)
            icon_font.setFamilies(["Segoe UI Symbol", "Segoe MDL2 Assets", "Segoe UI"])
            icon_font.setPointSizeF(13.5)
            painter.setFont(icon_font)
            painter.drawText(rect, Qt.AlignCenter, self.icon_text)
            return

        cx = rect.center().x()
        cy = rect.center().y()
        unit = max(min(rect.width(), rect.height()) / 16.0, 0.65)

        if icon_key == "new":
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            stem_width = 2.6 * unit
            stem_height = 12.2 * unit
            arm_width = 12.2 * unit
            arm_height = 2.6 * unit
            radius = 1.3 * unit
            painter.drawRoundedRect(QRectF(cx - stem_width / 2, cy - stem_height / 2, stem_width, stem_height), radius, radius)
            painter.drawRoundedRect(QRectF(cx - arm_width / 2, cy - arm_height / 2, arm_width, arm_height), radius, radius)
        elif icon_key == "record":
            outer = QRectF(cx - 6.75 * unit, cy - 6.75 * unit, 13.5 * unit, 13.5 * unit)
            inner = QRectF(cx - 2.65 * unit, cy - 2.65 * unit, 5.3 * unit, 5.3 * unit)
            painter.drawEllipse(outer)
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(inner)
        elif icon_key == "stop":
            square = QRectF(cx - 4.2 * unit, cy - 4.2 * unit, 8.4 * unit, 8.4 * unit)
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawRect(square)
        elif icon_key == "play":
            triangle = QPolygonF(
                [
                    QPointF(cx - 3.6 * unit, cy - 5.4 * unit),
                    QPointF(cx - 3.6 * unit, cy + 5.4 * unit),
                    QPointF(cx + 5.6 * unit, cy),
                ]
            )
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(triangle)
        elif icon_key == "pause":
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            bar_width = 2.2 * unit
            bar_height = 11.8 * unit
            bar_gap = 3.1 * unit
            top = cy - bar_height / 2
            left = cx - (bar_gap / 2) - bar_width
            right = cx + (bar_gap / 2)
            radius = bar_width / 2
            painter.drawRoundedRect(QRectF(left, top, bar_width, bar_height), radius, radius)
            painter.drawRoundedRect(QRectF(right, top, bar_width, bar_height), radius, radius)
        elif icon_key == "save":
            body = QRectF(cx - 6.4 * unit, cy - 6 * unit, 12.8 * unit, 11.2 * unit)
            painter.drawRoundedRect(body, 1.4 * unit, 1.4 * unit)
            painter.drawLine(QPointF(body.left() + 2.2 * unit, body.top() + 2.2 * unit), QPointF(body.right() - 4.2 * unit, body.top() + 2.2 * unit))
            painter.drawLine(QPointF(body.left() + 2.2 * unit, body.top() + 4.8 * unit), QPointF(body.right() - 4.2 * unit, body.top() + 4.8 * unit))
            painter.drawRect(QRectF(cx - 4.4 * unit, cy + 0.6 * unit, 8.8 * unit, 3.8 * unit))
            painter.drawLine(QPointF(body.right() - 3.2 * unit, body.top() + 1.2 * unit), QPointF(body.right() - 3.2 * unit, body.top() + 4.8 * unit))
        elif icon_key == "load":
            painter.drawLine(QPointF(cx - 6.4 * unit, cy + 4.8 * unit), QPointF(cx + 6.4 * unit, cy + 4.8 * unit))
            folder = QPolygonF(
                [
                    QPointF(cx - 7.2 * unit, cy - 3.2 * unit),
                    QPointF(cx - 2.0 * unit, cy - 3.2 * unit),
                    QPointF(cx - 0.4 * unit, cy - 5.6 * unit),
                    QPointF(cx + 6.8 * unit, cy - 5.6 * unit),
                    QPointF(cx + 6.8 * unit, cy + 3.2 * unit),
                    QPointF(cx - 7.2 * unit, cy + 3.2 * unit),
                ]
            )
            painter.drawPolygon(folder)
        elif icon_key == "hotkeys":
            keyboard = QRectF(cx - 8 * unit, cy - 5.2 * unit, 16 * unit, 10.4 * unit)
            painter.drawRoundedRect(keyboard, 1.6 * unit, 1.6 * unit)
            for row in range(2):
                key_y = keyboard.top() + 2.3 * unit + row * 3.3 * unit
                for column in range(4):
                    key_x = keyboard.left() + 2.4 * unit + column * 3.3 * unit
                    painter.drawRect(QRectF(key_x, key_y, 1.6 * unit, 1.6 * unit))
        elif icon_key == "logs":
            page = QRectF(cx - 5.6 * unit, cy - 6.4 * unit, 11.2 * unit, 12.8 * unit)
            painter.drawRoundedRect(page, 1.2 * unit, 1.2 * unit)
            painter.drawLine(QPointF(cx - 3.6 * unit, cy - 2.8 * unit), QPointF(cx + 2.8 * unit, cy - 2.8 * unit))
            painter.drawLine(QPointF(cx - 3.6 * unit, cy + 0.2 * unit), QPointF(cx + 2.8 * unit, cy + 0.2 * unit))
            painter.drawLine(QPointF(cx - 3.6 * unit, cy + 3.4 * unit), QPointF(cx + 1.2 * unit, cy + 3.4 * unit))
        elif icon_key == "settings":
            painter.drawEllipse(QRectF(cx - 5.6 * unit, cy - 5.6 * unit, 11.2 * unit, 11.2 * unit))
            painter.drawEllipse(QRectF(cx - 1.8 * unit, cy - 1.8 * unit, 3.6 * unit, 3.6 * unit))
            for dx, dy in ((0, -7), (7, 0), (0, 7), (-7, 0)):
                painter.drawLine(
                    QPointF(cx + dx * unit * 0.72, cy + dy * unit * 0.72),
                    QPointF(cx + dx * unit, cy + dy * unit),
                )
        elif icon_key == "telemetry":
            painter.drawEllipse(QRectF(cx - 2.2 * unit, cy - 2.2 * unit, 4.4 * unit, 4.4 * unit))
            painter.drawEllipse(QRectF(cx - 7.0 * unit, cy - 6.0 * unit, 3.2 * unit, 3.2 * unit))
            painter.drawEllipse(QRectF(cx + 3.8 * unit, cy - 6.0 * unit, 3.2 * unit, 3.2 * unit))
            painter.drawEllipse(QRectF(cx - 1.6 * unit, cy + 3.7 * unit, 3.2 * unit, 3.2 * unit))
            painter.drawLine(QPointF(cx - 2.0 * unit, cy - 1.6 * unit), QPointF(cx - 5.0 * unit, cy - 4.3 * unit))
            painter.drawLine(QPointF(cx + 2.0 * unit, cy - 1.6 * unit), QPointF(cx + 5.0 * unit, cy - 4.3 * unit))
            painter.drawLine(QPointF(cx, cy + 2.2 * unit), QPointF(cx, cy + 3.7 * unit))
        else:
            icon_font = self.font()
            icon_font.setBold(False)
            icon_font.setFamilies(["Segoe UI Symbol", "Segoe MDL2 Assets", "Segoe UI"])
            icon_font.setPointSizeF(13.5)
            painter.setFont(icon_font)
            painter.drawText(rect, Qt.AlignCenter, self.icon_text)


class CollapsiblePanel(QWidget):
    def __init__(self, title: str, content: QWidget, parent: QWidget | None = None, collapsed: bool = False) -> None:
        super().__init__(parent)
        self._title = title
        self._collapsed = collapsed

        self.setObjectName("CollapsiblePanel")
        apply_shadow(self, QColor(7, 15, 28, 110), blur=42, y_offset=14)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.header_button = QToolButton()
        self.header_button.setObjectName("PanelHeaderButton")
        self.header_button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.header_button.setCursor(Qt.PointingHandCursor)
        self.header_button.clicked.connect(self.toggle)
        self.header_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self.header_button)

        self.body = QWidget()
        self.body.setObjectName("PanelBody")
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(18, 0, 18, 18)
        body_layout.setSpacing(16)
        body_layout.addWidget(content)
        layout.addWidget(self.body)

        self._animation = QPropertyAnimation(self.body, b"maximumHeight", self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.finished.connect(self._on_animation_finished)
        self.set_collapsed(collapsed, animate=False)

    def toggle(self) -> None:
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool, animate: bool = True) -> None:
        self._collapsed = collapsed
        self._update_header_text()
        self.body.setVisible(True)

        content_height = max(self.body.layout().sizeHint().height(), 1)
        start_height = self.body.maximumHeight() if self.body.maximumHeight() > 0 else content_height
        end_height = 0 if collapsed else content_height

        if not animate:
            self.body.setMaximumHeight(end_height if collapsed else 16777215)
            self.body.setVisible(not collapsed)
            return

        self._animation.stop()
        self._animation.setStartValue(start_height)
        self._animation.setEndValue(end_height)
        self._animation.start()

    def _on_animation_finished(self) -> None:
        if self._collapsed:
            self.body.setVisible(False)
        else:
            self.body.setMaximumHeight(16777215)

    def _update_header_text(self) -> None:
        chevron = "▶" if self._collapsed else "▼"
        self.header_button.setText(f"{chevron}  {self._title}")


class RuntimeIndicator(QWidget):
    """Always-visible, click-through recording/playback status HUD."""

    STANDARD_COLORS = {
        "recording": ("#E5484D", "rgba(66, 16, 20, 242)"),
        "playing": ("#46A758", "rgba(15, 48, 27, 242)"),
        "paused": ("#F5A524", "rgba(62, 42, 10, 242)"),
    }
    LOCALIZED_COLORS = {
        "recording": ("#F26A74", "rgba(19, 39, 49, 212)"),
        "playing": ("#63D7C7", "rgba(19, 52, 57, 212)"),
        "paused": ("#E9BD66", "rgba(50, 43, 24, 212)"),
    }

    VALID_POSITIONS = {"top_left", "top_center", "top_right", "bottom_left", "bottom_right"}

    def __init__(self, position: str = "top_right", localized: bool = False) -> None:
        flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.localized = localized
        self.mode = "idle"
        self.position = position if position in self.VALID_POSITIONS else "top_right"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setMinimumWidth(220 if localized else 290)
        self.label.setAlignment((Qt.AlignLeft if localized else Qt.AlignCenter) | Qt.AlignVCenter)
        layout.addWidget(self.label)

    def display(self, mode: str, title: str, detail: str) -> None:
        colors = self.LOCALIZED_COLORS if self.localized else self.STANDARD_COLORS
        if mode not in colors:
            self.hide_indicator()
            return
        self.mode = mode
        accent, background = colors[mode]
        self.label.setText(f"⌁  {title}\n     {detail}" if self.localized else f"{title}\n{detail}")
        self.label.setStyleSheet(
            f"""
            QLabel {{
                color: #FFFFFF;
                background: {background};
                border: {1 if self.localized else 2}px solid {accent};
                border-radius: {11 if self.localized else 12}px;
                padding: {'7px 11px' if self.localized else '12px 18px'};
                font-family: "Segoe UI", "SF Pro Text";
                font-size: {11 if self.localized else 14}px;
                font-weight: 700;
            }}
            """
        )
        self.adjustSize()
        self.reposition()
        if not self.isVisible():
            self.show()
        self.raise_()

    def set_position(self, position: str) -> None:
        self.position = position if position in self.VALID_POSITIONS else "top_right"
        self.reposition()

    def reposition(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            margin = 16 if self.localized else 24
            x_positions = {
                "top_left": area.left() + margin,
                "bottom_left": area.left() + margin,
                "top_center": area.center().x() - self.width() // 2,
                "top_right": area.right() - self.width() - margin,
                "bottom_right": area.right() - self.width() - margin,
            }
            y = area.bottom() - self.height() - margin if self.position.startswith("bottom") else area.top() + margin
            self.move(x_positions[self.position], y)

    def hide_indicator(self) -> None:
        self.mode = "idle"
        self.hide()


class SmartMouseWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.localized_edition = is_localized()
        self.product_name = product_name()
        self.settings = load_settings()
        self.ui_queue: Queue[tuple[str, str]] = Queue()
        self.recorder = Recorder()
        self.run_logger = RunLogger()
        self._last_run_cache = self._read_last_run_summary()
        self.telemetry = None
        self.player = Player(run_logger=self.run_logger)
        self.player.set_callbacks(self._on_player_status, self._on_player_finished)
        if self.telemetry is not None:
            self.player.set_run_summary_callback(self.telemetry.queue_run)
        self.hotkeys = HotkeyManager()

        self.current_script: Script = create_default_script()
        self.current_path: str = ""
        self.current_block_id: str | None = self.current_script.blocks[0].id
        self._recording_block_id: str | None = None
        self._active_recording_mode = "both"
        self.selected_event_id: str | None = None
        self._synchronizing_selection = False
        self._workspace_expanded: bool | None = None
        self.workspace_panels: list[CollapsiblePanel] = []
        self.toolbar_buttons: list[CommandButton] = []
        self.toolbar_dividers: list[QWidget] = []

        self.setWindowTitle(self.product_name)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(STARTUP_WIDTH, STARTUP_HEIGHT)
        self.resize(STARTUP_WIDTH, STARTUP_HEIGHT)
        self._build_ui()
        self.runtime_indicator = RuntimeIndicator(self.settings.hud_position, localized=self.localized_edition)
        self._apply_styles()
        self._setup_tray()
        self._setup_timer()
        self._load_last_script_if_available()
        self._refresh_all()
        self._apply_workspace_mode(expanded=False, animate=False)
        self.hotkeys.start()
        self._refresh_hotkey_bindings()
        QTimer.singleShot(500, self._show_platform_permission_notice)

    def _show_platform_permission_notice(self) -> None:
        adapter = get_platform_adapter()
        if adapter.name != "macos":
            return
        status = adapter.permission_status()
        missing = []
        if status.accessibility is not True:
            missing.append("Accessibility")
        if status.input_monitoring is not True:
            missing.append("Input Monitoring")
        if status.screen_recording is not True:
            missing.append("Screen & System Audio Recording")
        if not missing:
            return
        QMessageBox.warning(
            self,
            "macOS Permissions Required",
            f"{self.product_name} needs the following permissions in System Settings > "
            "Privacy & Security:\n\n• "
            + "\n• ".join(missing)
            + f"\n\nRestart {self.product_name} after granting them.",
        )

    def _build_ui(self) -> None:
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setCentralWidget(self.scroll_area)

        canvas = QWidget()
        canvas.setObjectName("Canvas")
        self.canvas = canvas
        self.scroll_area.setWidget(canvas)

        self.root_layout = QVBoxLayout(canvas)
        self.root_layout.setContentsMargins(10, 10, 10, 6)
        self.root_layout.setSpacing(0)

        self.content_frame = QWidget()
        self.content_frame.setObjectName("ContentFrame")
        self.content_frame.setMaximumWidth(EXPANDED_MAX_WIDTH)
        self.content_frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.root_layout.addWidget(self.content_frame, 0, Qt.AlignTop | Qt.AlignHCenter)

        self.content_root = QVBoxLayout(self.content_frame)
        self.content_root.setContentsMargins(0, 0, 0, 0)
        self.content_root.setSpacing(10)

        self.landing_widget = QWidget()
        self.landing_widget.setObjectName("LandingWidget")
        self.landing_widget.setFixedWidth(LANDING_SURFACE_WIDTH)
        apply_shadow(self.landing_widget, QColor(12, 10, 10, 140), blur=28, y_offset=10)
        landing_layout = QVBoxLayout(self.landing_widget)
        landing_layout.setContentsMargins(14, 12, 14, 12)
        landing_layout.setSpacing(8)

        landing_grid = QGridLayout()
        landing_grid.setContentsMargins(0, 0, 0, 0)
        landing_grid.setHorizontalSpacing(8)
        landing_grid.setVerticalSpacing(8)

        self.btn_landing_new = self._landing_button("New", "secondary", "new")
        self.btn_landing_record = self._landing_button("Record", "record", "record")
        self.btn_landing_stop = self._landing_button("Stop", "danger", "stop")
        self.btn_landing_play = self._landing_button("Play", "primary", "play")
        self.btn_landing_pause = self._landing_button("Pause", "ghost", "pause")
        self.btn_landing_save = self._landing_button("Save", "ghost", "save")
        self.btn_landing_load = self._landing_button("Load", "ghost", "load")
        self.btn_landing_hotkey = None
        self.btn_landing_logs = None
        self.btn_landing_settings = None
        if self.localized_edition:
            self.btn_landing_settings = self._landing_button("Settings", "ghost", "settings")
        else:
            self.btn_landing_hotkey = self._landing_button("Hotkey", "ghost", "hotkeys")
            self.btn_landing_logs = self._landing_button("Logs", "ghost", "logs")
        self.btn_landing_telemetry = None
        if not self.localized_edition:
            self.btn_landing_telemetry = self._landing_button("Telemetry", "ghost", "telemetry")

        landing_buttons = [
            self.btn_landing_new,
            self.btn_landing_record,
            self.btn_landing_stop,
            self.btn_landing_play,
            self.btn_landing_pause,
            self.btn_landing_save,
            self.btn_landing_load,
        ]
        for button in (self.btn_landing_hotkey, self.btn_landing_logs, self.btn_landing_settings):
            if button is not None:
                landing_buttons.append(button)
        if self.btn_landing_telemetry is not None:
            landing_buttons.append(self.btn_landing_telemetry)
        for index, button in enumerate(landing_buttons):
            row = index // 3
            column = index % 3
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            landing_grid.addWidget(button, row, column)
        for row in range((len(landing_buttons) + 2) // 3):
            landing_grid.setRowStretch(row, 1)
        for column in range(3):
            landing_grid.setColumnStretch(column, 1)
        landing_layout.addLayout(landing_grid)
        self.content_root.addWidget(self.landing_widget, 0, Qt.AlignTop | Qt.AlignHCenter)

        self.full_main_widget = QWidget()
        self.full_main_widget.setObjectName("FullMainWidget")
        full_main_layout = QVBoxLayout(self.full_main_widget)
        full_main_layout.setContentsMargins(0, 0, 0, 0)
        full_main_layout.setSpacing(18)

        hero_card = QWidget()
        hero_card.setObjectName("HeroCard")
        apply_shadow(hero_card, QColor(20, 8, 8, 180), blur=34, y_offset=12)
        hero_layout = QHBoxLayout(hero_card)
        hero_layout.setContentsMargins(24, 20, 24, 20)
        hero_layout.setSpacing(18)

        title_box = QVBoxLayout()
        title_box.setSpacing(6)
        localized_suffix = ""
        app_title = QLabel(
            f"<span style='color:{'#63d7c7' if self.localized_edition else '#ef4444'};'>Smart</span>"
            "<span style='color:#f3f4f6;'>Mouse</span>"
            + localized_suffix
        )
        app_title.setObjectName("AppTitle")
        subtitle = "A macro automation shell for recording, playback, hotkeys, conditions, and logs."
        if self.localized_edition:
            subtitle += " All automation data remains on this device."
        app_subtitle = QLabel(subtitle)
        app_subtitle.setObjectName("Subtitle")
        app_subtitle.setWordWrap(True)
        title_box.addWidget(app_title)
        title_box.addWidget(app_subtitle)

        self.header_meta_widget = QWidget()
        meta_row = QHBoxLayout(self.header_meta_widget)
        meta_row.setContentsMargins(0, 6, 0, 0)
        meta_row.setSpacing(10)
        self.status_script_chip = self._create_meta_chip("Script", "Untitled")
        self.status_steps_chip = self._create_meta_chip("Steps", "0")
        self.status_last_run_chip = self._create_meta_chip("Last Run", "Never")
        meta_row.addWidget(self.status_script_chip)
        meta_row.addWidget(self.status_steps_chip)
        meta_row.addWidget(self.status_last_run_chip)
        meta_row.addStretch(1)
        title_box.addWidget(self.header_meta_widget)
        self.header_meta_widget.setVisible(False)
        hero_layout.addLayout(title_box, 35)

        actions_host = QWidget()
        actions_host.setObjectName("ActionDeck")
        actions_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        actions_layout = QHBoxLayout(actions_host)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(8)

        self.btn_new = self._toolbar_button("New", "secondary", "Start a fresh script draft.", "new")
        self.btn_record = self._toolbar_button("Record", "record", "Capture a new sequence into the selected block.", "record")
        self.btn_stop = self._toolbar_button("Stop", "danger", "Emergency stop for recording or playback.", "stop")
        self.btn_play = self._toolbar_button("Play", "primary", "Run the current script with the selected playback settings.", "play")
        self.btn_pause = self._toolbar_button("Pause", "ghost", "Pause or resume playback.", "pause")
        self.btn_save = self._toolbar_button("Save", "ghost", "Save the current script to disk.", "save")
        self.btn_load = self._toolbar_button("Load", "ghost", "Open an existing SmartMouse script.", "load")
        self.btn_hotkeys = None
        self.btn_logs = None
        self.btn_settings = None
        if self.localized_edition:
            self.btn_settings = self._toolbar_button("Settings", "ghost", "Open application preferences, hotkeys, and logs.", "settings")
        else:
            self.btn_hotkeys = self._toolbar_button("Hotkeys", "ghost", "Edit global and script hotkeys.", "hotkeys")
            self.btn_logs = self._toolbar_button("Logs", "ghost", "Open the recent automation run log.", "logs")
        self.btn_telemetry = None
        if not self.localized_edition:
            self.btn_telemetry = self._toolbar_button(
                "Telemetry", "ghost", "Enroll this device and view run-summary upload status.", "telemetry"
            )
        self.toolbar_buttons = [
            self.btn_new,
            self.btn_record,
            self.btn_stop,
            self.btn_play,
            self.btn_pause,
            self.btn_save,
            self.btn_load,
        ]
        for button in (self.btn_hotkeys, self.btn_logs, self.btn_settings):
            if button is not None:
                self.toolbar_buttons.append(button)
        if self.btn_telemetry is not None:
            self.toolbar_buttons.append(self.btn_telemetry)
        self.toolbar_dividers = [self._toolbar_divider(), self._toolbar_divider()]
        toolbar_items = [
            self.btn_new,
            self.btn_record,
            self.btn_stop,
            self.btn_play,
            self.btn_pause,
            self.toolbar_dividers[0],
            self.btn_save,
            self.btn_load,
            self.toolbar_dividers[1],
        ]
        for button in (self.btn_hotkeys, self.btn_logs, self.btn_settings):
            if button is not None:
                toolbar_items.append(button)
        if self.btn_telemetry is not None:
            toolbar_items.append(self.btn_telemetry)
        for item in toolbar_items:
            actions_layout.addWidget(item)
        hero_layout.addWidget(actions_host, 45)

        status_cluster = QWidget()
        status_cluster.setObjectName("StatusCluster")
        status_cluster.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        cluster_layout = QVBoxLayout(status_cluster)
        cluster_layout.setContentsMargins(0, 0, 0, 0)
        cluster_layout.setSpacing(8)
        self.status_chip = QLabel("● Idle")
        self.status_chip.setObjectName("StatusChip")
        self.status_chip.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.status_card_hint = QLabel("Ready to automate")
        self.status_card_hint.setObjectName("StatusHint")
        cluster_layout.addWidget(self.status_chip)
        cluster_layout.addWidget(self.status_card_hint)
        hero_layout.addWidget(status_cluster, 20)
        full_main_layout.addWidget(hero_card)

        self.btn_record.clicked.connect(self.on_record)
        self.btn_stop.clicked.connect(self.on_stop)
        self.btn_play.clicked.connect(self.on_play)
        self.btn_pause.clicked.connect(self.on_pause)
        self.btn_new.clicked.connect(self.on_new_script)
        self.btn_save.clicked.connect(self.on_save_script)
        self.btn_load.clicked.connect(self.on_load_script)
        if self.btn_hotkeys is not None:
            self.btn_hotkeys.clicked.connect(self.on_hotkeys)
        if self.btn_logs is not None:
            self.btn_logs.clicked.connect(self.on_logs)
        if self.btn_settings is not None:
            self.btn_settings.clicked.connect(self.on_settings)
        if self.btn_telemetry is not None:
            self.btn_telemetry.clicked.connect(self.on_telemetry)
        self.btn_landing_new.clicked.connect(self.on_new_script)
        self.btn_landing_record.clicked.connect(self.on_record)
        self.btn_landing_stop.clicked.connect(self.on_stop)
        self.btn_landing_play.clicked.connect(self.on_play)
        self.btn_landing_pause.clicked.connect(self.on_pause)
        self.btn_landing_save.clicked.connect(self.on_save_script)
        self.btn_landing_load.clicked.connect(self.on_load_script)
        if self.btn_landing_hotkey is not None:
            self.btn_landing_hotkey.clicked.connect(self.on_hotkeys)
        if self.btn_landing_logs is not None:
            self.btn_landing_logs.clicked.connect(self.on_logs)
        if self.btn_landing_settings is not None:
            self.btn_landing_settings.clicked.connect(self.on_settings)
        if self.btn_landing_telemetry is not None:
            self.btn_landing_telemetry.clicked.connect(self.on_telemetry)

        self.workspace_widget = QWidget()
        self.workspace_widget.setObjectName("WorkspaceWidget")
        self.workspace_widget.setMinimumWidth(0)

        workspace_layout = QVBoxLayout(self.workspace_widget)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(18)

        columns = QHBoxLayout()
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(18)

        left_column = QWidget()
        left_layout = QVBoxLayout(left_column)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(18)
        left_column.setFixedWidth(476)
        self.left_column = left_column

        right_column = QWidget()
        right_layout = QVBoxLayout(right_column)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(18)
        self.right_column = right_column
        self.actions_host = actions_host
        self.status_cluster = status_cluster

        self.script_panel = self._build_script_panel()
        self.playback_panel = self._build_playback_panel()
        self.blocks_panel = self._build_blocks_panel()
        left_layout.addWidget(self.script_panel)
        left_layout.addWidget(self.playback_panel)
        left_layout.addWidget(self.blocks_panel)
        left_layout.addStretch(1)

        self.steps_panel = self._build_steps_panel()
        self.logs_panel = self._build_logs_panel()
        self.status_panel = self._build_status_panel()
        self.timeline_panel = self._build_timeline_panel()
        self.event_editor_panel = self._build_event_editor_panel()
        self.live_inspector_panel = self._build_live_inspector_panel()
        self.stats_panel = self._build_stats_panel()

        self.status_panel.setVisible(False)
        self.timeline_panel.setVisible(False)
        self.event_editor_panel.setVisible(False)
        self.live_inspector_panel.setVisible(False)
        self.stats_panel.setVisible(False)

        right_layout.addWidget(self.steps_panel, 3)
        right_layout.addWidget(self.logs_panel, 1)

        self.workspace_panels = [
            self.script_panel,
            self.playback_panel,
            self.blocks_panel,
            self.steps_panel,
            self.logs_panel,
            self.timeline_panel,
            self.event_editor_panel,
            self.status_panel,
            self.live_inspector_panel,
            self.stats_panel,
        ]

        columns.addWidget(left_column, 33)
        columns.addWidget(right_column, 67)
        workspace_layout.addLayout(columns, 1)

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 0, 0, 0)
        footer_row.setSpacing(12)
        self.footer_note = QLabel("")
        self.footer_note.setObjectName("FooterNote")
        self.footer_note.setWordWrap(True)
        self.footer_version = QLabel("")
        self.footer_version.setObjectName("FooterVersion")
        footer_row.addWidget(self.footer_note, 1)
        footer_row.addWidget(self.footer_version, 0, Qt.AlignRight)
        workspace_layout.addLayout(footer_row)

        full_main_layout.addWidget(self.workspace_widget)
        self.content_root.addWidget(self.full_main_widget)

        self.statusbar = QStatusBar()
        self.statusbar.setSizeGripEnabled(False)
        self.statusbar_state_label = QLabel("Idle")
        self.statusbar_state_label.setObjectName("FooterStatusChip")
        self.statusbar_version_label = QLabel(self.product_name)
        self.statusbar_version_label.setObjectName("FooterVersion")
        self.statusbar.addPermanentWidget(self.statusbar_state_label)
        self.statusbar.addPermanentWidget(self.statusbar_version_label)
        self.setStatusBar(self.statusbar)

    def _build_script_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        self.path_banner = QLabel("Draft script")
        self.path_banner.setObjectName("PathBanner")
        self.path_banner.setWordWrap(True)
        layout.addWidget(self.path_banner)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(SPACING_XS)
        form.setHorizontalSpacing(14)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Script name")
        self.description_edit = QTextEdit()
        self.description_edit.setPlaceholderText("Describe what this automation does and when to use it.")
        self.description_edit.setFixedHeight(110)
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("finance, onboarding, QA")

        form.addRow("Name", self.name_edit)
        form.addRow("Description", self.description_edit)
        form.addRow("Tags", self.tags_edit)
        layout.addLayout(form)

        self.profile_hint = QLabel("Save your automation as a .smscript file so it is easy to keep, share, and load later.")
        self.profile_hint.setObjectName("MutedText")
        self.profile_hint.setWordWrap(True)
        layout.addWidget(self.profile_hint)
        self.path_banner.setVisible(False)
        self.profile_hint.setVisible(False)
        return CollapsiblePanel("SCRIPT PROFILE", content)

    def _build_playback_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(0, 1000000)
        self.repeat_spin.setToolTip("0 or blank = repeat forever")
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.1, 10.0)
        self.speed_spin.setSingleStep(0.1)
        self.start_delay_spin = QSpinBox()
        self.start_delay_spin.setRange(0, 3600000)
        self.loop_delay_spin = QSpinBox()
        self.loop_delay_spin.setRange(0, 3600000)
        self.fixed_delay_check = QCheckBox("Use fixed delay for every step")
        self.fixed_delay_spin = QSpinBox()
        self.fixed_delay_spin.setRange(0, 3600000)
        self.recording_mode_combo = WheelGuardComboBox(content)
        self.recording_mode_combo.addItem("Mouse + Keyboard", "both")
        self.recording_mode_combo.addItem("Mouse only", "mouse")
        self.recording_mode_combo.addItem("Keyboard only", "keyboard")
        mode_index = self.recording_mode_combo.findData(self.settings.recording_mode)
        self.recording_mode_combo.setCurrentIndex(max(mode_index, 0))
        self.recording_mode_combo.currentIndexChanged.connect(self._on_recording_preference_changed)

        self.hud_position_combo = WheelGuardComboBox(content)
        self.hud_position_combo.addItem("Top right", "top_right")
        self.hud_position_combo.addItem("Top center", "top_center")
        self.hud_position_combo.addItem("Top left", "top_left")
        self.hud_position_combo.addItem("Bottom right", "bottom_right")
        self.hud_position_combo.addItem("Bottom left", "bottom_left")
        hud_index = self.hud_position_combo.findData(self.settings.hud_position)
        self.hud_position_combo.setCurrentIndex(max(hud_index, 0))
        self.hud_position_combo.currentIndexChanged.connect(self._on_hud_position_changed)
        self.hud_visible_check = QCheckBox("Show the floating recording / playback indicator", content)
        self.hud_visible_check.setChecked(self.settings.hud_visible)
        self.hud_visible_check.toggled.connect(self._on_hud_visibility_changed)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(10)
        form.setHorizontalSpacing(12)
        repeat_label = QLabel("Repeat Count")
        start_delay_label = QLabel("Start Delay (ms)")
        speed_label = QLabel("Speed")
        loop_delay_label = QLabel("Loop Delay (ms)")
        fixed_delay_label = QLabel("Fixed Delay (ms)")
        for label in (
            repeat_label,
            start_delay_label,
            speed_label,
            loop_delay_label,
            fixed_delay_label,
        ):
            label.setMinimumWidth(132)
        form.addRow(repeat_label, self.repeat_spin)
        form.addRow(start_delay_label, self.start_delay_spin)
        form.addRow(speed_label, self.speed_spin)
        form.addRow(loop_delay_label, self.loop_delay_spin)
        form.addRow(fixed_delay_label, self.fixed_delay_spin)
        layout.addLayout(form)
        layout.addWidget(self.fixed_delay_check)
        self.recording_mode_combo.hide()
        self.hud_position_combo.hide()
        self.hud_visible_check.hide()
        return CollapsiblePanel("PLAYBACK CONTROLS", content)

    def _on_recording_preference_changed(self, _index: int = -1) -> None:
        self.settings.recording_mode = self.recording_mode_combo.currentData() or "both"
        save_settings(self.settings)

    def _on_hud_position_changed(self, _index: int = -1) -> None:
        self.settings.hud_position = self.hud_position_combo.currentData() or "top_right"
        if hasattr(self, "runtime_indicator"):
            self.runtime_indicator.set_position(self.settings.hud_position)
        save_settings(self.settings)

    def _on_hud_visibility_changed(self, visible: bool) -> None:
        self.settings.hud_visible = visible
        if not visible and hasattr(self, "runtime_indicator"):
            self.runtime_indicator.hide_indicator()
        elif visible:
            self._update_runtime_status()
        save_settings(self.settings)

    def _build_blocks_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        self.blocks_tree = QTreeWidget()
        self.blocks_tree.setHeaderLabels(["Block", "Condition"])
        self.blocks_tree.setRootIsDecorated(False)
        self.blocks_tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.blocks_tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.blocks_tree.itemSelectionChanged.connect(self.on_block_selection_changed)
        self.blocks_tree.itemChanged.connect(self.on_block_item_changed)
        layout.addWidget(self.blocks_tree)

        buttons = QHBoxLayout()
        buttons.setSpacing(SPACING_XS)
        self.btn_add_block = self._small_button("Add Block", "record")
        self.btn_edit_block = self._small_button("Edit", "ghost")
        self.btn_delete_block = self._small_button("Delete", "danger")
        self.btn_duplicate_block = self._small_button("Duplicate", "ghost")
        self.btn_add_block.clicked.connect(self.on_add_block)
        self.btn_edit_block.clicked.connect(self.on_edit_block)
        self.btn_delete_block.clicked.connect(self.on_delete_block)
        self.btn_duplicate_block.clicked.connect(self.on_duplicate_block)
        for button in (self.btn_add_block, self.btn_edit_block, self.btn_delete_block, self.btn_duplicate_block):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        self.blocks_summary = QLabel("Blocks let you split flows, add conditions, and create fallback routes.")
        self.blocks_summary.setObjectName("MutedText")
        self.blocks_summary.setWordWrap(True)
        layout.addWidget(self.blocks_summary)
        return CollapsiblePanel("BLOCKS / IF-ELSE FLOW", content)

    def _build_steps_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        toolbar_row = QHBoxLayout()
        toolbar_row.setSpacing(SPACING_XS)

        heading_box = QVBoxLayout()
        heading_box.setContentsMargins(0, 0, 0, 0)
        heading_box.setSpacing(4)
        self.steps_heading = QLabel("RECORDED STEPS / EVENT EDITOR")
        self.steps_heading.setObjectName("SectionIntro")
        self.selected_block_badge = QLabel("Main Block")
        self.selected_block_badge.setObjectName("InlineBadge")
        heading_box.addWidget(self.steps_heading)
        heading_box.addWidget(self.selected_block_badge, 0, Qt.AlignLeft)
        toolbar_row.addLayout(heading_box, 1)

        self.event_search_edit = QLineEdit()
        self.event_search_edit.setObjectName("SearchField")
        self.event_search_edit.setPlaceholderText("Search steps...")
        self.event_search_edit.setMinimumWidth(300)
        self.event_search_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.event_search_edit.textChanged.connect(self._refresh_events_table)
        toolbar_row.addWidget(self.event_search_edit, 1)
        layout.addLayout(toolbar_row)

        self.steps_stack_host = QWidget()
        self.steps_stack = QStackedLayout(self.steps_stack_host)
        self.steps_stack.setContentsMargins(0, 0, 0, 0)

        empty_state = QWidget()
        empty_layout = QVBoxLayout(empty_state)
        empty_layout.setContentsMargins(24, 32, 24, 32)
        empty_layout.setSpacing(12)
        empty_layout.setAlignment(Qt.AlignCenter)
        empty_icon = QLabel("◎")
        empty_icon.setObjectName("EmptyStateIcon")
        empty_icon.setAlignment(Qt.AlignCenter)
        empty_title = QLabel("No steps recorded yet.")
        empty_title.setObjectName("EmptyStateTitle")
        empty_title.setAlignment(Qt.AlignCenter)
        empty_body = QLabel("Click Record to begin automation, or Load to inspect an existing script.")
        empty_body.setObjectName("MutedText")
        empty_body.setWordWrap(True)
        empty_body.setAlignment(Qt.AlignCenter)
        self.btn_empty_record = CommandButton("Record First Steps", role="record")
        self.btn_empty_record.clicked.connect(self.on_record)
        empty_layout.addWidget(empty_icon)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_body)
        empty_layout.addWidget(self.btn_empty_record, 0, Qt.AlignCenter)
        self.steps_stack.addWidget(empty_state)

        table_host = QWidget()
        table_layout = QVBoxLayout(table_host)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(0)

        self.events_table = QTableWidget(0, 6)
        self.events_table.setHorizontalHeaderLabels(["#", "Time (s)", "Delay (ms)", "Type", "Details", "Position"])
        self.events_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.events_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.events_table.setToolTip("Use Shift for a range, Ctrl/Cmd for individual steps, or Ctrl/Cmd+A for all visible steps.")
        self.events_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.events_table.setAlternatingRowColors(False)
        self.events_table.setShowGrid(True)
        self.events_table.setMouseTracking(True)
        self.events_table.verticalHeader().setVisible(False)
        self.events_table.verticalHeader().setDefaultSectionSize(38)
        self.events_table.horizontalHeader().setStretchLastSection(False)
        self.events_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.events_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.events_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.events_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.events_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.events_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.events_table.cellDoubleClicked.connect(self.on_edit_event)
        self.events_table.itemSelectionChanged.connect(self.on_event_selection_changed)
        self.events_table.setMinimumHeight(360)
        table_layout.addWidget(self.events_table)
        self.steps_stack.addWidget(table_host)
        layout.addWidget(self.steps_stack_host)

        action_row = QHBoxLayout()
        action_row.setSpacing(SPACING_XS)
        self.btn_duplicate_event = self._small_button("Duplicate Step", "ghost")
        self.btn_delete_event = self._small_button("Delete Step", "danger")
        self.btn_move_up = self._small_button("Move Up", "ghost")
        self.btn_move_down = self._small_button("Move Down", "ghost")
        self.btn_duplicate_event.clicked.connect(self.on_duplicate_event)
        self.btn_delete_event.clicked.connect(self.on_delete_event)
        self.btn_move_up.clicked.connect(lambda: self.on_move_event(-1))
        self.btn_move_down.clicked.connect(lambda: self.on_move_event(1))
        for button in (
            self.btn_duplicate_event,
            self.btn_delete_event,
            self.btn_move_up,
            self.btn_move_down,
        ):
            action_row.addWidget(button)
        action_row.addStretch(1)
        layout.addLayout(action_row)
        self.btn_move_to_block = self._small_button("Move to Block…", "secondary")
        self.btn_move_to_block.clicked.connect(self.on_move_to_block)
        layout.addWidget(self.btn_move_to_block, 0, Qt.AlignLeft)
        return CollapsiblePanel("RECORDED STEPS / EVENT EDITOR", content)

    def _build_logs_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        header_row = QHBoxLayout()
        header_row.setSpacing(SPACING_XS)
        self.logs_heading = QLabel("LOGS")
        self.logs_heading.setObjectName("SectionIntro")
        header_row.addWidget(self.logs_heading)
        header_row.addStretch(1)

        self.btn_clear_logs = self._small_button("Clear", "ghost")
        self.btn_export_logs = self._small_button("Export", "secondary")
        self.btn_clear_logs.clicked.connect(self.on_clear_logs)
        self.btn_export_logs.clicked.connect(self.on_export_logs)
        header_row.addWidget(self.btn_clear_logs)
        header_row.addWidget(self.btn_export_logs)
        layout.addLayout(header_row)

        self.logs_list = QListWidget()
        self.logs_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.logs_list.setAlternatingRowColors(True)
        layout.addWidget(self.logs_list)
        return CollapsiblePanel("LOGS", content)

    def _build_timeline_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        intro = QLabel("Timeline view makes it easier to scan event order and timing at a glance.")
        intro.setObjectName("MutedText")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.timeline_list = QListWidget()
        self.timeline_list.itemSelectionChanged.connect(self.on_timeline_selection_changed)
        layout.addWidget(self.timeline_list)
        return CollapsiblePanel("Timeline", content, collapsed=False)

    def _build_event_editor_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        self.event_editor_title = QLabel("Select a step to inspect or edit it.")
        self.event_editor_title.setObjectName("SectionIntro")
        layout.addWidget(self.event_editor_title)

        details_grid = QGridLayout()
        details_grid.setContentsMargins(0, 0, 0, 0)
        details_grid.setHorizontalSpacing(SPACING_SM)
        details_grid.setVerticalSpacing(SPACING_XS)

        self.event_type_value = self._inspector_value("Waiting for selection")
        self.event_timing_value = self._inspector_value("-")
        self.event_position_value = self._inspector_value("-")
        self.event_input_value = self._inspector_value("-")

        details_grid.addWidget(self._inspector_pair("Event", self.event_type_value), 0, 0)
        details_grid.addWidget(self._inspector_pair("Timing", self.event_timing_value), 0, 1)
        details_grid.addWidget(self._inspector_pair("Position", self.event_position_value), 1, 0)
        details_grid.addWidget(self._inspector_pair("Input", self.event_input_value), 1, 1)
        layout.addLayout(details_grid)

        self.event_description_value = QLabel("No event is selected yet.")
        self.event_description_value.setObjectName("InspectorParagraph")
        self.event_description_value.setWordWrap(True)
        layout.addWidget(self.event_description_value)

        buttons = QHBoxLayout()
        buttons.setSpacing(SPACING_XS)
        self.btn_edit_selected = self._small_button("✎ Edit Selected", "secondary")
        self.btn_duplicate_selected = self._small_button("⧉ Duplicate", "ghost")
        self.btn_delete_selected = self._small_button("－ Delete", "danger")
        self.btn_edit_selected.clicked.connect(self.on_edit_selected_event)
        self.btn_duplicate_selected.clicked.connect(self.on_duplicate_event)
        self.btn_delete_selected.clicked.connect(self.on_delete_event)
        for button in (self.btn_edit_selected, self.btn_duplicate_selected, self.btn_delete_selected):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return CollapsiblePanel("Event Editor", content)

    def _build_status_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        self.runtime_status_label = QLabel("● Idle")
        self.runtime_status_label.setObjectName("RuntimeHero")
        self.runtime_status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.runtime_status_label)

        self.status_script_value = self._inspector_value("Untitled SmartMouse Script")
        self.status_block_value = self._inspector_value("Main Block")
        self.status_steps_value = self._inspector_value("0")
        self.status_last_run_value = self._inspector_value("Never")

        layout.addWidget(self._inspector_pair("Script", self.status_script_value))
        layout.addWidget(self._inspector_pair("Selected Block", self.status_block_value))
        layout.addWidget(self._inspector_pair("Steps Executed", self.status_steps_value))
        layout.addWidget(self._inspector_pair("Last Run", self.status_last_run_value))
        return CollapsiblePanel("Status", content)

    def _build_live_inspector_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        self.live_block_name = self._inspector_value("Main Block")
        self.live_condition = self._inspector_value("Always")
        self.live_notes = QLabel("Select a block to view its notes and fallback behavior.")
        self.live_notes.setObjectName("InspectorParagraph")
        self.live_notes.setWordWrap(True)
        self.live_script_tags = self._inspector_value("No tags")

        layout.addWidget(self._inspector_pair("Block", self.live_block_name))
        layout.addWidget(self._inspector_pair("Condition", self.live_condition))
        layout.addWidget(self._inspector_pair("Tags", self.live_script_tags))
        layout.addWidget(self._inspector_pair("Notes", self.live_notes))
        return CollapsiblePanel("Live Inspector", content)

    def _build_stats_panel(self) -> CollapsiblePanel:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)

        stats_grid = QGridLayout()
        stats_grid.setContentsMargins(0, 0, 0, 0)
        stats_grid.setHorizontalSpacing(SPACING_XS)
        stats_grid.setVerticalSpacing(SPACING_XS)

        self.metric_active_blocks = self._metric_tile("Active Blocks")
        self.metric_block_steps = self._metric_tile("Steps In Block")
        self.metric_total_steps = self._metric_tile("Total Steps")
        self.metric_loop_mode = self._metric_tile("Loop Mode")
        self.metric_speed = self._metric_tile("Speed")
        self.metric_hotkey = self._metric_tile("Quick Run")

        for index, widget in enumerate(
            (
                self.metric_active_blocks[0],
                self.metric_block_steps[0],
                self.metric_total_steps[0],
                self.metric_loop_mode[0],
                self.metric_speed[0],
                self.metric_hotkey[0],
            )
        ):
            stats_grid.addWidget(widget, index // 2, index % 2)

        layout.addLayout(stats_grid)
        return CollapsiblePanel("Playback Stats", content)

    def _apply_styles(self) -> None:
        up_arrow_url = asset_url("spin_up_arrow.svg")
        down_arrow_url = asset_url("spin_down_arrow.svg")
        QApplication.instance().setStyleSheet(
            """
            QMainWindow, QWidget {
                background: #0b0b10;
                color: #f3f4f6;
                font-family: "Segoe UI", "IBM Plex Sans";
                font-size: 13px;
            }
            #Canvas {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #070708, stop:0.45 #111217, stop:1 #1d0f12);
            }
            #ContentFrame {
                background: transparent;
            }
            QScrollArea {
                border: 0;
                background: transparent;
            }
            #LandingWidget, #HeroCard, #CollapsiblePanel {
                background: rgba(16, 16, 20, 0.97);
                border: 1px solid rgba(239, 68, 68, 0.14);
                border-radius: 18px;
            }
            #LandingWidget {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(12, 16, 22, 0.98), stop:0.55 rgba(15, 18, 25, 0.99), stop:1 rgba(18, 11, 16, 0.99));
                border: 1px solid rgba(112, 139, 174, 0.16);
            }
            #FullMainWidget, #WorkspaceWidget {
                background: transparent;
            }
            #AppTitle {
                font-size: 34px;
                font-weight: 800;
                color: #f7fbff;
                letter-spacing: 0.5px;
            }
            #Subtitle {
                font-size: 14px;
                color: #a1a1aa;
            }
            #StatusCluster {
                background: rgba(20, 20, 25, 0.98);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 16px;
                min-width: 180px;
            }
            #StatusChip, #RuntimeHero {
                padding: 10px 14px;
                border-radius: 14px;
                border: 1px solid rgba(239, 68, 68, 0.28);
                background: rgba(34, 17, 20, 0.95);
                color: #f8d7da;
                font-weight: 700;
            }
            #StatusHint {
                color: #b4b4bc;
                padding-left: 14px;
                padding-right: 14px;
                padding-bottom: 8px;
            }
            #ToolbarDivider {
                background: rgba(255, 255, 255, 0.12);
                border-radius: 1px;
            }
            QLabel[statusKind="idle"] {
                background: rgba(34, 17, 20, 0.95);
                border: 1px solid rgba(239, 68, 68, 0.25);
                color: #f3f4f6;
            }
            QLabel[statusKind="recording"] {
                background: rgba(127, 29, 29, 0.34);
                border: 1px solid rgba(248, 113, 113, 0.52);
                color: #ffe4e6;
            }
            QLabel[statusKind="paused"] {
                background: rgba(68, 37, 18, 0.34);
                border: 1px solid rgba(245, 158, 11, 0.42);
                color: #fde68a;
            }
            QLabel[statusKind="playing"] {
                background: rgba(69, 10, 10, 0.46);
                border: 1px solid rgba(248, 113, 113, 0.48);
                color: #ffe4e6;
            }
            #MetaChip {
                background: rgba(24, 24, 29, 0.92);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
                padding: 8px 12px;
            }
            #MetaLabel {
                color: #9f9faa;
                font-size: 12px;
                font-weight: 600;
            }
            #MetaValue {
                color: #fafafa;
                font-size: 13px;
                font-weight: 700;
            }
            #PanelHeaderButton {
                text-align: left;
                padding: 16px 18px 14px 18px;
                border: 0;
                border-top-left-radius: 18px;
                border-top-right-radius: 18px;
                background: transparent;
                color: #f4f4f5;
                font-size: 18px;
                font-weight: 700;
            }
            #PanelHeaderButton:hover {
                background: rgba(255, 255, 255, 0.03);
            }
            #PanelBody {
                background: transparent;
            }
            #PathBanner {
                background: rgba(24, 24, 29, 0.9);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
                padding: 12px 14px;
                color: #d4d4d8;
            }
            #SectionIntro {
                color: #f5f5f5;
                font-size: 15px;
                font-weight: 700;
            }
            #InlineBadge {
                background: rgba(72, 24, 27, 0.8);
                border: 1px solid rgba(239, 68, 68, 0.18);
                border-radius: 999px;
                padding: 6px 10px;
                color: #ffe4e6;
                font-size: 12px;
                font-weight: 600;
            }
            #MutedText, #DialogNote, #FooterNote, #FooterVersion, #FooterStatusChip {
                color: #a1a1aa;
                font-size: 13px;
                line-height: 1.4em;
            }
            #DialogIntro {
                color: #b9c7da;
                font-size: 13px;
            }
            #InspectorTitle {
                color: #90a4c2;
                font-size: 12px;
                font-weight: 600;
                text-transform: uppercase;
            }
            #InspectorValue {
                color: #fafafa;
                font-size: 13px;
                font-weight: 700;
                background: rgba(18, 18, 23, 0.9);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
                padding: 10px 12px;
            }
            #InspectorParagraph {
                color: #e4e4e7;
                background: rgba(18, 18, 23, 0.9);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
                padding: 12px;
            }
            #MetricTile {
                background: rgba(11, 18, 31, 0.84);
                border: 1px solid rgba(148, 163, 184, 0.12);
                border-radius: 14px;
                padding: 12px;
            }
            #MetricLabel {
                color: #90a4c2;
                font-size: 12px;
                font-weight: 600;
            }
            #MetricValue {
                color: #f8fbff;
                font-size: 18px;
                font-weight: 800;
            }
            #EmptyStateIcon {
                color: #fb7185;
                font-size: 34px;
                font-weight: 700;
            }
            #EmptyStateTitle {
                color: #f4f8ff;
                font-size: 18px;
                font-weight: 700;
            }
            QLabel, QCheckBox {
                background: transparent;
            }
            QLineEdit,
            QTextEdit,
            QPlainTextEdit,
            QSpinBox,
            QDoubleSpinBox,
            QComboBox,
            QTreeWidget,
            QTableWidget,
            QListWidget {
                background: rgba(12, 12, 16, 0.96);
                color: #f4f4f5;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 14px;
                padding: 8px 10px;
                selection-background-color: rgba(239, 68, 68, 0.22);
                selection-color: #ffffff;
            }
            QTextEdit, QPlainTextEdit {
                padding-top: 10px;
            }
            QLineEdit:hover,
            QTextEdit:hover,
            QPlainTextEdit:hover,
            QSpinBox:hover,
            QDoubleSpinBox:hover,
            QComboBox:hover,
            QTreeWidget:hover,
            QTableWidget:hover,
            QListWidget:hover {
                border-color: rgba(239, 68, 68, 0.34);
            }
            QLineEdit:focus,
            QTextEdit:focus,
            QPlainTextEdit:focus,
            QSpinBox:focus,
            QDoubleSpinBox:focus,
            QComboBox:focus,
            QTreeWidget:focus,
            QTableWidget:focus,
            QListWidget:focus {
                border: 1px solid rgba(248, 113, 113, 0.6);
            }
            QLineEdit,
            QSpinBox,
            QDoubleSpinBox,
            QComboBox {
                min-height: 38px;
            }
            QSpinBox, QDoubleSpinBox {
                padding-right: 34px;
            }
            QSpinBox::up-button, QDoubleSpinBox::up-button {
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 18px;
                height: 16px;
                border-left: 1px solid rgba(255, 255, 255, 0.08);
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
                border-top-right-radius: 14px;
                background: rgba(26, 26, 32, 0.98);
            }
            QSpinBox::down-button, QDoubleSpinBox::down-button {
                subcontrol-origin: border;
                subcontrol-position: bottom right;
                width: 18px;
                height: 16px;
                border-left: 1px solid rgba(255, 255, 255, 0.08);
                border-top: 1px solid rgba(255, 255, 255, 0.08);
                border-bottom-right-radius: 14px;
                background: rgba(26, 26, 32, 0.98);
            }
            QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
            QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
                background: rgba(37, 52, 74, 0.98);
            }
            QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
                image: url("%s");
                width: 10px;
                height: 6px;
            }
            QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
                image: url("%s");
                width: 10px;
                height: 6px;
            }
            QComboBox::drop-down {
                border: 0;
                width: 28px;
            }
            QComboBox::down-arrow {
                width: 10px;
                height: 10px;
            }
            QHeaderView::section {
                background: rgba(30, 18, 22, 0.98);
                color: #e4e4e7;
                border: 0;
                border-bottom: 1px solid rgba(239, 68, 68, 0.14);
                padding: 12px 10px;
                font-size: 12px;
                font-weight: 700;
            }
            QTableWidget::item, QTreeWidget::item, QListWidget::item {
                padding: 10px 8px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.05);
            }
            QTableWidget::item:hover, QTreeWidget::item:hover, QListWidget::item:hover {
                background: rgba(127, 29, 29, 0.18);
            }
            QTableWidget {
                alternate-background-color: rgba(18, 18, 24, 0.96);
            }
            QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected {
                background: rgba(127, 29, 29, 0.28);
            }
            QCheckBox {
                spacing: 10px;
                color: #e6eefb;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 6px;
                border: 1px solid rgba(255, 255, 255, 0.12);
                background: rgba(12, 12, 16, 0.96);
            }
            QCheckBox::indicator:checked {
                background: rgba(239, 68, 68, 0.82);
                border-color: rgba(248, 113, 113, 0.92);
            }
            QStatusBar {
                background: rgba(10, 10, 12, 0.98);
                color: #d4d4d8;
                border-top: 1px solid rgba(255, 255, 255, 0.08);
            }
            QToolTip {
                background: #1d1113;
                color: #fafafa;
                border: 1px solid rgba(248, 113, 113, 0.24);
                padding: 8px 10px;
            }
            """
            % (up_arrow_url, down_arrow_url)
        )
        if self.localized_edition:
            QApplication.instance().setStyleSheet(
                QApplication.instance().styleSheet()
                + """
                QMainWindow, QWidget { background: #101820; color: #e8f0f3; }
                #Canvas { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0d151c, stop:0.5 #142633, stop:1 #163238); }
                #LandingWidget, #HeroCard, #CollapsiblePanel { background: rgba(21, 34, 44, 0.97); border: 1px solid rgba(99, 215, 199, 0.18); }
                #LandingWidget { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(18, 35, 45, 0.98), stop:1 rgba(20, 45, 49, 0.98)); border-color: rgba(102, 203, 192, 0.26); }
                #Subtitle, #MutedText, #DialogNote, #FooterNote, #FooterVersion, #FooterStatusChip, #StatusHint { color: #9eb5bf; }
                #DialogIntro { color: #b6cad1; } #StatusCluster { background: rgba(18, 42, 49, 0.98); border-color: rgba(104, 207, 194, 0.26); }
                #StatusChip, #RuntimeHero, QLabel[statusKind="idle"] { background: rgba(27, 63, 70, 0.84); border-color: rgba(99, 215, 199, 0.34); color: #dcfffa; }
                QLabel[statusKind="recording"] { background: rgba(115, 42, 51, 0.62); border-color: rgba(242, 106, 116, 0.66); color: #ffe7e9; }
                QLabel[statusKind="paused"] { background: rgba(82, 67, 31, 0.60); border-color: rgba(233, 189, 102, 0.58); color: #fff1c9; }
                QLabel[statusKind="playing"] { background: rgba(25, 78, 73, 0.72); border-color: rgba(99, 215, 199, 0.62); color: #dcfffa; }
                #MetaChip, #PathBanner { background: rgba(22, 43, 54, 0.92); border-color: rgba(112, 174, 187, 0.18); }
                #MetaLabel, #InspectorTitle, #MetricLabel { color: #9abcc6; } #InlineBadge { background: rgba(28, 83, 80, 0.76); border-color: rgba(102, 211, 196, 0.26); color: #d4fff8; }
                #InspectorValue, #InspectorParagraph, #MetricTile { background: rgba(14, 28, 37, 0.92); border-color: rgba(108, 161, 175, 0.16); } #EmptyStateIcon { color: #70d4c7; }
                QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTreeWidget, QTableWidget, QListWidget { background: rgba(11, 25, 33, 0.96); border-color: rgba(112, 173, 187, 0.20); selection-background-color: rgba(76, 172, 160, 0.34); }
                QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover, QTreeWidget:hover, QTableWidget:hover, QListWidget:hover { border-color: rgba(102, 211, 196, 0.58); }
                QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTreeWidget:focus, QTableWidget:focus, QListWidget:focus { border-color: rgba(112, 223, 208, 0.88); }
                QHeaderView::section { background: rgba(25, 59, 68, 0.98); border-bottom-color: rgba(102, 211, 196, 0.22); }
                QTableWidget::item:hover, QTreeWidget::item:hover, QListWidget::item:hover, QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected { background: rgba(49, 130, 124, 0.35); }
                QCheckBox::indicator:checked { background: rgba(75, 189, 175, 0.94); border-color: rgba(145, 239, 226, 0.94); }
                QStatusBar { background: rgba(12, 25, 32, 0.98); border-top-color: rgba(112, 173, 187, 0.18); } QToolTip { background: #10212a; border-color: rgba(112, 223, 208, 0.60); }
                QMenu { background: #152833; color: #edf7f7; border: 1px solid rgba(108, 188, 191, 0.34); padding: 6px; } QMenu::item { padding: 8px 26px 8px 12px; border-radius: 5px; } QMenu::item:selected { background: rgba(61, 157, 148, 0.52); }
                """
            )

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(app_icon())
        self.tray.setToolTip(self.product_name)
        menu = QMenu(self)
        action_show = QAction(f"Show {self.product_name}", self)
        action_show.triggered.connect(self.showNormal)
        action_play = QAction("Play Current Script", self)
        action_play.triggered.connect(self.on_play)
        action_stop = QAction("Emergency Stop", self)
        action_stop.triggered.connect(self.on_stop)
        action_exit = QAction("Exit", self)
        action_exit.triggered.connect(QApplication.instance().quit)
        menu.addAction(action_show)
        menu.addAction(action_play)
        menu.addAction(action_stop)
        menu.addSeparator()
        menu.addAction(action_exit)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _setup_timer(self) -> None:
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._process_ui_queue)
        self.timer.start()

    def _load_last_script_if_available(self) -> None:
        path = self.settings.last_script_path
        if path and Path(path).exists():
            try:
                self.current_script = load_script(path)
                self.current_path = path
                self.current_block_id = self.current_script.blocks[0].id if self.current_script.blocks else None
            except Exception:
                self.current_script = create_default_script()
                self.current_path = ""
                self.current_block_id = self.current_script.blocks[0].id if self.current_script.blocks else None

    def _selected_block(self) -> EventBlock | None:
        for block in self.current_script.blocks:
            if block.id == self.current_block_id:
                return block
        return None

    def _ordered_events(self, block: EventBlock | None = None) -> list[SmartEvent]:
        target = block or self._selected_block()
        if target is None:
            return []
        return sorted(target.events, key=lambda item: item.time_offset)

    def _selected_event_row(self) -> int:
        rows = self.events_table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def _selected_visible_event(self, block: EventBlock | None = None) -> SmartEvent | None:
        row = self._selected_event_row()
        if row < 0:
            return None

        item = self.events_table.item(row, 0)
        event_id = item.data(Qt.UserRole) if item else None
        if event_id:
            for event in self._ordered_events(block):
                if event.id == event_id:
                    return event

        visible_events = self._filtered_events(block)
        if row < len(visible_events):
            return visible_events[row]
        return None

    def _selected_event(self) -> SmartEvent | None:
        visible_event = self._selected_visible_event()
        if visible_event is not None:
            return visible_event

        events = self._ordered_events()
        if self.selected_event_id:
            for event in events:
                if event.id == self.selected_event_id:
                    return event
        return None

    def _filtered_events(self, block: EventBlock | None = None) -> list[SmartEvent]:
        ordered = self._ordered_events(block)
        search = self.event_search_edit.text().strip().lower() if hasattr(self, "event_search_edit") else ""
        if not search:
            return ordered

        filtered: list[SmartEvent] = []
        for event in ordered:
            haystack = " | ".join(
                [
                    self._event_type_label(event),
                    self._describe_event(event),
                    self._describe_position(event),
                    event.key or "",
                    str(event.delay_ms),
                ]
            ).lower()
            if search in haystack:
                filtered.append(event)
        return filtered

    def _sync_script_from_ui(self) -> None:
        repeat_editor = self.repeat_spin.lineEdit()
        raw_repeat_text = repeat_editor.text().strip() if repeat_editor else str(self.repeat_spin.value()).strip()
        self.repeat_spin.interpretText()
        self.speed_spin.interpretText()
        self.start_delay_spin.interpretText()
        self.loop_delay_spin.interpretText()
        self.fixed_delay_spin.interpretText()
        repeat_editor = self.repeat_spin.lineEdit()
        repeat_text = repeat_editor.text().strip() if repeat_editor else str(self.repeat_spin.value()).strip()

        self.current_script.name = self.name_edit.text().strip() or "Untitled SmartMouse Script"
        self.current_script.description = self.description_edit.toPlainText().strip()
        self.current_script.tags = [item.strip() for item in self.tags_edit.text().split(",") if item.strip()]
        if not raw_repeat_text:
            self.current_script.playback.repeat_count = 0
        elif repeat_text:
            self.current_script.playback.repeat_count = max(self.repeat_spin.value(), 0)
        else:
            self.current_script.playback.repeat_count = parse_repeat_count_input(
                repeat_text,
                self.current_script.playback.repeat_count,
            )
        self.current_script.playback.speed_multiplier = self.speed_spin.value()
        self.current_script.playback.start_delay_ms = self.start_delay_spin.value()
        self.current_script.playback.delay_between_loops_ms = self.loop_delay_spin.value()
        self.current_script.playback.use_fixed_delay = self.fixed_delay_check.isChecked()
        self.current_script.playback.fixed_delay_ms = self.fixed_delay_spin.value()
        self.repeat_spin.setValue(self.current_script.playback.repeat_count)

    def _push_script_to_ui(self) -> None:
        self.name_edit.setText(self.current_script.name)
        self.description_edit.setPlainText(self.current_script.description)
        self.tags_edit.setText(", ".join(self.current_script.tags))
        self.repeat_spin.setValue(self.current_script.playback.repeat_count)
        self.speed_spin.setValue(self.current_script.playback.speed_multiplier)
        self.start_delay_spin.setValue(self.current_script.playback.start_delay_ms)
        self.loop_delay_spin.setValue(self.current_script.playback.delay_between_loops_ms)
        self.fixed_delay_check.setChecked(self.current_script.playback.use_fixed_delay)
        self.fixed_delay_spin.setValue(self.current_script.playback.fixed_delay_ms)
        self._refresh_path_banner()

    def _refresh_blocks_tree(self) -> None:
        self.blocks_tree.blockSignals(True)
        self.blocks_tree.clear()
        for block in self.current_script.blocks:
            item = QTreeWidgetItem([block.name, self._describe_condition(block)])
            item.setData(0, Qt.UserRole, block.id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            item.setCheckState(0, Qt.Checked if block.enabled else Qt.Unchecked)
            self.blocks_tree.addTopLevelItem(item)
            if block.id == self.current_block_id:
                self.blocks_tree.setCurrentItem(item)
        self.blocks_tree.blockSignals(False)
        if self.blocks_tree.topLevelItemCount() and not self.blocks_tree.currentItem():
            self.blocks_tree.setCurrentItem(self.blocks_tree.topLevelItem(0))

    def _refresh_events_table(self) -> None:
        ordered = self._ordered_events()
        visible_events = self._filtered_events()
        selected_id = self.selected_event_id
        vertical_scroll = self.events_table.verticalScrollBar().value()
        horizontal_scroll = self.events_table.horizontalScrollBar().value()
        selection_model = self.events_table.selectionModel()

        self.events_table.blockSignals(True)
        if selection_model is not None:
            selection_model.blockSignals(True)
        try:
            self.events_table.setRowCount(0)
            for row, event in enumerate(visible_events):
                self.events_table.insertRow(row)
                number_item = QTableWidgetItem(str(row + 1))
                number_item.setTextAlignment(Qt.AlignCenter)
                number_item.setData(Qt.UserRole, event.id)
                self.events_table.setItem(row, 0, number_item)
                self.events_table.setItem(row, 1, QTableWidgetItem(f"{event.time_offset:.3f}s"))
                self.events_table.setItem(row, 2, QTableWidgetItem(f"{event.delay_ms} ms"))
                self.events_table.setItem(row, 3, QTableWidgetItem(self._event_type_label(event)))
                self.events_table.setItem(row, 4, QTableWidgetItem(self._describe_event(event)))
                self.events_table.setItem(row, 5, QTableWidgetItem(self._describe_position(event)))

            self.steps_stack.setCurrentIndex(1)

            restored = False
            if visible_events:
                for row, event in enumerate(visible_events):
                    if event.id == selected_id:
                        self.events_table.selectRow(row)
                        restored = True
                        break
                if not restored:
                    self.events_table.selectRow(0)
                    self.selected_event_id = visible_events[0].id
            elif not ordered:
                self.selected_event_id = None
        finally:
            if selection_model is not None:
                selection_model.blockSignals(False)
            self.events_table.blockSignals(False)

        self.events_table.verticalScrollBar().setValue(
            min(vertical_scroll, self.events_table.verticalScrollBar().maximum())
        )
        self.events_table.horizontalScrollBar().setValue(
            min(horizontal_scroll, self.events_table.horizontalScrollBar().maximum())
        )

    def _refresh_timeline(self) -> None:
        ordered = self._ordered_events()
        self.timeline_list.blockSignals(True)
        self.timeline_list.clear()
        if not ordered:
            placeholder = QListWidgetItem("Timeline will appear after you record or load steps.")
            placeholder.setFlags(Qt.NoItemFlags)
            self.timeline_list.addItem(placeholder)
        else:
            for event in ordered:
                item = QListWidgetItem(
                    f"{event.time_offset:>6.3f}s  {self._event_type_label(event)}  {self._describe_event(event)}"
                )
                item.setData(Qt.UserRole, event.id)
                self.timeline_list.addItem(item)
                if event.id == self.selected_event_id:
                    item.setSelected(True)
        self.timeline_list.blockSignals(False)

    def _refresh_all(self) -> None:
        self._push_script_to_ui()
        self._refresh_blocks_tree()
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_event_editor()
        self._refresh_live_inspector()
        self._refresh_stats()
        self._refresh_logs_panel()
        self._update_runtime_status()

    def _refresh_hotkey_bindings(self) -> None:
        script_hotkeys = self.current_script.hotkeys
        global_hotkeys = self.settings.global_hotkeys
        bindings = {
            global_hotkeys.start_recording: lambda: self.ui_queue.put(("action", "record_hotkey")),
            global_hotkeys.stop_action: lambda: self.ui_queue.put(("action", "stop_hotkey")),
            global_hotkeys.toggle_playback: lambda: self.ui_queue.put(("action", "play")),
            global_hotkeys.pause_playback: lambda: self.ui_queue.put(("action", "pause")),
            global_hotkeys.open_hotkeys: lambda: self.ui_queue.put(("action", "hotkeys")),
        }
        if script_hotkeys.quick_run:
            bindings[script_hotkeys.quick_run] = lambda: self.ui_queue.put(("action", "play"))
        self.hotkeys.update_bindings(bindings)

    def _update_runtime_status(self) -> None:
        if self.recorder.is_recording:
            status_kind = "recording"
            status_text = "Recording"
            status_hint = "Capturing new mouse and keyboard steps"
            if self.settings.hud_visible:
                self.runtime_indicator.display(
                    "recording",
                    "●  RECORDING",
                    f"Press {self.settings.global_hotkeys.stop_action.upper()} to stop",
                )
        elif self.player.is_paused:
            status_kind = "paused"
            status_text = "Paused"
            status_hint = "Playback is paused"
            total = "∞" if self.player.total_loops == 0 else str(self.player.total_loops)
            current = max(self.player.current_loop, 1)
            if self.settings.hud_visible:
                self.runtime_indicator.display("paused", "Ⅱ  PLAYBACK PAUSED", f"Loop {current} of {total}")
        elif self.player.is_playing:
            total = "inf" if self.player.total_loops == 0 else str(self.player.total_loops)
            status_kind = "playing"
            status_text = f"Playing {self.player.current_loop}/{total}"
            status_hint = "Script playback is running"
            display_total = "∞" if self.player.total_loops == 0 else str(self.player.total_loops)
            current = max(self.player.current_loop, 1)
            if self.settings.hud_visible:
                self.runtime_indicator.display("playing", "▶  PLAYING", f"Loop {current} of {display_total}")
        else:
            status_kind = "idle"
            status_text = "Idle"
            status_hint = "Ready to automate"
            self.runtime_indicator.hide_indicator()

        status_card_text = f"● {status_text}"
        self._set_status_kind(self.status_chip, status_kind, status_card_text)
        self._set_status_kind(self.runtime_status_label, status_kind, status_card_text)
        self.status_card_hint.setText(status_hint)
        self.statusbar_state_label.setText(status_card_text)

        total_steps = sum(len(block.events) for block in self.current_script.blocks)
        self.status_script_chip.findChild(QLabel, "MetaValue").setText(self.current_script.name)
        self.status_steps_chip.findChild(QLabel, "MetaValue").setText(str(total_steps))
        self.status_last_run_chip.findChild(QLabel, "MetaValue").setText(self._last_run_summary())

        self.status_script_value.setText(self.current_script.name)
        self.status_block_value.setText(self._selected_block().name if self._selected_block() else "No block selected")
        self.status_steps_value.setText(str(self.player.steps_executed))
        self.status_last_run_value.setText(self._last_run_summary())
        self.selected_block_badge.setText(self._selected_block().name if self._selected_block() else "No block")

        self.statusbar.showMessage(
            f"Status: {status_text} | Steps executed: {self.player.steps_executed} | Current script: {self.current_script.name}"
        )

        is_busy = self.recorder.is_recording or self.player.is_playing
        pause_available = self.player.is_playing or self.player.is_paused
        self.btn_stop.setEnabled(is_busy)
        self.btn_pause.setEnabled(pause_available)
        self.btn_record.setEnabled(not is_busy)
        self.btn_play.setEnabled(bool(self.current_script.blocks) and not self.recorder.is_recording and not self.player.is_playing)
        self.btn_save.setEnabled(not self.recorder.is_recording)
        self.btn_load.setEnabled(not self.recorder.is_recording)
        self.btn_pause.icon_name = "play" if self.player.is_paused else "pause"
        self.btn_pause.setText("Resume" if self.player.is_paused else "Pause")
        self.btn_pause.update()
        self.btn_landing_stop.setEnabled(is_busy)
        self.btn_landing_pause.setEnabled(pause_available)
        self.btn_landing_record.setEnabled(not is_busy)
        self.btn_landing_play.setEnabled(bool(self.current_script.blocks) and not self.recorder.is_recording and not self.player.is_playing)
        self.btn_landing_save.setEnabled(not self.recorder.is_recording)
        self.btn_landing_load.setEnabled(not self.recorder.is_recording)
        self.btn_landing_pause.icon_name = "play" if self.player.is_paused else "pause"
        self.btn_landing_pause.setText("Resume" if self.player.is_paused else "Pause")
        self.btn_landing_pause.update()

    def _on_player_status(self, status: str) -> None:
        self.ui_queue.put(("status", status))

    def _on_player_finished(self, result: str) -> None:
        self.ui_queue.put(("finished", result))

    def _process_ui_queue(self) -> None:
        refresh_logs = False
        while True:
            try:
                message_type, payload = self.ui_queue.get_nowait()
            except Empty:
                break

            if message_type == "action":
                if payload == "record":
                    self.on_record()
                elif payload == "record_hotkey":
                    self.on_record(from_hotkey=True)
                elif payload == "stop":
                    self.on_stop()
                elif payload == "stop_hotkey":
                    self.on_stop(from_hotkey=True)
                elif payload == "play":
                    self.on_play()
                elif payload == "pause":
                    self.on_pause()
                elif payload == "hotkeys":
                    self.on_hotkeys()
            elif message_type == "status":
                self.statusbar.showMessage(payload, 2500)
            elif message_type == "finished":
                self._last_run_cache = self._read_last_run_summary()
                refresh_logs = True
                self.statusbar.showMessage(f"Playback finished: {payload}", 8000)
            elif message_type == "telemetry":
                self.statusbar.showMessage(payload, 8000)

        self._update_runtime_status()
        self._refresh_stats()
        if refresh_logs:
            self._refresh_logs_panel()

    def _describe_condition(self, block: EventBlock) -> str:
        kind = block.condition.kind
        if kind == "none":
            return "Always"
        if kind in {"pixel_color", "wait_for_pixel"}:
            base = f"Pixel ({block.condition.pixel_x}, {block.condition.pixel_y}) = {block.condition.expected_color}"
        else:
            base = f"Window {block.condition.window_match} '{block.condition.window_title}'"
        if block.condition.invert:
            base = "NOT " + base
        if block.fallback_block_id:
            fallback = next((item.name for item in self.current_script.blocks if item.id == block.fallback_block_id), "Fallback")
            base += f" -> else {fallback}"
        return base

    @staticmethod
    def _describe_event(event: SmartEvent) -> str:
        if event.type == "mouse_move":
            return f"Move cursor to {SmartMouseWindow._describe_position(event)}"
        if event.type == "mouse_click":
            return f"{(event.button or 'left').title()} {'down' if event.pressed else 'up'}"
        if event.type == "mouse_scroll":
            return f"Scroll {event.dx or 0}, {event.dy or 0}"
        if event.type.startswith("key"):
            state = "press" if event.type == "key_press" else "release"
            return f"{state.title()} {event.key or 'key'}"
        if event.type == "delay":
            return f"Wait {event.delay_ms} ms"
        return event.type

    @staticmethod
    def _describe_position(event: SmartEvent) -> str:
        if event.x is None or event.y is None:
            return "-"
        return f"({event.x}, {event.y})"

    @staticmethod
    def _event_type_label(event: SmartEvent) -> str:
        labels = {
            "mouse_move": "Mouse Move",
            "mouse_click": "Mouse Click",
            "mouse_scroll": "Mouse Scroll",
            "key_press": "Key Press",
            "key_release": "Key Release",
            "delay": "Delay",
        }
        return labels.get(event.type, event.type)

    def _refresh_event_editor(self) -> None:
        event = self._selected_event()
        if event is None:
            self.event_editor_title.setText("Select a step to inspect or edit it.")
            self.event_type_value.setText("Waiting for selection")
            self.event_timing_value.setText("-")
            self.event_position_value.setText("-")
            self.event_input_value.setText("-")
            self.event_description_value.setText("No event is selected yet.")
            self.btn_edit_selected.setEnabled(False)
            self.btn_duplicate_selected.setEnabled(False)
            self.btn_delete_selected.setEnabled(False)
            return

        self.event_editor_title.setText(f"Editing step {self._selected_event_row() + 1}")
        self.event_type_value.setText(self._event_type_label(event))
        self.event_timing_value.setText(f"{event.time_offset:.3f}s | delay {event.delay_ms} ms")
        self.event_position_value.setText(self._describe_position(event))
        self.event_input_value.setText(event.key or (event.button or "-"))
        self.event_description_value.setText(self._describe_event(event))
        self.btn_edit_selected.setEnabled(True)
        self.btn_duplicate_selected.setEnabled(True)
        self.btn_delete_selected.setEnabled(True)

    def _refresh_live_inspector(self) -> None:
        block = self._selected_block()
        if block is None:
            self.live_block_name.setText("No block selected")
            self.live_condition.setText("-")
            self.live_notes.setText("Select a block to inspect it.")
            self.live_script_tags.setText("No tags")
            return

        self.live_block_name.setText(block.name)
        self.live_condition.setText(self._describe_condition(block))
        self.live_notes.setText(block.notes or "No notes for this block yet.")
        self.live_script_tags.setText(", ".join(self.current_script.tags) if self.current_script.tags else "No tags")

    def _refresh_stats(self) -> None:
        block = self._selected_block()
        block_steps = len(block.events) if block else 0
        total_steps = sum(len(item.events) for item in self.current_script.blocks)
        active_blocks = sum(1 for item in self.current_script.blocks if item.enabled)
        loop_mode = "∞ Forever" if self.current_script.playback.repeat_count == 0 else str(self.current_script.playback.repeat_count)
        quick_run = self.current_script.hotkeys.quick_run or "Not set"

        self.metric_active_blocks[1].setText(str(active_blocks))
        self.metric_block_steps[1].setText(str(block_steps))
        self.metric_total_steps[1].setText(str(total_steps))
        self.metric_loop_mode[1].setText(loop_mode)
        self.metric_speed[1].setText(f"{self.current_script.playback.speed_multiplier:.1f}x")
        self.metric_hotkey[1].setText(quick_run)

    def _refresh_path_banner(self) -> None:
        if self.current_path:
            self.path_banner.setText(f"Loaded from: {self.current_path}")
        else:
            self.path_banner.setText("Draft script. Save as a new .smscript file to keep your automation organized.")

    def _last_run_summary(self) -> str:
        return self._last_run_cache

    def _read_last_run_summary(self) -> str:
        entries = self.run_logger.read_recent_entries(limit=50)
        for entry in entries:
            if entry.get("category") == "run_finished":
                return self._format_relative_time(entry.get("timestamp", ""))
        return "Never"

    def _refresh_logs_panel(self) -> None:
        if not hasattr(self, "logs_list"):
            return

        entries = list(reversed(self.run_logger.read_recent_entries(limit=12)))
        self.logs_list.clear()
        if not entries:
            self.logs_list.addItem("No logs yet. Record or play a script to generate activity.")
            return

        for entry in entries:
            timestamp = entry.get("timestamp", "")
            stamp = timestamp[11:19] if "T" in timestamp else timestamp
            category = entry.get("category", "").upper()
            message = (
                entry.get("result")
                or entry.get("event_type")
                or entry.get("block")
                or entry.get("script")
                or "-"
            )
            self.logs_list.addItem(f"{stamp}    {category:<12} {message}")

    @staticmethod
    def _format_relative_time(timestamp: str) -> str:
        if not timestamp:
            return "Never"
        try:
            then = datetime.fromisoformat(timestamp)
        except ValueError:
            return timestamp
        now = datetime.now(timezone.utc)
        if then.tzinfo is None:
            then = then.replace(tzinfo=timezone.utc)
        delta = max(int((now - then).total_seconds()), 0)
        if delta < 60:
            return "Just now"
        if delta < 3600:
            return f"{delta // 60}m ago"
        if delta < 86400:
            return f"{delta // 3600}h ago"
        return f"{delta // 86400}d ago"

    def on_record(self, from_hotkey: bool = False) -> None:
        block = self._selected_block()
        if block is None:
            QMessageBox.warning(self, "No Block", "Create or select a block before recording.")
            return
        if self.player.is_playing:
            return
        self._recording_block_id = block.id
        display = self._current_display_snapshot()
        self.current_script.recorded_display_width = display.width
        self.current_script.recorded_display_height = display.height
        self.current_script.recorded_screen_count = display.screen_count
        mode = self.recording_mode_combo.currentData() or "both"
        self._active_recording_mode = mode
        self.settings.recording_mode = mode
        self.recorder.start(
            mode=mode,
            excluded_start_hotkey=self.settings.global_hotkeys.start_recording if from_hotkey else "",
        )
        mode_label = self._recording_mode_label(mode)
        self.statusbar.showMessage(
            f"Recording {mode_label.lower()} into block '{block.name}'. Click Stop to finish."
        )
        if hasattr(self, "tray"):
            self.tray.showMessage(
                "SmartMouse is recording",
                f"Recording into '{block.name}'. Press {self.settings.global_hotkeys.stop_action.upper()} to stop.",
                QSystemTrayIcon.Information,
                4000,
            )
        self._update_runtime_status()

    def on_stop(self, from_hotkey: bool = False) -> None:
        if self.recorder.is_recording:
            block = next(
                (item for item in self.current_script.blocks if item.id == self._recording_block_id),
                self._selected_block(),
            )
            if block is None:
                self.recorder.stop(
                    excluded_hotkey=self.settings.global_hotkeys.stop_action if from_hotkey else ""
                )
                self._recording_block_id = None
                return
            events = self.recorder.stop(
                excluded_hotkey=self.settings.global_hotkeys.stop_action if from_hotkey else ""
            )
            if self.recorder.recording_target_window:
                self.current_script.recorded_target_window = self.recorder.recording_target_window
            self._recording_block_id = None
            block.events.extend(events)
            self.selected_event_id = events[-1].id if events else self.selected_event_id
            if events:
                self.statusbar.showMessage(f"Captured {len(events)} steps into '{block.name}'.", 6000)
            else:
                self._handle_empty_recording(block.name)
            self._refresh_events_table()
            self._refresh_timeline()
            self._refresh_event_editor()
            self._refresh_stats()
        if self.player.is_playing:
            self.player.stop()
            self.statusbar.showMessage("Emergency stop requested.", 6000)
        self._update_runtime_status()

    @staticmethod
    def _recording_mode_label(mode: str) -> str:
        return {
            "mouse": "Mouse only",
            "keyboard": "Keyboard only",
            "both": "Mouse + Keyboard",
        }.get(mode, "Mouse + Keyboard")

    def _handle_empty_recording(self, block_name: str) -> None:
        mode = self._active_recording_mode
        mode_label = self._recording_mode_label(mode)
        if mode != "both":
            both_index = self.recording_mode_combo.findData("both")
            if both_index >= 0:
                self.recording_mode_combo.setCurrentIndex(both_index)
            self.settings.recording_mode = "both"
            message = (
                f"No steps matched the selected recording mode ({mode_label}).\n\n"
                "Recording Mode has been reset to Mouse + Keyboard. Start recording again, "
                "perform the actions, and then press Stop."
            )
        else:
            message = (
                "No mouse or keyboard steps were received. Start recording, perform at least one "
                "action outside SmartMouse, and then press Stop. If this continues on macOS, verify "
                "Accessibility and Input Monitoring permissions and restart the application."
            )
        self.statusbar.showMessage(f"No steps captured into '{block_name}'.", 8000)
        QMessageBox.warning(self, "No Steps Captured", message)

    def on_play(self) -> None:
        self._sync_script_from_ui()
        if self.recorder.is_recording:
            return
        if not any(block.events for block in self.current_script.blocks):
            QMessageBox.warning(self, "Nothing To Play", "Record or load a script before starting playback.")
            return
        if not self.player.is_playing:
            if self.settings.confirm_before_playback and not self._confirm_preplay_validation():
                return
            self.player.play(self.current_script, self.current_script.playback)
            if hasattr(self, "tray"):
                total = "forever" if self.current_script.playback.repeat_count == 0 else str(self.current_script.playback.repeat_count)
                self.tray.showMessage(
                    "SmartMouse playback started",
                    f"Running '{self.current_script.name}' for {total} loop(s).",
                    QSystemTrayIcon.Information,
                    3000,
                )
        else:
            self.player.stop()
        self._update_runtime_status()

    def _current_display_snapshot(self) -> DisplaySnapshot:
        screens = QApplication.screens()
        if not screens:
            return DisplaySnapshot(0, 0, 0)
        geometries = [screen.geometry() for screen in screens]
        left = min(geometry.left() for geometry in geometries)
        top = min(geometry.top() for geometry in geometries)
        right = max(geometry.right() for geometry in geometries)
        bottom = max(geometry.bottom() for geometry in geometries)
        return DisplaySnapshot(right - left + 1, bottom - top + 1, len(screens))

    def _confirm_preplay_validation(self) -> bool:
        recorded_display = DisplaySnapshot(
            self.current_script.recorded_display_width,
            self.current_script.recorded_display_height,
            self.current_script.recorded_screen_count,
        )
        current_display = self._current_display_snapshot()
        current_window = get_platform_adapter().get_active_window_title()
        dialog = PrePlaybackValidationDialog(
            recorded_display=recorded_display,
            current_display=current_display,
            expected_window=self.current_script.recorded_target_window,
            current_window=current_window,
            loop_duration_seconds=estimate_loop_duration_seconds(self.current_script),
            total_duration_seconds=estimate_total_duration_seconds(self.current_script),
            repeat_count=self.current_script.playback.repeat_count,
            parent=self,
        )
        return bool(dialog.exec())

    def on_pause(self) -> None:
        if self.player.is_paused:
            self.player.resume()
        elif self.player.is_playing:
            self.player.pause()
        else:
            return
        self._update_runtime_status()

    def on_new_script(self) -> None:
        if self.recorder.is_recording or self.player.is_playing:
            QMessageBox.warning(self, "Busy", "Stop recording or playback before starting a new script.")
            return
        self.current_script = create_default_script()
        self.current_path = ""
        self.current_block_id = self.current_script.blocks[0].id
        self.selected_event_id = None
        self._refresh_all()
        self._refresh_hotkey_bindings()

    def on_save_script(self) -> None:
        self._sync_script_from_ui()
        start_dir = self.settings.script_directory
        initial = self.current_path or str(Path(start_dir) / f"{self.current_script.name}.smscript")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save SmartMouse Script",
            initial,
            "SmartMouse Script (*.smscript);;JSON Files (*.json)",
        )
        if not path:
            return
        save_script(self.current_script, path)
        self.current_path = path
        self.settings.last_script_path = path
        self.settings.script_directory = str(Path(path).parent)
        save_settings(self.settings)
        self._refresh_path_banner()
        self.statusbar.showMessage(f"Saved script to {path}", 7000)

    def on_load_script(self) -> None:
        start_dir = self.settings.script_directory
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Load SmartMouse Script",
            start_dir,
            "SmartMouse Script (*.smscript *.json);;All Files (*)",
        )
        if not path:
            return
        self.current_script = load_script(path)
        self.current_path = path
        self.current_block_id = self.current_script.blocks[0].id if self.current_script.blocks else None
        self.selected_event_id = None
        self.settings.last_script_path = path
        self.settings.script_directory = str(Path(path).parent)
        save_settings(self.settings)
        self._refresh_all()
        self._refresh_hotkey_bindings()
        self.statusbar.showMessage(f"Loaded script from {path}", 7000)

    def on_hotkeys(self) -> None:
        self.hotkeys.stop()
        dialog = HotkeySettingsDialog(self.settings.global_hotkeys, self.current_script.hotkeys, self)
        try:
            if dialog.exec():
                self.settings.global_hotkeys = dialog.global_hotkeys
                self.current_script.hotkeys = dialog.script_hotkeys
                save_settings(self.settings)
                self.statusbar.showMessage("Hotkeys updated.", 5000)
        finally:
            self.hotkeys.start()
            self._refresh_hotkey_bindings()
            self._refresh_stats()

    def on_settings(self) -> None:
        dialog = ApplicationSettingsDialog(
            self.settings.recording_mode,
            self.settings.hud_position,
            self.settings.hud_visible,
            self,
            confirm_before_playback=self.settings.confirm_before_playback,
        )
        dialog.hotkeys_button.clicked.connect(self.on_hotkeys)
        dialog.logs_button.clicked.connect(self.on_logs)
        dialog.export_button.clicked.connect(self._show_logs_menu)
        if not dialog.exec():
            return

        recording_mode, hud_position, hud_visible = dialog.preferences()
        self.settings.confirm_before_playback = dialog.confirm_playback_check.isChecked()
        self.settings.recording_mode = recording_mode
        self.settings.hud_position = hud_position
        self.settings.hud_visible = hud_visible
        self.recording_mode_combo.setCurrentIndex(max(self.recording_mode_combo.findData(recording_mode), 0))
        self.hud_position_combo.setCurrentIndex(max(self.hud_position_combo.findData(hud_position), 0))
        self.hud_visible_check.setChecked(hud_visible)
        self.runtime_indicator.set_position(hud_position)
        if not hud_visible:
            self.runtime_indicator.hide_indicator()
        else:
            self._update_runtime_status()
        save_settings(self.settings)
        self.statusbar.showMessage("Settings updated.", 4000)

    def on_logs(self) -> None:
        dialog = LogViewerDialog(self.run_logger.read_recent_entries(), self)
        dialog.exec()

    def _show_logs_menu(self) -> None:
        menu = QMenu(self)
        view_action = menu.addAction("View recent logs")
        view_action.triggered.connect(self.on_logs)
        export_menu = menu.addMenu("Export logs as")
        for label, format_name in (("Text (.txt)", "txt"), ("CSV (.csv)", "csv"), ("JSON (.json)", "json")):
            action = export_menu.addAction(label)
            action.triggered.connect(lambda _checked=False, value=format_name: self.on_export_logs(value))
        menu.addSeparator()
        clear_action = menu.addAction("Clear logs")
        clear_action.triggered.connect(self.on_clear_logs)
        source = self.sender()
        if isinstance(source, QPushButton):
            menu.exec(source.mapToGlobal(source.rect().bottomLeft()))
        else:
            menu.exec(self.mapToGlobal(self.rect().center()))

    def on_telemetry(self) -> None:
        return  # Legacy entry point; this distribution is local-only.

    def on_clear_logs(self) -> None:
        for path in self.run_logger.log_dir.glob("*.jsonl"):
            path.unlink(missing_ok=True)
        self._last_run_cache = "Never"
        self._refresh_logs_panel()
        self.statusbar.showMessage("Logs cleared.", 4000)

    def on_export_logs(self, format_name: str = "txt") -> None:
        filters = {
            "txt": "Text Files (*.txt);;All Files (*)",
            "csv": "CSV Files (*.csv);;All Files (*)",
            "json": "JSON Files (*.json);;All Files (*)",
        }
        extension = format_name if format_name in filters else "txt"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export SmartMouse Logs",
            str(Path(self.settings.script_directory) / f"smartmousev2-logs.{extension}"),
            filters[extension],
        )
        if not path:
            return

        entries = self.run_logger.read_recent_entries(limit=500)
        ordered_entries = list(reversed(entries))
        if extension == "json":
            Path(path).write_text(json.dumps(ordered_entries, indent=2), encoding="utf-8")
        elif extension == "csv":
            fieldnames = ["timestamp", "category", "script", "block", "result", "event_type", "run_id"]
            with Path(path).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(ordered_entries)
        else:
            lines = []
            for entry in ordered_entries:
                lines.append(
                    " | ".join(
                        [
                            entry.get("timestamp", ""),
                            entry.get("category", ""),
                            entry.get("script", ""),
                            entry.get("block", ""),
                            entry.get("result", entry.get("event_type", "")),
                        ]
                    )
                )
            Path(path).write_text("\n".join(lines), encoding="utf-8")
        self.statusbar.showMessage(f"Exported logs to {path}", 5000)

    def on_add_block(self) -> None:
        new_block = EventBlock(name=f"Block {len(self.current_script.blocks) + 1}")
        dialog = BlockEditorDialog(new_block, self.current_script.blocks, self)
        if dialog.exec():
            saved = dialog.block()
            self.current_script.blocks.append(saved)
            self.current_block_id = saved.id
            self._refresh_blocks_tree()
            self._refresh_events_table()
            self._refresh_timeline()
            self._refresh_live_inspector()
            self._refresh_stats()

    def on_edit_block(self) -> None:
        block = self._selected_block()
        if block is None:
            return
        choices = [item for item in self.current_script.blocks if item.id != block.id]
        dialog = BlockEditorDialog(block, choices, self)
        if dialog.exec():
            updated = dialog.block()
            index = self.current_script.blocks.index(block)
            self.current_script.blocks[index] = updated
            self.current_block_id = updated.id
            self._refresh_blocks_tree()
            self._refresh_events_table()
            self._refresh_timeline()
            self._refresh_live_inspector()
            self._refresh_stats()

    def on_delete_block(self) -> None:
        block = self._selected_block()
        if block is None:
            return
        if len(self.current_script.blocks) == 1:
            QMessageBox.warning(self, "Cannot Delete", "SmartMouse needs at least one block.")
            return
        self.current_script.blocks.remove(block)
        self.current_block_id = self.current_script.blocks[0].id
        self.selected_event_id = None
        self._refresh_blocks_tree()
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_live_inspector()
        self._refresh_stats()

    def on_duplicate_block(self) -> None:
        block = self._selected_block()
        if block is None:
            return
        duplicate = replace(block, id=new_id(), name=f"{block.name} Copy")
        duplicate.condition = replace(block.condition)
        duplicate.events = [replace(event, id=new_id()) for event in block.events]
        self.current_script.blocks.append(duplicate)
        self.current_block_id = duplicate.id
        self.selected_event_id = duplicate.events[0].id if duplicate.events else None
        self._refresh_blocks_tree()
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_live_inspector()
        self._refresh_stats()

    def on_block_selection_changed(self) -> None:
        item = self.blocks_tree.currentItem()
        if not item:
            return
        self.current_block_id = item.data(0, Qt.UserRole)
        self.selected_event_id = None
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_event_editor()
        self._refresh_live_inspector()
        self._refresh_stats()
        self._update_runtime_status()

    def on_block_item_changed(self, item: QTreeWidgetItem, _: int) -> None:
        block_id = item.data(0, Qt.UserRole)
        for block in self.current_script.blocks:
            if block.id == block_id:
                block.enabled = item.checkState(0) == Qt.Checked
                break
        self._refresh_stats()

    def on_add_delay(self) -> None:
        block = self._selected_block()
        if block is None:
            return
        selected_event = self._selected_visible_event(block)
        ordered = self._ordered_events(block)
        if selected_event is None:
            time_offset = self._next_event_time(block)
        else:
            selected_index = next((index for index, item in enumerate(ordered) if item.id == selected_event.id), -1)
            if selected_index < 0 or selected_index >= len(ordered) - 1:
                time_offset = selected_event.time_offset + 0.1
            else:
                next_event = ordered[selected_index + 1]
                gap = max(next_event.time_offset - selected_event.time_offset, 0.002)
                time_offset = selected_event.time_offset + (gap / 2.0)

        delay_event = SmartEvent(type="delay", delay_ms=500, time_offset=time_offset)
        dialog = EventEditorDialog(delay_event, self)
        if dialog.exec():
            saved = dialog.event()
            block.events.append(saved)
            self.selected_event_id = saved.id
            self._refresh_events_table()
            self._refresh_timeline()
            self._refresh_event_editor()
            self._refresh_stats()

    def on_duplicate_event(self) -> None:
        block = self._selected_block()
        event = self._selected_visible_event(block)
        if block is None or event is None:
            return
        duplicate = replace(event, id=new_id(), time_offset=event.time_offset + 0.05)
        block.events.append(duplicate)
        self.selected_event_id = duplicate.id
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_event_editor()
        self._refresh_stats()

    def on_delete_event(self) -> None:
        block = self._selected_block()
        row = self._selected_event_row()
        visible_events = self._filtered_events(block)
        event = self._selected_visible_event(block)
        if block is None or event is None or row < 0:
            return

        remaining_visible_events = [item for item in visible_events if item.id != event.id]
        block.events = [item for item in block.events if item.id != event.id]
        if remaining_visible_events:
            next_row = min(row, len(remaining_visible_events) - 1)
            self.selected_event_id = remaining_visible_events[next_row].id
        else:
            self.selected_event_id = None
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_event_editor()
        self._refresh_stats()

    def on_move_to_block(self) -> None:
        if self.recorder.is_recording or self.player.is_playing:
            QMessageBox.information(self, "Busy", "Stop recording or playback before moving steps.")
            return
        source = self._selected_block()
        selected_ids = {
            self.events_table.item(index.row(), 0).data(Qt.UserRole)
            for index in self.events_table.selectionModel().selectedRows()
        }
        if source is None or not selected_ids:
            QMessageBox.information(self, "Select Steps", "Select the steps you want to move first.")
            return
        destinations = [block for block in self.current_script.blocks if block.id != source.id]
        if not destinations:
            QMessageBox.information(self, "Add a Block", "Create a destination block with Add Block first.")
            return
        dialog = MoveStepsDialog(len(selected_ids), destinations, self)
        if not dialog.exec():
            return
        # Hotkeys continue to be serviced while a modal dialog is open.
        if self.recorder.is_recording or self.player.is_playing:
            QMessageBox.information(self, "Busy", "Stop recording or playback before moving steps.")
            return
        destination = next((block for block in self.current_script.blocks
                            if block.id == dialog.destination_combo.currentData()), None)
        if destination is None:
            return
        try:
            count = move_steps(source, destination, selected_ids)
        except ValueError as error:
            QMessageBox.warning(self, "Unable to Move Steps", str(error))
            return
        self.selected_event_id = None
        self._refresh_blocks_tree()
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_event_editor()
        self._refresh_stats()
        self.statusbar.showMessage(f"Moved {count} steps to '{destination.name}'. Save the script to keep your changes.", 8000)

    def on_move_event(self, direction: int) -> None:
        block = self._selected_block()
        row = self._selected_event_row()
        if block is None or row < 0:
            return
        ordered = self._ordered_events(block)
        visible_events = self._filtered_events(block)
        if row >= len(visible_events):
            return
        current_event = visible_events[row]
        current_index = next((index for index, item in enumerate(ordered) if item.id == current_event.id), -1)
        swap_index = current_index + direction
        if current_index < 0 or swap_index < 0 or swap_index >= len(ordered):
            return

        ordered[current_index], ordered[swap_index] = ordered[swap_index], ordered[current_index]
        ordered[current_index].time_offset, ordered[swap_index].time_offset = (
            ordered[swap_index].time_offset,
            ordered[current_index].time_offset,
        )
        id_to_event = {event.id: event for event in ordered}
        block.events = [id_to_event.get(event.id, event) for event in block.events if event.id in id_to_event]
        self.selected_event_id = ordered[swap_index].id
        self._refresh_events_table()
        self._refresh_timeline()
        self._refresh_event_editor()
        self._refresh_stats()

    def on_edit_event(self, row: int, _column: int) -> None:
        block = self._selected_block()
        visible_events = self._filtered_events(block)
        if block is None or row < 0 or row >= len(visible_events):
            return
        event = visible_events[row]
        dialog = EventEditorDialog(event, self)
        if dialog.exec():
            updated = dialog.event()
            index = next(index for index, item in enumerate(block.events) if item.id == event.id)
            block.events[index] = updated
            self.selected_event_id = updated.id
            self._refresh_events_table()
            self._refresh_timeline()
            self._refresh_event_editor()
            self._refresh_stats()

    def on_edit_selected_event(self) -> None:
        row = self._selected_event_row()
        if row >= 0:
            self.on_edit_event(row, 0)

    def on_event_selection_changed(self) -> None:
        if self._synchronizing_selection:
            return
        event = self._selected_event()
        self.selected_event_id = event.id if event else None
        self._synchronizing_selection = True
        try:
            self._sync_timeline_selection()
        finally:
            self._synchronizing_selection = False
        self._refresh_event_editor()
        self._refresh_stats()

    def on_timeline_selection_changed(self) -> None:
        if self._synchronizing_selection:
            return
        items = self.timeline_list.selectedItems()
        if not items:
            return
        event_id = items[0].data(Qt.UserRole)
        if not event_id:
            return
        self.selected_event_id = event_id
        self._synchronizing_selection = True
        try:
            self._sync_table_selection()
        finally:
            self._synchronizing_selection = False
        self._refresh_event_editor()
        self._refresh_stats()

    def _sync_timeline_selection(self) -> None:
        for index in range(self.timeline_list.count()):
            item = self.timeline_list.item(index)
            item.setSelected(item.data(Qt.UserRole) == self.selected_event_id)

    def _sync_table_selection(self) -> None:
        for row, event in enumerate(self._filtered_events()):
            if event.id == self.selected_event_id:
                self.events_table.selectRow(row)
                break

    def closeEvent(self, event) -> None:
        self._sync_script_from_ui()
        self.settings.last_window_size = [self.width(), self.height()]
        if self.current_path:
            self.settings.last_script_path = self.current_path
        save_settings(self.settings)
        self.hotkeys.stop()
        if self.recorder.is_recording:
            self.recorder.stop()
        self.player.stop()
        if self.telemetry is not None:
            self.telemetry.stop()
        self.runtime_indicator.close()
        event.accept()

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.WindowStateChange:
            expanded = self.isMaximized() or self.isFullScreen()
            self._apply_workspace_mode(expanded=expanded, animate=True)
        super().changeEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._workspace_expanded:
            self._update_expanded_fit()

    @staticmethod
    def _next_event_time(block: EventBlock) -> float:
        if not block.events:
            return 0.0
        return max(item.time_offset for item in block.events) + 0.1

    def _toolbar_button(self, text: str, role: str, tooltip: str, icon_name: str) -> CommandButton:
        button = CommandButton(text, role=role, tile=True, icon_name=icon_name)
        button.setToolTip(tooltip)
        return button

    def _toolbar_divider(self) -> QWidget:
        divider = QWidget()
        divider.setObjectName("ToolbarDivider")
        divider.setFixedSize(1, 72)
        return divider

    def _landing_button(self, text: str, role: str, icon_name: str) -> CommandButton:
        return CommandButton(text, role=role, compact=True, launcher=True, icon_name=icon_name)

    def _apply_workspace_mode(self, expanded: bool, animate: bool) -> None:
        if self._workspace_expanded == expanded:
            return

        self._workspace_expanded = expanded
        self.landing_widget.setVisible(not expanded)
        self.full_main_widget.setVisible(expanded)
        self.workspace_widget.setVisible(expanded)
        self.logs_panel.setVisible(not (expanded and self.localized_edition))
        self.header_meta_widget.setVisible(False)

        if expanded:
            self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            self.root_layout.setContentsMargins(12, 12, 12, 12)
            self.content_root.setSpacing(SPACING_LG)
            self._update_expanded_fit()
        else:
            self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.root_layout.setContentsMargins(10, 10, 10, 6)
            self.content_root.setSpacing(10)
            self.canvas.setMinimumWidth(0)
            self.canvas.setMaximumWidth(16777215)
            if not self.isMinimized():
                self.resize(STARTUP_WIDTH, STARTUP_HEIGHT)

        for panel in self.workspace_panels:
            panel.set_collapsed(not expanded, animate=animate and expanded)

    def _update_expanded_fit(self) -> None:
        viewport_width = max(self.scroll_area.viewport().width(), 1)
        root_left, _, root_right, _ = self.root_layout.getContentsMargins()
        available_width = max(viewport_width - root_left - root_right, 640)
        target_width = min(EXPANDED_MAX_WIDTH, available_width)

        self.canvas.setMinimumWidth(viewport_width)
        self.canvas.setMaximumWidth(viewport_width)
        self.content_frame.setMaximumWidth(target_width)
        self.content_frame.setMinimumWidth(0)

        left_width = max(360, min(500, int(target_width * 0.325)))
        self.left_column.setFixedWidth(left_width)

        status_width = max(120, min(190, int(target_width * 0.13)))
        self.status_cluster.setFixedWidth(status_width)

        hero_gap = 8
        hero_inner_width = max(target_width - 48, 400)
        reserved_for_title = max(220, min(420, int(target_width * 0.28)))
        reserved_for_status = status_width + 18
        available_for_buttons = max(420, hero_inner_width - reserved_for_title - reserved_for_status)
        divider_width = sum(divider.width() for divider in self.toolbar_dividers)
        total_gap_count = max(len(self.toolbar_buttons) + len(self.toolbar_dividers) - 1, 0)
        tile_width = max(
            48,
            min(
                78,
                int((available_for_buttons - divider_width - hero_gap * total_gap_count) / len(self.toolbar_buttons)),
            ),
        )

        for button in self.toolbar_buttons:
            button.setFixedWidth(tile_width)

    def _small_button(self, text: str, role: str) -> CommandButton:
        return CommandButton(text, role=role, compact=True)

    def _setting_field(self, title: str, control: QWidget, helper: str) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_XXS)
        label = QLabel(title)
        label.setObjectName("InspectorTitle")
        hint = QLabel(helper)
        hint.setObjectName("MutedText")
        layout.addWidget(label)
        layout.addWidget(control)
        layout.addWidget(hint)
        return wrapper

    def _create_meta_chip(self, label: str, value: str) -> QWidget:
        chip = QWidget()
        chip.setObjectName("MetaChip")
        layout = QVBoxLayout(chip)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)
        title = QLabel(label)
        title.setObjectName("MetaLabel")
        content = QLabel(value)
        content.setObjectName("MetaValue")
        layout.addWidget(title)
        layout.addWidget(content)
        return chip

    def _metric_tile(self, label: str) -> tuple[QWidget, QLabel]:
        tile = QWidget()
        tile.setObjectName("MetricTile")
        layout = QVBoxLayout(tile)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(4)
        title = QLabel(label)
        title.setObjectName("MetricLabel")
        value = QLabel("-")
        value.setObjectName("MetricValue")
        value.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(value)
        return tile, value

    def _inspector_value(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("InspectorValue")
        label.setWordWrap(True)
        return label

    def _inspector_pair(self, title: str, value_widget: QWidget) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_XXS)
        label = QLabel(title)
        label.setObjectName("InspectorTitle")
        layout.addWidget(label)
        layout.addWidget(value_widget)
        return wrapper

    @staticmethod
    def _set_status_kind(widget: QLabel, status_kind: str, text: str) -> None:
        widget.setProperty("statusKind", status_kind)
        widget.setText(text)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()
