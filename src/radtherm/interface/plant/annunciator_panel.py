"""Annunciator panel (M9): one window per alarm, coloured by priority, flashing until acked.

Window states follow the usual sequence: dark (clear) → flashing (new, not acknowledged) →
steady (acknowledged, still active, or latched) → dark after Reset once the condition clears.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from radtherm.services.plant_controls import (
    ALARMS,
    AckAlarm,
    AlarmWindow,
    Command,
    ResetAlarm,
)

COLUMNS = 4
"""Windows per row."""

FLASH_MS = 400
"""Half period of the flashing windows."""

PRIORITY_COLOURS = {1: "#d0312d", 2: "#e8a317", 3: "#e3d34f"}
"""Lit window colour by priority (1 trip, 2 warning, 3 advisory)."""

DARK = "#2b2f33"
DARK_TEXT = "#8a9199"


class AnnunciatorPanel(QWidget):
    """The alarm windows with Acknowledge and Reset buttons.

    Args:
        submit: Sends a command to the running plant.
    """

    def __init__(self, submit: Callable[[Command], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.submit = submit
        self.windows: dict[str, QLabel] = {}
        self.priority = {a.id: a.priority for a in ALARMS}
        self.alarms: dict[str, AlarmWindow] = {}
        self.flash_on = True
        grid = QGridLayout()
        grid.setSpacing(3)
        for i, a in enumerate(ALARMS):
            w = QLabel(a.text)
            w.setWordWrap(True)
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            w.setMinimumSize(110, 38)
            w.setToolTip(a.id)
            grid.addWidget(w, i // COLUMNS, i % COLUMNS)
            self.windows[a.id] = w
        self.ack_button = QPushButton("Acknowledge")
        self.ack_button.clicked.connect(lambda: self.submit(AckAlarm()))
        self.reset_button = QPushButton("Reset")
        self.reset_button.setToolTip("Clears acknowledged windows whose condition has cleared")
        self.reset_button.clicked.connect(lambda: self.submit(ResetAlarm()))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.ack_button)
        buttons.addWidget(self.reset_button)
        lay = QVBoxLayout(self)
        lay.addLayout(grid)
        lay.addLayout(buttons)
        self.timer = QTimer(self)
        self.timer.setInterval(FLASH_MS)
        self.timer.timeout.connect(self._flash)
        self.timer.start()
        for key in self.windows:
            self._paint(key)

    def set_alarms(self, alarms: tuple[AlarmWindow, ...]) -> None:
        """Show the plant's alarm windows."""
        for a in alarms:
            old = self.alarms.get(a.id)
            self.alarms[a.id] = a
            if old != a and a.id in self.windows:
                self._paint(a.id)

    def state_of(self, alarm_id: str) -> str:
        """``dark``, ``flashing`` or ``steady`` (for tests and tooltips)."""
        a = self.alarms.get(alarm_id)
        if a is None or not a.latched:
            return "dark"
        return "flashing" if a.flashing else "steady"

    def _flash(self) -> None:
        self.flash_on = not self.flash_on
        for key in self.windows:
            if self.state_of(key) == "flashing":
                self._paint(key)

    def _paint(self, key: str) -> None:
        state = self.state_of(key)
        lit = state == "steady" or (state == "flashing" and self.flash_on)
        bg = PRIORITY_COLOURS.get(self.priority[key], DARK) if lit else DARK
        fg = "black" if lit else DARK_TEXT
        a = self.alarms.get(key)
        border = "2px solid white" if a is not None and a.first_out else "1px solid #555"
        self.windows[key].setStyleSheet(
            f"background: {bg}; color: {fg}; border: {border}; border-radius: 3px; font-size: 9pt;"
        )
