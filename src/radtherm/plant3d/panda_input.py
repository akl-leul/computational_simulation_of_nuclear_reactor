"""Navigation input read from Panda3D's own window (embedded child window or separate window).

When the 3D view is a native Panda3D window, Qt never sees its mouse and keyboard events, so the
view polls Panda3D once per frame and hands the result to the navigator as a
:class:`~radtherm.plant3d.navigation.NavInput`. (In the off-screen mirror mode the Qt widget
collects the same input itself.)

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from typing import Any

from radtherm.plant3d.navigation import NavInput

__all__ = ["PandaInput"]

NAV_KEYS = ("w", "a", "s", "d", "q", "e", "c")
_WHEEL_EVENTS = {"wheel_up": 1.0, "wheel_down": -1.0}
CLICK_SLOP = 0.01
"""Largest pointer travel (normalised units) between press and release for a click."""


class PandaInput:
    """Polls a ShowBase's mouse watcher; wheel notches arrive as events and are counted."""

    def __init__(self, base: Any) -> None:
        self.base = base
        self._wheel = 0.0
        self._jump = False
        self._last_px: tuple[float, float] | None = None
        for name, notch in _WHEEL_EVENTS.items():
            base.accept(name, self._on_wheel, [notch])
        base.accept("space", self._on_jump)
        self._press: tuple[float, float] | None = None
        self._click: tuple[float, float] | None = None
        base.accept("mouse1", self._on_press)
        base.accept("mouse1-up", self._on_release)

    def pointer(self) -> tuple[float, float] | None:
        """Mouse position in the window (−1 … 1, y up), or None outside it."""
        mw = getattr(self.base, "mouseWatcherNode", None)
        if mw is None or not mw.hasMouse():
            return None
        m = mw.getMouse()
        return float(m.getX()), float(m.getY())

    def _on_press(self) -> None:
        self._press = self.pointer()

    def _on_release(self) -> None:
        up, down = self.pointer(), self._press
        if (
            down is not None
            and up is not None
            and max(abs(up[0] - down[0]), abs(up[1] - down[1])) <= CLICK_SLOP
        ):
            self._click = up
        self._press = None

    def take_click(self) -> tuple[float, float] | None:
        """The last click (normalised, y up) since the previous call, if any."""
        click, self._click = self._click, None
        return click

    def _on_wheel(self, notch: float) -> None:
        self._wheel += notch

    def _on_jump(self) -> None:
        self._jump = True

    def close(self) -> None:
        """Stop listening for the wheel, jump and click events."""
        for name in (*_WHEEL_EVENTS, "space", "mouse1", "mouse1-up"):
            self.base.ignore(name)

    def take(self) -> NavInput:
        """The input since the last call."""
        from panda3d.core import KeyboardButton, MouseButton

        mw = getattr(self.base, "mouseWatcherNode", None)
        wheel, jump = self._wheel, self._jump
        self._wheel, self._jump = 0.0, False
        if mw is None:
            return NavInput(wheel=wheel, jump=jump)
        keys = {k for k in NAV_KEYS if mw.isButtonDown(KeyboardButton.asciiKey(k))}
        if mw.isButtonDown(KeyboardButton.shift()):
            keys.add("shift")
        if mw.isButtonDown(KeyboardButton.space()):
            keys.add("space")
        drag: Any = None
        if mw.isButtonDown(MouseButton.one()):
            drag = "rotate"
        elif mw.isButtonDown(MouseButton.three()) or mw.isButtonDown(MouseButton.two()):
            drag = "pan"
        dx = dy = 0.0
        if mw.hasMouse():
            win = self.base.win
            w, h = win.getXSize(), win.getYSize()
            m = mw.getMouse()
            px = ((m.getX() + 1.0) * 0.5 * w, (1.0 - m.getY()) * 0.5 * h)
            if self._last_px is not None and drag is not None:
                dx, dy = px[0] - self._last_px[0], px[1] - self._last_px[1]
            self._last_px = px
        else:
            self._last_px = None
        return NavInput(frozenset(keys), dx, dy, drag, wheel, jump)
