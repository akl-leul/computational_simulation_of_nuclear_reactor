"""Control-room panel of the plant tab (M9): console, annunciator, mimic, trends, scenarios, log.

It reads the running plant through a small session protocol (latest state, trend buffer, event
log) and sends commands back through ``submit``. :meth:`refresh` is called from the tab's frame
timer at a lower rate than the 3D frames.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.plant.annunciator_panel import AnnunciatorPanel
from radtherm.interface.plant.console import OperatorConsole
from radtherm.interface.plant.mimic import MimicDiagram
from radtherm.interface.plant.scenario_panel import EventLogView, ScenarioPanel
from radtherm.interface.plant.trends import PlantTrends
from radtherm.services.plant_controls import Command, PlantState, TrendSample

TAB_TITLES = ("Console", "Alarms", "Mimic", "Trends", "Scenarios", "Event log")
"""Sub-tabs of the panel, in order."""


class SessionLike(Protocol):
    """What the panel needs from the running plant."""

    def submit(self, command: Command) -> None: ...  # noqa: D102

    def latest(self) -> PlantState: ...  # noqa: D102

    def trends(self) -> list[TrendSample]: ...  # noqa: D102

    def events(self) -> list[tuple[float, str]]: ...  # noqa: D102

    def write_log(self, out_dir: Path) -> list[Path]: ...  # noqa: D102


def _scrolling(page: QWidget) -> QScrollArea:
    """``page`` in a vertical scroll area, so a short panel never clips its controls."""
    area = QScrollArea()
    area.setWidget(page)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return area


class ControlRoomPanel(QWidget):
    """All operator views of the running plant.

    Signals:
        partClicked(str): A mimic symbol was clicked (select that part in 3D).
    """

    partClicked = Signal(str)

    def __init__(
        self,
        session: SessionLike,
        bank_names: tuple[str, ...],
        loops: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.session = session
        self.console = OperatorConsole(session.submit, bank_names, loops)
        self.annunciator = AnnunciatorPanel(session.submit)
        self.mimic = MimicDiagram()
        self.mimic.partClicked.connect(self.partClicked.emit)
        self.trends = PlantTrends()
        self.scenarios = ScenarioPanel()
        self.log = EventLogView()
        self.save_log_button = QPushButton("Save session log (CSV)…")
        self.save_log_button.clicked.connect(self._save_log)
        log_page = QWidget()
        log_lay = QVBoxLayout(log_page)
        log_lay.addWidget(self.log, 1)
        log_lay.addWidget(self.save_log_button)
        self.tabs = QTabWidget()
        for title, page in zip(
            TAB_TITLES,
            (
                _scrolling(self.console),
                _scrolling(self.annunciator),
                self.mimic,
                self.trends,
                _scrolling(self.scenarios),
                log_page,
            ),
            strict=True,
        ):
            self.tabs.addTab(page, title)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.tabs)
        self.saved: list[Path] = []

    def refresh(self) -> PlantState:
        """Bring every view in line with the plant (the trends only when visible)."""
        state = self.session.latest()
        self.console.set_state(state)
        self.annunciator.set_alarms(state.alarms)
        self.mimic.set_state(state)
        self.log.set_events(self.session.events())
        if self.tabs.currentWidget() is self.trends:
            self.trends.set_samples(self.session.trends())
        return state

    def show_in_mimic(self, key: str) -> str | None:
        """Switch to the mimic and highlight a part (a card's "Show in mimic")."""
        self.tabs.setCurrentWidget(self.mimic)
        return self.mimic.highlight(key)

    def save_log(self, out_dir: Path) -> list[Path]:
        """Write the session trends and events as CSV."""
        self.saved = self.session.write_log(out_dir)
        return self.saved

    def _save_log(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Folder for the session log")
        if folder:
            self.save_log(Path(folder))
