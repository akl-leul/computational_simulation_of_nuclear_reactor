"""Run controls: mode selector, Run / Pause / Cancel / Reset, progress bar and status.

Button states follow the run state (IDLE / RUNNING / PAUSED / DONE) and whether the panel's case
is valid. Steady runs take about 10 ms, so for them the progress bar is indeterminate and Pause
and Cancel stay disabled (Phase 12 Q4).

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QWidget,
)

from radtherm.interface.workers import RunState
from radtherm.services.simulation_service import Mode

__all__ = ["PROGRESS_SCALE", "SimulationControls"]

PROGRESS_SCALE = 1000
"""Progress bar resolution (steps are mapped onto 0…PROGRESS_SCALE)."""


class SimulationControls(QWidget):
    """Mode selector, run buttons and progress.

    Signals:
        runRequested(mode), pauseRequested(), resumeRequested(), cancelRequested(),
        resetRequested(), modeChanged(mode).
    """

    runRequested = Signal(str)
    pauseRequested = Signal()
    resumeRequested = Signal()
    cancelRequested = Signal()
    resetRequested = Signal()
    modeChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = RunState.IDLE
        self.can_run = False
        self.block_reason = ""
        self.mode_box = QComboBox()
        self.mode_box.addItem("Steady state", "steady")
        self.mode_box.addItem("Transient", "transient")
        self.mode_box.setAccessibleName("Simulation mode")
        self.run_button = QPushButton("Run")
        self.pause_button = QPushButton("Pause")
        self.cancel_button = QPushButton("Cancel")
        self.reset_button = QPushButton("Reset")
        self.progress = QProgressBar()
        self.progress.setRange(0, PROGRESS_SCALE)
        self.progress.setTextVisible(True)
        self.status = QLabel("Ready")
        self.status.setWordWrap(True)
        self.run_button.setToolTip("Run the simulation (Ctrl+R)")
        self.run_button.setShortcut("Ctrl+R")

        grid = QGridLayout(self)
        grid.addWidget(QLabel("Mode"), 0, 0)
        grid.addWidget(self.mode_box, 0, 1, 1, 3)
        for col, button in enumerate(
            (self.run_button, self.pause_button, self.cancel_button, self.reset_button)
        ):
            grid.addWidget(button, 1, col)
        grid.addWidget(self.progress, 2, 0, 1, 4)
        grid.addWidget(self.status, 3, 0, 1, 4)

        self.run_button.clicked.connect(lambda: self.runRequested.emit(self.mode))
        self.pause_button.clicked.connect(self._pause_clicked)
        self.cancel_button.clicked.connect(self.cancelRequested)
        self.reset_button.clicked.connect(self.resetRequested)
        self.mode_box.currentIndexChanged.connect(lambda *_: self._mode_changed())
        self.set_state(RunState.IDLE)

    @property
    def mode(self) -> Mode:
        """Selected mode."""
        return "transient" if self.mode_box.currentData() == "transient" else "steady"

    def set_mode(self, mode: Mode) -> None:
        """Select a mode."""
        self.mode_box.setCurrentIndex(self.mode_box.findData(mode))

    def set_can_run(self, ok: bool, reason: str = "") -> None:
        """Whether Run is allowed (valid case, scenario for transient), with the reason if not."""
        self.can_run = ok
        self.block_reason = reason
        self._refresh()

    def set_state(self, state: RunState) -> None:
        """Update the buttons for ``state``."""
        self.state = state
        if state is RunState.RUNNING:
            if self.mode == "steady":
                self.progress.setRange(0, 0)  # indeterminate
            self.status.setText("Running…")
        elif state is RunState.PAUSED:
            self.status.setText("Paused")
        elif state is RunState.IDLE:
            self.progress.setRange(0, PROGRESS_SCALE)
            self.progress.setValue(0)
            self.status.setText("Ready")
        else:  # DONE: the window sets the outcome text
            self.progress.setRange(0, PROGRESS_SCALE)
        self._refresh()

    def set_progress(self, step: int, n_steps: int, time_s: float, end_s: float) -> None:
        """Show transient progress."""
        self.progress.setRange(0, PROGRESS_SCALE)
        self.progress.setValue(round(PROGRESS_SCALE * step / max(n_steps, 1)))
        self.progress.setFormat(f"t = {time_s:.4g} / {end_s:.4g} s  (%p%)")

    def set_outcome(self, text: str, *, complete: bool = True) -> None:
        """Final status text after a run."""
        if complete:
            self.progress.setValue(PROGRESS_SCALE)
        self.status.setText(text)

    def _refresh(self) -> None:
        active = self.state in (RunState.RUNNING, RunState.PAUSED)
        transient = self.mode == "transient"
        self.run_button.setEnabled(self.can_run and not active)
        self.run_button.setToolTip(
            "Run the simulation (Ctrl+R)" if self.can_run else f"Cannot run: {self.block_reason}"
        )
        self.pause_button.setEnabled(active and transient)
        self.pause_button.setText("Resume" if self.state is RunState.PAUSED else "Pause")
        self.cancel_button.setEnabled(active and transient)
        self.reset_button.setEnabled(not active)
        self.mode_box.setEnabled(not active)
        if not active and not self.can_run and self.block_reason:
            self.status.setText(f"Cannot run: {self.block_reason}")
        elif not active and self.state is RunState.IDLE:
            self.status.setText("Ready")

    def _pause_clicked(self) -> None:
        if self.state is RunState.PAUSED:
            self.resumeRequested.emit()
        else:
            self.pauseRequested.emit()

    def _mode_changed(self) -> None:
        self.modeChanged.emit(self.mode)
        self._refresh()
