"""Clickable top-down minimap of the current zone, with the camera marker.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from radtherm.services.plant_service import MapShape

__all__ = ["Minimap"]

MAP_PX = 180
MARGIN_PX = 6.0
MARKER_PX = 7.0
_BG = QColor(40, 44, 48)
_FILL = QColor(120, 128, 136)
_EDGE = QColor(200, 205, 210)
_MARKER = QColor(255, 170, 40)


class Minimap(QWidget):
    """Top-down outlines; click to move there.

    Signals:
        clicked(x_m, y_m): A map point was clicked (world metres).
    """

    clicked = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(MAP_PX, MAP_PX)
        self.setToolTip("Minimap: click to go there")
        self.extent: tuple[float, float, float, float] = (-1.0, -1.0, 1.0, 1.0)
        self.shapes: list[MapShape] = []
        self.marker: tuple[float, float, float] | None = None

    def set_map(self, extent: tuple[float, float, float, float], shapes: list[MapShape]) -> None:
        """Show a zone's outlines inside ``extent`` (x0, y0, x1, y1)."""
        self.extent = extent
        self.shapes = shapes
        self.update()

    def set_marker(self, x: float, y: float, heading_deg: float) -> None:
        """Camera position and heading (Panda3D: 0 looks along +Y)."""
        self.marker = (x, y, heading_deg)
        self.update()

    # -- mapping ----------------------------------------------------------------------------
    def _scale(self) -> tuple[float, float, float]:
        x0, y0, x1, y1 = self.extent
        avail = min(self.width(), self.height()) - 2 * MARGIN_PX
        k = avail / max(x1 - x0, y1 - y0, 1e-9)
        return k, MARGIN_PX - x0 * k, MARGIN_PX + y1 * k

    def to_px(self, x: float, y: float) -> QPointF:
        """World (x, y) → widget pixel (north up)."""
        k, ox, oy = self._scale()
        return QPointF(ox + x * k, oy - y * k)

    def to_world(self, px: QPointF) -> tuple[float, float]:
        """Widget pixel → world (x, y)."""
        k, ox, oy = self._scale()
        return (px.x() - ox) / k, (oy - px.y()) / k

    # -- Qt ---------------------------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw the outlines and the marker."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), _BG)
        x0, y0, x1, y1 = self.extent
        p.setPen(QPen(_EDGE, 1.0, Qt.PenStyle.DashLine))
        p.drawRect(QRectF(self.to_px(x0, y1), self.to_px(x1, y0)))
        p.setPen(QPen(_EDGE, 1.0))
        p.setBrush(_FILL)
        k, _, _ = self._scale()
        for s in self.shapes:
            if s.kind == "rect":
                p.drawRect(QRectF(self.to_px(s.x0, s.y1), self.to_px(s.x1, s.y0)))
            else:
                p.drawEllipse(self.to_px(s.x0, s.y0), s.radius * k, s.radius * k)
        if self.marker is not None:
            x, y, h = self.marker
            c = self.to_px(x, y)
            a = math.radians(h)
            fwd = QPointF(-math.sin(a), -math.cos(a))  # screen y points south
            side = QPointF(-fwd.y(), fwd.x())
            tri = QPolygonF(
                [
                    c + fwd * MARKER_PX,
                    c - fwd * (MARKER_PX * 0.6) + side * (MARKER_PX * 0.6),
                    c - fwd * (MARKER_PX * 0.6) - side * (MARKER_PX * 0.6),
                ]
            )
            p.setBrush(_MARKER)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(tri)
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Emit the clicked world point."""
        x, y = self.to_world(event.position())
        self.clicked.emit(x, y)
