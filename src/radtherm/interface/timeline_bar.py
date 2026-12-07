"""Timeline bar under the Flow view: the run's time axis, event markers and the clock.

Clicking a marker emits ``markerClicked(index)``; clicking or dragging elsewhere emits
``scrubbed(time_s)``. The pixel ↔ time mapping is in :meth:`TimelineBar.time_to_x` /
:meth:`TimelineBar.x_to_time`.

Owner: Siyam S. Buzuneh · Leul A. Kassahun.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from radtherm.visualization.timeline import TimelineEvent

__all__ = ["MARKER_HIT_PX", "TimelineBar"]

MARGIN_PX = 12
MARKER_HIT_PX = 7
"""A click within this many pixels of a marker selects it."""
BAR_HEIGHT_PX = 44
_MARKER = QColor("#D55E00")
_CURSOR = QColor("#0072B2")


class TimelineBar(QWidget):
    """Time axis with clickable event markers.

    Signals:
        markerClicked(int): Index of the clicked event.
        scrubbed(float): Time (s) clicked or dragged to.
    """

    markerClicked = Signal(int)
    scrubbed = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.start_s = 0.0
        self.end_s = 1.0
        self.events: tuple[TimelineEvent, ...] = ()
        self.time_s = 0.0
        self.setFixedHeight(BAR_HEIGHT_PX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(False)
        self.setAccessibleName("Event timeline")

    def set_run(self, start_s: float, end_s: float, events: Sequence[TimelineEvent]) -> None:
        """Time range and events of the run."""
        self.start_s = float(start_s)
        self.end_s = float(end_s) if end_s > start_s else float(start_s) + 1.0
        self.events = tuple(events)
        self.setToolTip("\n".join(e.label for e in self.events))
        self.update()

    def set_time(self, time_s: float) -> None:
        """Move the clock marker."""
        self.time_s = float(time_s)
        self.update()

    def time_to_x(self, time_s: float) -> float:
        """Pixel x of ``time_s``."""
        span = self.width() - 2 * MARGIN_PX
        frac = (time_s - self.start_s) / (self.end_s - self.start_s)
        return MARGIN_PX + min(max(frac, 0.0), 1.0) * span

    def x_to_time(self, x: float) -> float:
        """Time at pixel ``x`` (clamped to the run)."""
        span = max(self.width() - 2 * MARGIN_PX, 1)
        frac = min(max((x - MARGIN_PX) / span, 0.0), 1.0)
        return self.start_s + frac * (self.end_s - self.start_s)

    def marker_at(self, x: float) -> int | None:
        """Index of the event marker within :data:`MARKER_HIT_PX` of ``x``, if any."""
        best: tuple[float, int] | None = None
        for k, event in enumerate(self.events):
            d = abs(self.time_to_x(event.time_s) - x)
            if d <= MARKER_HIT_PX and (best is None or d < best[0]):
                best = (d, k)
        return None if best is None else best[1]

    # -- Qt events ----------------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Marker click or scrub."""
        x = event.position().x()
        marker = self.marker_at(x)
        if marker is not None:
            self.markerClicked.emit(marker)
        else:
            self.scrubbed.emit(self.x_to_time(x))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Drag to scrub."""
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.scrubbed.emit(self.x_to_time(event.position().x()))

    def paintEvent(self, event: QPaintEvent) -> None:
        """Axis, markers, labels and the clock."""
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        mid = self.height() / 2
        p.setPen(QPen(self.palette().text().color(), 2))
        p.drawLine(QPointF(MARGIN_PX, mid), QPointF(self.width() - MARGIN_PX, mid))
        p.drawText(
            QRectF(0, mid + 4, self.width(), mid - 4),
            int(Qt.AlignmentFlag.AlignLeft),
            f"  {self.start_s:g} s",
        )
        p.drawText(
            QRectF(0, mid + 4, self.width() - 4, mid - 4),
            int(Qt.AlignmentFlag.AlignRight),
            f"{self.end_s:g} s  ",
        )
        p.setBrush(_MARKER)
        p.setPen(QPen(_MARKER, 1))
        for event_ in self.events:
            x = self.time_to_x(event_.time_s)
            p.drawPolygon(
                QPolygonF([QPointF(x, mid - 2), QPointF(x - 6, mid - 14), QPointF(x + 6, mid - 14)])
            )
        x = self.time_to_x(self.time_s)
        p.setPen(QPen(_CURSOR, 3))
        p.drawLine(QPointF(x, 4), QPointF(x, self.height() - 4))
        p.end()
