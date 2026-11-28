from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPixmap


def render_tomflow_pixmap(size: int = 256) -> QPixmap:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded dark obsidian tile
    margin = size * 0.06
    tile_size = size - margin * 2
    radius = size * 0.24
    tile = QPainterPath()
    tile.addRoundedRect(margin, margin, tile_size, tile_size, radius, radius)
    p.fillPath(tile, QColor("#14161B"))

    # Stylized TomFlow "T" + soundwave bar mark in Coral (#E5484D)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#E5484D"))
    top_bar = QPainterPath()
    top_bar.addRoundedRect(size * 0.24, size * 0.26, size * 0.52, size * 0.13, size * 0.06, size * 0.06)
    p.drawPath(top_bar)

    stem = QPainterPath()
    stem.addRoundedRect(size * 0.435, size * 0.34, size * 0.13, size * 0.42, size * 0.06, size * 0.06)
    p.drawPath(stem)

    # Subtle side wave ticks in crisp white
    p.setBrush(QColor("#F4F4F6"))
    left_tick = QPainterPath()
    left_tick.addRoundedRect(size * 0.26, size * 0.48, size * 0.09, size * 0.20, size * 0.04, size * 0.04)
    p.drawPath(left_tick)

    right_tick = QPainterPath()
    right_tick.addRoundedRect(size * 0.65, size * 0.48, size * 0.09, size * 0.20, size * 0.04, size * 0.04)
    p.drawPath(right_tick)

    p.end()
    return QPixmap.fromImage(img)


if __name__ == "__main__":
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    pix = render_tomflow_pixmap(256)
    out = Path(__file__).resolve().parent / "tomflow.ico"
    pix.save(str(out), "ICO")
    print(f"Generated {out}")
