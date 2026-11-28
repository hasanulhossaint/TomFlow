from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def render_tomflow_pixmap(size: int = 256) -> QPixmap:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded dark obsidian tile with subtle gradient & border
    margin = size * 0.05
    tile_size = size - margin * 2
    radius = size * 0.24
    tile = QPainterPath()
    tile.addRoundedRect(margin, margin, tile_size, tile_size, radius, radius)

    bg_grad = QLinearGradient(margin, margin, size - margin, size - margin)
    bg_grad.setColorAt(0.0, QColor("#191D24"))
    bg_grad.setColorAt(1.0, QColor("#101217"))
    p.fillPath(tile, bg_grad)

    stroke_w = max(1.0, size * 0.03)
    p.setPen(QPen(QColor("#2E3442"), stroke_w))
    p.drawPath(tile)

    # Stylized TomFlow "T" + soundwave bars in Coral Gradient (#FF656A -> #E5484D)
    p.setPen(Qt.PenStyle.NoPen)
    coral_grad = QLinearGradient(size * 0.24, size * 0.25, size * 0.76, size * 0.76)
    coral_grad.setColorAt(0.0, QColor("#FF656A"))
    coral_grad.setColorAt(1.0, QColor("#E5484D"))
    p.setBrush(coral_grad)

    top_bar = QPainterPath()
    top_bar.addRoundedRect(size * 0.235, size * 0.25, size * 0.53, size * 0.125, size * 0.06, size * 0.06)
    p.drawPath(top_bar)

    stem = QPainterPath()
    stem.addRoundedRect(size * 0.4375, size * 0.33, size * 0.125, size * 0.42, size * 0.06, size * 0.06)
    p.drawPath(stem)

    # Symmetric side soundwave ticks in crisp white
    p.setBrush(QColor("#F4F4F6"))
    left_tick = QPainterPath()
    left_tick.addRoundedRect(size * 0.265, size * 0.455, size * 0.095, size * 0.22, size * 0.045, size * 0.045)
    p.drawPath(left_tick)

    right_tick = QPainterPath()
    right_tick.addRoundedRect(size * 0.64, size * 0.455, size * 0.095, size * 0.22, size * 0.045, size * 0.045)
    p.drawPath(right_tick)

    # Subtle Emerald acoustic origin dot
    p.setBrush(QColor("#30A46C"))
    dot_r = size * 0.048
    p.drawEllipse(
        int(size * 0.758 - dot_r),
        int(size * 0.758 - dot_r),
        int(dot_r * 2),
        int(dot_r * 2),
    )

    p.end()
    return QPixmap.fromImage(img)


if __name__ == "__main__":
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    pix = render_tomflow_pixmap(256)
    out = Path(__file__).resolve().parent / "tomflow.ico"
    pix.save(str(out), "ICO")
    print(f"Generated {out}")
