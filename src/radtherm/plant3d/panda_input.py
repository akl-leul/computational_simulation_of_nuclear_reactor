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

    def _on_wheel(self, notch: float) -> None:
        self._wheel += notch

    def _on_jump(self) -> None:
        self._jump = True

    def close(self) -> None:
        """Stop listening for the wheel and jump events."""
        for name in (*_WHEEL_EVENTS, "space"):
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
