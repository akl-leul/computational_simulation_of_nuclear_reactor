"""Blueprint tab: the four Phase 09 sheets, drawn live from the panel's current (valid) case.

Editing a radius in the parameter panel redraws the sheet (debounced). The coolant overlay needs
a steady result for exactly this case; otherwise the toggle is disabled and says why. A full sheet
redraw costs about 0.4 s, so the overlay's flow arrows are drawn static here (no animation).

Owner: Siyam S. Buzuneh · Leul A. Kassahun.
"""

from __future__ import annotations

from collections.abc import Callable

from matplotlib.figure import Figure
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from radtherm.interface.plot_widgets import FigureView
from radtherm.services.types import RadthermCase, Result, SteadyResult
from radtherm.visualization.blueprint import THEMES
from radtherm.visualization.blueprint.sheets import (
    lattice_sheet,
    longitudinal_section_sheet,
    radial_section_sheet,
    subchannel_sheet,
)

__all__ = ["REDRAW_DELAY_MS", "SHEETS", "BlueprintTab"]

REDRAW_DELAY_MS = 300
SHEETS: tuple[tuple[str, str], ...] = (
    ("radial", "1 — Radial cross-section"),
    ("longitudinal", "2 — Longitudinal section"),
    ("subchannel", "3 — Subchannel geometry"),
    ("lattice", "4 — Assembly lattice plan"),
)
_NO_RESULT = "The overlay needs a steady result for exactly this case: run a steady state."


class BlueprintTab(QWidget):
    """Sheet / theme selectors, overlay toggle and the drawing."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.case: RadthermCase | None = None
        self.result: Result | None = None
        self.redraws = 0
        self.sheet_box = QComboBox()
        self.sheet_box.setAccessibleName("Sheet")
        for key, title in SHEETS:
            self.sheet_box.addItem(title, key)
        self.theme_box = QComboBox()
        self.theme_box.setAccessibleName("Theme")
        for name in THEMES:
            self.theme_box.addItem(name, name)
        self.overlay = QCheckBox("Live coolant overlay")
        self.note = QLabel()
        self.view = FigureView()
        top = QHBoxLayout()
        for label, widget in (("Sheet", self.sheet_box), ("Theme", self.theme_box)):
            top.addWidget(QLabel(label))
            top.addWidget(widget)
        top.addWidget(self.overlay)
        top.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.note)
        lay.addWidget(self.view, 1)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(REDRAW_DELAY_MS)
        self.timer.timeout.connect(self.redraw)
        for box in (self.sheet_box, self.theme_box):
            box.currentIndexChanged.connect(lambda *_: self.schedule())
        self.overlay.toggled.connect(lambda *_: self.schedule())
        self._update_overlay_state()

    @property
    def figure(self) -> Figure | None:
        """The sheet on screen."""
        return self.view.figure

    @property
    def overlay_result(self) -> SteadyResult | None:
        """The steady result usable for the overlay (same case as the panel), if any."""
        r = self.result
        if isinstance(r, SteadyResult) and self.case is not None and r.case == self.case:
            return r
        return None

    def set_case(self, case: RadthermCase | None) -> None:
        """New panel case (``None`` while invalid: the last valid drawing stays)."""
        if case is None:
            self.note.setText("Showing the last valid input: fix the parameters to update.")
            return
        self.note.setText("")
        self.case = case
        self._update_overlay_state()
        self.schedule()

    def set_result(self, result: Result | None) -> None:
        """New result (used for the overlay)."""
        self.result = result
        self._update_overlay_state()
        self.schedule()

    def select(self, key: str) -> None:
        """Select a sheet by key."""
        self.sheet_box.setCurrentIndex(self.sheet_box.findData(key))

    def schedule(self) -> None:
        """Redraw after the debounce delay."""
        self.timer.start()

    def redraw(self) -> None:
        """Draw the selected sheet now."""
        self.timer.stop()
        if self.case is None:
            self.view.set_figure(None)
            return
        case = self.case
        theme = THEMES[str(self.theme_box.currentData())]
        result = self.overlay_result
        overlay = self.overlay.isChecked() and result is not None
        builders: dict[str, Callable[[], Figure]] = {
            "radial": lambda: radial_section_sheet(case, theme=theme),
            "longitudinal": lambda: longitudinal_section_sheet(
                case, theme=theme, result=result, overlay=overlay
            ),
            "subchannel": lambda: subchannel_sheet(case, theme=theme),
            "lattice": lambda: lattice_sheet(case, theme=theme),
        }
        self.view.set_figure(builders[str(self.sheet_box.currentData())]())
        self.redraws += 1

    def _update_overlay_state(self) -> None:
        usable = self.overlay_result is not None
        self.overlay.setEnabled(usable)
        self.overlay.setToolTip("" if usable else _NO_RESULT)
