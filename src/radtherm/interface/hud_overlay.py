"""Ride-the-Flow HUD as a Qt panel (Phase 11 Q4: same ``HudState`` as the in-view text).

The panel sits beside the 3D view: Qt widgets cannot be drawn reliably on top of the native VTK
render window on every platform.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from radtherm.visualization.hud import HudState, hud_lines
from radtherm.visualization.style import TemperatureUnit

__all__ = ["HudOverlay"]

_TITLE = "Ride the Flow: computed values at the particle"


class HudOverlay(QFrame):
    """Monospaced HUD text from a :class:`HudState`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudOverlay")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.title = QLabel(_TITLE)
        self.text = QLabel()
        self.text.setObjectName("hudText")
        self.text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.text.setAccessibleName("Ride the Flow HUD")
        lay = QVBoxLayout(self)
        lay.addWidget(self.title)
        lay.addWidget(self.text, 1)
        self.lines: list[str] = []

    def show_state(self, state: HudState, unit: TemperatureUnit) -> None:
        """Show ``state``."""
        self.lines = hud_lines(state, unit)
        self.text.setText("\n".join(self.lines))

    def clear(self) -> None:
        """Empty the panel."""
        self.lines = []
        self.text.setText("")
