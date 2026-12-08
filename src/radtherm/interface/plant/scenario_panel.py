"""Scenario panel and event log (M9).

The scenario panel runs a bundled plant scenario headless on a worker thread (the live plant
keeps running) and shows its expected-trend checks; the CSV files go to a chosen folder. The
event log view shows the live plant's events as they arrive.
"""

from __future__ import annotations

import logging
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from radtherm.services.errors import describe
from radtherm.services.plant_controls import SCENARIO_LABEL, ScenarioResult
from radtherm.services.plant_service import list_plant_scenarios, run_plant_scenario

_LOG = logging.getLogger(__name__)

Runner = Callable[[str, Path | None], tuple[ScenarioResult, list[Path]]]
"""Runs a scenario stem, writing its CSV files to the folder if one is given."""


def _default_runner(stem: str, out_dir: Path | None) -> tuple[ScenarioResult, list[Path]]:
    return run_plant_scenario(stem, out_dir)


class _Worker(QObject):
    finished = Signal(object, object)
    failed = Signal(str)

    def __init__(self, runner: Runner, stem: str, out_dir: Path | None) -> None:
        super().__init__()
        self.runner, self.stem, self.out_dir = runner, stem, out_dir

    @Slot()
    def run(self) -> None:
        tracer = threading.gettrace()  # let coverage / debuggers follow into the QThread
        if tracer is not None:
            sys.settrace(tracer)
        try:
            result, files = self.runner(self.stem, self.out_dir)
        except Exception as exc:  # the GUI must survive anything; the log keeps the traceback
            _LOG.exception("plant scenario %s failed", self.stem)
            self.failed.emit(describe(exc).summary)
            return
        self.finished.emit(result, files)


class ScenarioPanel(QWidget):
    """Pick a scenario, run it headless, read its checks.

    Signals:
        done(object): The run finished (its ``ScenarioResult``).
    """

    done = Signal(object)

    def __init__(
        self,
        runner: Runner | None = None,
        *,
        choose_dir: Callable[[], Path | None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.runner = runner or _default_runner
        self.choose_dir = choose_dir or self._ask_dir
        self.result: ScenarioResult | None = None
        self.files: list[Path] = []
        self._thread: QThread | None = None
        self._worker: _Worker | None = None
        self.list = QListWidget()
        self.stems: list[str] = []
        for stem, name in list_plant_scenarios():
            self.list.addItem(name)
            self.stems.append(stem)
        if self.stems:
            self.list.setCurrentRow(0)
        self.run_button = QPushButton("Run headless")
        self.run_button.clicked.connect(lambda: self.run(save=False))
        self.save_button = QPushButton("Run and save CSV…")
        self.save_button.clicked.connect(lambda: self.run(save=True))
        self.status = QLabel(SCENARIO_LABEL)
        self.status.setWordWrap(True)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Check", "Observed", "Result"])
        self.table.horizontalHeader().setStretchLastSection(True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.save_button)
        lay = QVBoxLayout(self)
        lay.addWidget(self.list)
        lay.addLayout(buttons)
        lay.addWidget(self.status)
        lay.addWidget(self.table, 1)

    def _ask_dir(self) -> Path | None:
        folder = QFileDialog.getExistingDirectory(self, "Folder for the scenario CSV files")
        return Path(folder) if folder else None

    @property
    def running(self) -> bool:
        """A scenario is running."""
        return self._thread is not None

    def run(self, *, save: bool) -> bool:
        """Start the selected scenario; returns False if none is selected or one is running."""
        row = self.list.currentRow()
        if self.running or row < 0:
            return False
        out_dir = self.choose_dir() if save else None
        if save and out_dir is None:
            return False
        stem = self.stems[row]
        self.status.setText(f"Running {self.list.item(row).text()}…")
        self.run_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self._thread = QThread(self)
        self._worker = _Worker(self.runner, stem, out_dir)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._finished)
        self._worker.failed.connect(self._failed)
        self._thread.start()
        return True

    def wait_idle(self) -> None:
        """Block until a running scenario has finished (before the panel is destroyed)."""
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()

    def _end(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
        self._worker = None
        self.run_button.setEnabled(True)
        self.save_button.setEnabled(True)

    def _finished(self, result: ScenarioResult, files: list[Path]) -> None:
        self._end()
        self.result, self.files = result, files
        self.table.setRowCount(len(result.checks))
        for r, c in enumerate(result.checks):
            observed = c.observed if isinstance(c.observed, str) else f"{c.observed:.4g}"
            for col, text in enumerate(
                (c.check.description or c.check.quantity, observed, "pass" if c.passed else "FAIL")
            ):
                self.table.setItem(r, col, QTableWidgetItem(text))
        n_ok = sum(c.passed for c in result.checks)
        saved = f" Saved to {files[0].parent}." if files else ""
        self.status.setText(
            f"{result.scenario.name}: {n_ok}/{len(result.checks)} checks passed.{saved} "
            f"{SCENARIO_LABEL}"
        )
        self.done.emit(result)

    def _failed(self, message: str) -> None:
        self._end()
        self.status.setText(f"The scenario failed: {message}")


class EventLogView(QPlainTextEdit):
    """The live plant's event log (newest last)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(5000)
        self.shown = 0
        self._last: tuple[float, str] | None = None

    def set_events(self, events: list[tuple[float, str]]) -> None:
        """Show the log; only entries after the last one shown are appended.

        The runtime keeps a bounded log, so the position is found by the last entry shown, not
        by count; if that entry is gone (a new session), the view starts over.
        """
        start = 0
        if self._last is not None:
            try:
                start = len(events) - events[::-1].index(self._last)
            except ValueError:
                self.clear()
                self.shown = 0
        for t, text in events[start:]:
            self.appendPlainText(f"{t:9.1f} s  {text}")
            self.shown += 1
        if events:
            self._last = events[-1]
