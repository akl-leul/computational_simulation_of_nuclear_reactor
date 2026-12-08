"""Qt mouse and keyboard → plant navigation input (used by the off-screen mirror view).

In mirror mode the 3D image is a Qt label, so Qt receives the events. :class:`NavInputCollector`
filters the label's events and keeps what the navigator needs until the next frame. (An embedded
or separate Panda3D window is read by the view itself.)

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent

from radtherm.services.plant_service import NavInput

__all__ = ["KEY_NAMES", "NavInputCollector"]

KEY_NAMES: dict[int, str] = {
    Qt.Key.Key_W: "w",
    Qt.Key.Key_A: "a",
    Qt.Key.Key_S: "s",
    Qt.Key.Key_D: "d",
    Qt.Key.Key_Q: "q",
    Qt.Key.Key_E: "e",
    Qt.Key.Key_C: "c",
    Qt.Key.Key_Space: "space",
    Qt.Key.Key_Shift: "shift",
}
"""Qt keys the navigator listens to."""
WHEEL_NOTCH = 120.0
"""Qt angle delta of one wheel notch (1/8 degree units)."""
CLICK_SLOP_PX = 4.0
"""Largest mouse travel between press and release that still counts as a click."""


class NavInputCollector(QObject):
    """Event filter that accumulates navigation input between frames."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.keys: set[str] = set()
        self._dx = 0.0
        self._dy = 0.0
        self._wheel = 0.0
        self._jump = False
        self._drag: Literal["rotate", "pan"] | None = None
        self._last: tuple[float, float] | None = None
        self._press: tuple[float, float] | None = None
        self.click: tuple[float, float] | None = None
        """Last left click (widget px) not yet taken."""
        self.hover_pos: tuple[float, float] | None = None
        """Mouse position over the widget (px), None outside."""

    def take_click(self) -> tuple[float, float] | None:
        """The last left click (widget px) since the previous call, if any."""
        click, self.click = self.click, None
        return click

    def take(self) -> NavInput:
        """Input since the last call (keys stay held until released)."""
        inp = NavInput(
            frozenset(self.keys), self._dx, self._dy, self._drag, self._wheel, self._jump
        )
        self._dx = self._dy = self._wheel = 0.0
        self._jump = False
        return inp

    def clear(self) -> None:
        """Forget held keys and buttons (focus lost, view hidden)."""
        self.keys.clear()
        self._drag = None
        self._last = None
        self._press = None
        self.click = None
        self.hover_pos = None
        self.take()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Collect key, mouse and wheel events; the events still reach the widget."""
        kind = event.type()
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            assert isinstance(event, QKeyEvent)
            name = KEY_NAMES.get(event.key())
            if name is not None and not event.isAutoRepeat():
                if kind == QEvent.Type.KeyPress:
                    self.keys.add(name)
                    self._jump = self._jump or name == "space"
                else:
                    self.keys.discard(name)
        elif kind == QEvent.Type.MouseButtonPress:
            assert isinstance(event, QMouseEvent)
            left = event.button() == Qt.MouseButton.LeftButton
            self._drag = "rotate" if left else "pan"
            self._last = (event.position().x(), event.position().y())
            self._press = self._last if left else None
        elif kind == QEvent.Type.MouseButtonRelease:
            assert isinstance(event, QMouseEvent)
            pos = (event.position().x(), event.position().y())
            p = self._press
            if p is not None and max(abs(pos[0] - p[0]), abs(pos[1] - p[1])) <= CLICK_SLOP_PX:
                self.click = pos
            self._press = None
            self._drag = None
            self._last = None
        elif kind == QEvent.Type.MouseMove and self._drag is None:
            assert isinstance(event, QMouseEvent)
            self.hover_pos = (event.position().x(), event.position().y())
        elif kind == QEvent.Type.Leave:
            self.hover_pos = None
        elif kind == QEvent.Type.MouseMove and self._drag is not None:
            assert isinstance(event, QMouseEvent)
            pos = (event.position().x(), event.position().y())
            if self._last is not None:
                self._dx += pos[0] - self._last[0]
                self._dy += pos[1] - self._last[1]
            self._last = pos
        elif kind == QEvent.Type.Wheel:
            assert isinstance(event, QWheelEvent)
            self._wheel += event.angleDelta().y() / WHEEL_NOTCH
        elif kind == QEvent.Type.FocusOut:
            self.clear()
        return False
