"""Run-log viewer: the log records of one run (or all), filtered by level and text.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.error_dialog import open_log_folder
from radtherm.services.logs import LEVELS, LogRecordLine, read_log, run_ids

__all__ = ["ALL_RUNS", "LogViewer"]

ALL_RUNS = "All runs"
COLUMNS = ("Time", "Level", "Run ID", "Logger", "Message")
_LEVEL_COLOURS = {"WARNING": "#8A5300", "ERROR": "#A61B29", "CRITICAL": "#A61B29"}
DEFAULT_LEVEL = "INFO"
WINDOW_SIZE = (1100, 600)


class LogViewer(QDialog):
    """Non-modal dialog listing log records.

    Args:
        run_id: Run selected at first (the last run); ``None`` or ``""`` shows all runs.
        path: Log file to read (default: the file the logging setup writes).
    """

    def __init__(
        self, run_id: str | None = None, path: Path | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Run log")
        self.resize(*WINDOW_SIZE)
        self.path = path
        self.records: list[LogRecordLine] = []
        self.shown: list[LogRecordLine] = []
        self.wanted_run = run_id or ALL_RUNS

        self.run_box = QComboBox()
        self.run_box.setAccessibleName("Run")
        self.level_box = QComboBox()
        self.level_box.setAccessibleName("Minimum level")
        self.level_box.addItems(list(LEVELS))
        self.level_box.setCurrentText(DEFAULT_LEVEL)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search messages")
        self.search.setClearButtonEnabled(True)
        refresh = QPushButton("Refresh")
        folder = QPushButton("Open log folder")
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        for col in range(len(COLUMNS) - 1):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.count = QLabel()

        top = QHBoxLayout()
        for label, widget in (("Run", self.run_box), ("Level ≥", self.level_box)):
            top.addWidget(QLabel(label))
            top.addWidget(widget)
        top.addWidget(self.search, 1)
        top.addWidget(refresh)
        top.addWidget(folder)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.count)

        refresh.clicked.connect(self.reload)
        folder.clicked.connect(lambda: open_log_folder())
        self.run_box.currentIndexChanged.connect(lambda *_: self.apply_filters())
        self.level_box.currentIndexChanged.connect(lambda *_: self.apply_filters())
        self.search.textChanged.connect(lambda *_: self.apply_filters())
        self.reload()

    def reload(self) -> None:
        """Re-read the log files (keeps the selected run if it still exists)."""
        current = self.run_box.currentText() or self.wanted_run
        self.records = read_log(self.path)
        self.run_box.blockSignals(True)
        self.run_box.clear()
        self.run_box.addItem(ALL_RUNS)
        self.run_box.addItems(list(reversed(run_ids(self.records))))
        index = self.run_box.findText(current)
        self.run_box.setCurrentIndex(max(index, 0))
        self.run_box.blockSignals(False)
        self.apply_filters()

    def apply_filters(self) -> None:
        """Show the records matching run, level and search text."""
        run = self.run_box.currentText()
        level = self.level_box.currentText()
        needle = self.search.text().strip().lower()
        self.shown = [
            r
            for r in self.records
            if (run in ("", ALL_RUNS) or r.run_id == run)
            and r.at_least(level)
            and (not needle or needle in r.text.lower())
        ]
        self.table.setRowCount(len(self.shown))
        for row, record in enumerate(self.shown):
            colour = _LEVEL_COLOURS.get(record.level)
            values = (record.time, record.level, record.run_id, record.logger, record.text)
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(record.text if col == len(values) - 1 else value)
                if colour is not None:
                    item.setForeground(QBrush(QColor(colour)))
                self.table.setItem(row, col, item)
        self.table.resizeRowsToContents()
        self.count.setText(f"{len(self.shown)} of {len(self.records)} records")
        self.table.scrollToBottom()
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
