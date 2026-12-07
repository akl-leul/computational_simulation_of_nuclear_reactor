"""Result tabs container, the shared time cursor, and the Data Table tab.

One :class:`TimeCursor` per window holds the snapshot time of a transient result; Summary, 2D
Plots, 3D View, Flow and Data all follow it, so scrubbing anywhere moves every view.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from typing import Any, Protocol

import numpy as np
import pandas as pd
from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    Signal,
)
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSlider,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from radtherm.services.export_service import ExportService
from radtherm.services.types import Result, TransientResult

__all__ = ["DataTab", "PandasModel", "ResultTab", "ResultsView", "TimeCursor", "TimeSlider"]

TABLE_DECIMALS = 6


class TimeCursor(QObject):
    """Snapshot time shared by the result views.

    Signals:
        timeChanged(float): The time moved (only for transients).
        resultChanged(object): A new result (or ``None``) was set.
    """

    timeChanged = Signal(float)
    resultChanged = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.result: Result | None = None
        self.times: np.ndarray = np.zeros(0)
        self.time_s: float | None = None

    @property
    def transient(self) -> bool:
        """True for a transient result."""
        return isinstance(self.result, TransientResult)

    def set_result(self, result: Result | None) -> None:
        """New result: transients start at their last snapshot."""
        self.result = result
        if isinstance(result, TransientResult):
            self.times = np.asarray(result.times_s, dtype=np.float64)
            self.time_s = float(self.times[-1])
        else:
            self.times = np.zeros(0)
            self.time_s = None
        self.resultChanged.emit(result)

    def index(self) -> int:
        """Index of the current snapshot (0 for steady)."""
        if self.time_s is None or self.times.size == 0:
            return 0
        return int(np.argmin(np.abs(self.times - self.time_s)))

    def set_time(self, time_s: float) -> None:
        """Move to ``time_s`` (clamped to the run); no-op for steady results."""
        if not self.transient:
            return
        t = float(np.clip(time_s, self.times[0], self.times[-1]))
        if t != self.time_s:
            self.time_s = t
            self.timeChanged.emit(t)

    def set_index(self, index: int) -> None:
        """Move to snapshot ``index``."""
        if self.transient:
            self.set_time(float(self.times[int(np.clip(index, 0, self.times.size - 1))]))


class TimeSlider(QWidget):
    """Snapshot slider bound to a :class:`TimeCursor` (hidden for steady results)."""

    def __init__(self, cursor: TimeCursor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.time_cursor = cursor
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Snapshot time")
        self.label = QLabel()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel("Time"))
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.label)
        self.slider.valueChanged.connect(cursor.set_index)
        cursor.resultChanged.connect(lambda _: self._reset())
        cursor.timeChanged.connect(lambda _: self._sync())
        self._reset()

    def _reset(self) -> None:
        self.setVisible(self.time_cursor.transient)
        if self.time_cursor.transient:
            self.slider.blockSignals(True)
            self.slider.setRange(0, self.time_cursor.times.size - 1)
            self.slider.blockSignals(False)
        self._sync()

    def _sync(self) -> None:
        if not self.time_cursor.transient:
            return
        self.slider.blockSignals(True)
        self.slider.setValue(self.time_cursor.index())
        self.slider.blockSignals(False)
        self.label.setText(f"t = {self.time_cursor.time_s:.4g} s")


class PandasModel(QAbstractTableModel):
    """Read-only table model over a DataFrame."""

    def __init__(self, frame: pd.DataFrame | None = None) -> None:
        super().__init__()
        self.frame = frame if frame is not None else pd.DataFrame()

    def set_frame(self, frame: pd.DataFrame) -> None:
        """Replace the data."""
        self.beginResetModel()
        self.frame = frame
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        """Number of rows."""
        return 0 if parent.isValid() else len(self.frame)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        """Number of columns."""
        return 0 if parent.isValid() else len(self.frame.columns)

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        """Cell text (floats to 6 significant digits)."""
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None
        value = self.frame.iat[index.row(), index.column()]
        if isinstance(value, float | np.floating):
            return f"{float(value):.{TABLE_DECIMALS}g}"
        return str(value)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        """Column names; 1-based row numbers."""
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return str(self.frame.columns[section])
        return str(section + 1)


class DataTab(QWidget):
    """Data Table tab: axial table (steady) or history / axial at the cursor time (transient)."""

    def __init__(self, cursor: TimeCursor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.time_cursor = cursor
        self.exports = ExportService()
        self.table_box = QComboBox()
        self.table_box.setAccessibleName("Table")
        self.model = PandasModel()
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.empty = QLabel("No results yet: set the parameters and press Run.")
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Table"))
        top.addWidget(self.table_box)
        top.addStretch(1)
        lay.addLayout(top)
        lay.addWidget(self.empty)
        lay.addWidget(self.view, 1)
        self.tables: dict[str, pd.DataFrame] = {}
        self.table_box.currentIndexChanged.connect(lambda *_: self._show())
        cursor.resultChanged.connect(lambda _: self.refresh())
        cursor.timeChanged.connect(lambda _: self.refresh())
        self.refresh()

    def refresh(self) -> None:
        """Rebuild the tables from the cursor's result and time."""
        result = self.time_cursor.result
        self.empty.setVisible(result is None)
        self.view.setVisible(result is not None)
        if result is None:
            self.tables = {}
            self.model.set_frame(pd.DataFrame())
            return
        self.tables = self.exports.tables(result, self.time_cursor.time_s)
        current = self.table_box.currentText()
        self.table_box.blockSignals(True)
        self.table_box.clear()
        for name in self.tables:
            label = (
                name
                if name != "axial" or not self.time_cursor.transient
                else f"axial at t = {self.time_cursor.time_s:.4g} s"
            )
            self.table_box.addItem(label, name)
        index = max(self.table_box.findText(current), 0)
        self.table_box.setCurrentIndex(index)
        self.table_box.blockSignals(False)
        self._show()

    def _show(self) -> None:
        name = self.table_box.currentData()
        if name in self.tables:
            self.model.set_frame(self.tables[name])


class ResultTab(Protocol):
    """What :class:`ResultsView` needs from a tab (they all follow the shared cursor)."""

    def refresh(self) -> None:
        """Rebuild from the shared cursor."""


class ResultsView(QTabWidget):
    """The result tabs, in order; each tab follows the shared :class:`TimeCursor`."""

    def __init__(self, cursor: TimeCursor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.time_cursor = cursor
        self.setDocumentMode(True)

    def add(self, widget: QWidget, title: str) -> QWidget:
        """Append a tab and return it."""
        self.addTab(widget, title)
        return widget

    def tab(self, title: str) -> QWidget:
        """The tab with ``title``.

        Raises:
            KeyError: If there is none.
        """
        for i in range(self.count()):
            widget = self.widget(i)
            if self.tabText(i) == title and widget is not None:
                return widget
        raise KeyError(title)
