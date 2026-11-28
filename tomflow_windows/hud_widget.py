from __future__ import annotations

import ctypes
import math
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


BAR_COUNT = 9

HUD_STYLES: dict[str, tuple[str, int, int]] = {
    "capsule_wave": ("Minimal Capsule Wave (9-Bar)", 116, 32),
    "orb_pulse": ("Compact Glowing Orb", 48, 48),
    "line_spectrum": ("Fluid Ribbon Waveform", 136, 30),
    "dual_mirror": ("Mirrored Center Equalizer", 124, 34),
    "dot_matrix": ("Micro LED Dot Matrix", 118, 34),
}


class FloatingWaveHUD(QWidget):
    """Ultra-compact, text-free voice-reactive floating HUD with 5 selectable visual styles."""

    def __init__(self) -> None:
        super().__init__()
        self._style_id = "capsule_wave"
        self._hud_w = 116
        self._hud_h = 32
        self.setFixedSize(self._hud_w, self._hud_h)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self._state = "idle"  # "idle" | "listening_dictate" | "listening_translate" | "processing" | "error"
        self._theme = "obsidian"
        self._position_mode = "bottom_center"
        self._target_level = 0.0
        self._smooth_level = 0.0
        self._bars = [0.18] * BAR_COUNT
        self._phase = 0.0
        self._preview_active = False

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)  # ~60 FPS
        self._anim_timer.timeout.connect(self._tick_animation)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._finish_hide)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_win32_noactivate()

    def _apply_win32_noactivate(self) -> None:
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOPMOST = 0x00000008
            WS_EX_TOOLWINDOW = 0x00000080
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW)
        except Exception:
            pass

    def configure_visuals(self, theme: str, position_mode: str, hud_style: str = "capsule_wave") -> None:
        self._theme = theme
        self._position_mode = position_mode
        style_id = hud_style if hud_style in HUD_STYLES else "capsule_wave"
        if style_id != self._style_id:
            self._style_id = style_id
            _, w, h = HUD_STYLES[style_id]
            self._hud_w, self._hud_h = w, h
            self.setFixedSize(w, h)
        if self.isVisible():
            self._reposition()
            self.update()

    def _reposition(self) -> None:
        cursor_pos = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor_pos) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        w, h = self._hud_w, self._hud_h

        if self._position_mode == "top_center":
            x = avail.center().x() - w // 2
            y = avail.top() + 20
        elif self._position_mode == "near_cursor":
            x = cursor_pos.x() - w // 2
            y = cursor_pos.y() + 24
            x = max(avail.left() + 12, min(x, avail.right() - w - 12))
            if y + h > avail.bottom() - 12:
                y = cursor_pos.y() - h - 18
            y = max(avail.top() + 12, min(y, avail.bottom() - h - 12))
        else:
            x = avail.center().x() - w // 2
            y = avail.bottom() - h - 18

        self.move(x, y)

    def start_listening(self, mode: str = "dictate") -> None:
        self._hide_timer.stop()
        self._preview_active = False
        self._state = "listening_translate" if mode == "translate_en" else "listening_dictate"
        self._target_level = 0.08
        self._smooth_level = 0.08
        self._reposition()
        self.show()
        self.raise_()
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def preview_style(self, theme: str, position_mode: str, hud_style: str) -> None:
        """Show a 2.2-second live animated preview of the chosen HUD style."""
        self.configure_visuals(theme, position_mode, hud_style)
        self._hide_timer.stop()
        self._preview_active = True
        self._state = "listening_dictate"
        self._target_level = 0.72
        self._smooth_level = 0.45
        self._reposition()
        self.show()
        self.raise_()
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self._hide_timer.start(2200)
        self.update()

    def set_audio_level(self, level: float) -> None:
        self._preview_active = False
        self._target_level = max(0.0, min(1.0, level))

    def show_processing(self) -> None:
        self._hide_timer.stop()
        self._preview_active = False
        self._state = "processing"
        if not self.isVisible():
            self._reposition()
            self.show()
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def show_error_pulse(self) -> None:
        self._preview_active = False
        self._state = "error"
        self._reposition()
        self.show()
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self._hide_timer.start(1300)
        self.update()

    def hide_hud(self) -> None:
        self._hide_timer.stop()
        self._finish_hide()

    def _finish_hide(self) -> None:
        self._preview_active = False
        self._anim_timer.stop()
        self._state = "idle"
        self.hide()

    def _tick_animation(self) -> None:
        self._phase += 0.19
        if self._preview_active:
            self._target_level = 0.48 + 0.42 * (0.5 + 0.5 * math.sin(self._phase * 0.9))
        self._smooth_level += (self._target_level - self._smooth_level) * 0.34

        for i in range(BAR_COUNT):
            dist_from_center = abs(i - (BAR_COUNT - 1) / 2.0) / ((BAR_COUNT - 1) / 2.0)
            center_weight = 1.0 - 0.55 * (dist_from_center ** 1.35)

            if self._state in ("listening_dictate", "listening_translate"):
                harmonic = 0.5 + 0.5 * math.sin(self._phase * 1.35 - i * 0.72)
                micro = 0.5 + 0.5 * math.cos(self._phase * 2.1 + i * 1.1)
                energy = max(0.08, self._smooth_level)
                target_h = 0.14 + energy * center_weight * (0.48 + 0.42 * harmonic + 0.15 * micro)
            elif self._state == "processing":
                ripple = 0.5 + 0.5 * math.sin(self._phase * 1.15 - i * 0.65)
                target_h = 0.20 + 0.42 * center_weight * ripple
            elif self._state == "error":
                pulse = 0.5 + 0.5 * math.sin(self._phase * 2.4)
                target_h = 0.18 + 0.25 * pulse * center_weight
            else:
                target_h = 0.14

            target_h = max(0.14, min(1.0, target_h))
            self._bars[i] += (target_h - self._bars[i]) * 0.36

        self.update()

    def _state_colors(self) -> tuple[QColor, QColor, QColor, QColor]:
        if self._theme == "light":
            bg_color = QColor("#FFFFFF")
            border_color = QColor("#CBD5E1")
            bar_color = QColor("#0F172A")
        else:
            bg_color = QColor("#14161B")
            border_color = QColor("#2A2E37")
            bar_color = QColor("#F4F4F6")

        if self._state == "listening_translate":
            accent = QColor("#3B82F6")
        elif self._state == "processing":
            accent = QColor("#30A46C")
        elif self._state == "error":
            accent = QColor("#DC2626")
            bar_color = QColor("#EF4444")
        else:
            accent = QColor("#E5484D")

        return bg_color, border_color, bar_color, accent

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg_color, border_color, bar_color, accent = self._state_colors()

        if self._style_id == "orb_pulse":
            self._paint_orb_pulse(painter, bg_color, border_color, accent)
            return

        rect = QRectF(self.rect().adjusted(1, 1, -1, -1))
        path = QPainterPath()
        radius = rect.height() / 2.0
        path.addRoundedRect(rect, radius, radius)
        painter.fillPath(path, bg_color)
        painter.setPen(QPen(border_color, 1.0))
        painter.drawPath(path)

        if self._style_id == "line_spectrum":
            self._paint_line_spectrum(painter, bar_color, accent)
        elif self._style_id == "dual_mirror":
            self._paint_dual_mirror(painter, bar_color, accent)
        elif self._style_id == "dot_matrix":
            self._paint_dot_matrix(painter, bar_color, border_color, accent)
        else:
            self._paint_capsule_wave(painter, bar_color, accent)

    def _paint_status_dot(self, painter: QPainter, accent: QColor, cx: float = 16.0) -> None:
        r = 3.5
        cy = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(QRectF(cx - r, cy - r, r * 2.0, r * 2.0))

    def _paint_capsule_wave(self, painter: QPainter, bar_color: QColor, accent: QColor) -> None:
        self._paint_status_dot(painter, accent, 16.0)
        start_x = 30.0
        bar_w = 2.6
        gap = 5.6
        max_bar_h = 16.0
        center_y = self.height() / 2.0

        painter.setBrush(bar_color)
        for i, norm_h in enumerate(self._bars):
            bh = max(3.0, norm_h * max_bar_h)
            bx = start_x + i * (bar_w + gap)
            by = center_y - bh / 2.0
            bar_path = QPainterPath()
            bar_path.addRoundedRect(bx, by, bar_w, bh, bar_w / 2.0, bar_w / 2.0)
            painter.drawPath(bar_path)

    def _paint_orb_pulse(
        self, painter: QPainter, bg_color: QColor, border_color: QColor, accent: QColor
    ) -> None:
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        energy = max(0.12, self._smooth_level)

        # Outer disc
        outer_r = 21.0
        painter.setPen(QPen(border_color, 1.2))
        painter.setBrush(bg_color)
        painter.drawEllipse(QRectF(cx - outer_r, cy - outer_r, outer_r * 2.0, outer_r * 2.0))

        # Soft halo ring driven by voice level
        halo_color = QColor(accent)
        halo_color.setAlpha(int(75 + 110 * energy))
        halo_r = 10.5 + 7.5 * energy + 1.5 * math.sin(self._phase * 1.4)
        painter.setPen(QPen(halo_color, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(cx - halo_r, cy - halo_r, halo_r * 2.0, halo_r * 2.0))

        # Rotating arc when processing
        if self._state == "processing":
            arc_r = 15.0
            start_deg = int((self._phase * 90) % 360)
            painter.setPen(QPen(accent, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(
                QRectF(cx - arc_r, cy - arc_r, arc_r * 2.0, arc_r * 2.0),
                start_deg * 16,
                115 * 16,
            )

        # Inner reactive voice core
        core_r = 5.5 + 3.8 * energy
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(QRectF(cx - core_r, cy - core_r, core_r * 2.0, core_r * 2.0))

    def _paint_line_spectrum(self, painter: QPainter, bar_color: QColor, accent: QColor) -> None:
        self._paint_status_dot(painter, accent, 15.0)
        start_x = 27.0
        end_x = self.width() - 12.0
        cy = self.height() / 2.0
        steps = 28
        energy = max(0.10, self._smooth_level)

        wave_path = QPainterPath()
        for s in range(steps + 1):
            t = s / steps
            x = start_x + t * (end_x - start_x)
            envelope = math.sin(t * math.pi)
            if self._state == "processing":
                y_off = envelope * 5.0 * math.sin(self._phase * 1.8 - t * 9.0)
            else:
                y_off = envelope * (2.0 + 8.5 * energy) * math.sin(self._phase * 2.1 - t * 11.5)
            pt = QPointF(x, cy + y_off)
            if s == 0:
                wave_path.moveTo(pt)
            else:
                wave_path.lineTo(pt)

        pen = QPen(bar_color, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(wave_path)

    def _paint_dual_mirror(self, painter: QPainter, bar_color: QColor, accent: QColor) -> None:
        self._paint_status_dot(painter, accent, 16.0)
        start_x = 30.0
        bar_w = 2.8
        gap = 6.2
        center_y = self.height() / 2.0

        # Subtle center horizon line
        horizon = QColor(bar_color)
        horizon.setAlpha(55)
        painter.setPen(QPen(horizon, 1.0))
        painter.drawLine(QPointF(start_x - 2, center_y), QPointF(self.width() - 12, center_y))

        painter.setPen(Qt.PenStyle.NoPen)
        for i, norm_h in enumerate(self._bars):
            half_h = max(2.2, norm_h * 9.5)
            bx = start_x + i * (bar_w + gap)
            color = accent if i == BAR_COUNT // 2 else bar_color
            painter.setBrush(color)
            p = QPainterPath()
            p.addRoundedRect(bx, center_y - half_h, bar_w, half_h * 2.0, bar_w / 2.0, bar_w / 2.0)
            painter.drawPath(p)

    def _paint_dot_matrix(
        self, painter: QPainter, bar_color: QColor, border_color: QColor, accent: QColor
    ) -> None:
        self._paint_status_dot(painter, accent, 16.0)
        start_x = 31.0
        cols = BAR_COUNT
        rows = 3
        dot_d = 3.4
        col_gap = 5.4
        row_gap = 3.2
        total_h = rows * dot_d + (rows - 1) * row_gap
        top_y = (self.height() - total_h) / 2.0

        dim_dot = QColor(border_color)
        dim_dot.setAlpha(170)

        painter.setPen(Qt.PenStyle.NoPen)
        for c in range(cols):
            level = self._bars[c]
            lit_rows = 1 if level < 0.36 else (2 if level < 0.68 else 3)
            bx = start_x + c * (dot_d + col_gap)
            for r in range(rows):
                # Fill bottom-up: row 2 is bottom, row 0 is top
                row_rank = rows - r
                is_lit = row_rank <= lit_rows
                by = top_y + r * (dot_d + row_gap)
                if is_lit:
                    painter.setBrush(accent if r == 0 else bar_color)
                else:
                    painter.setBrush(dim_dot)
                painter.drawEllipse(QRectF(bx, by, dot_d, dot_d))
