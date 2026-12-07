"""2D Plots tab: the Phase 08 figures embedded with the matplotlib navigation toolbar.

Owner: Siyam S. Buzuneh · Leul A. Kassahun.
"""

from __future__ import annotations

from matplotlib.figure import Figure
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.mpl_qt import (
    FigureCanvasQTAgg,
    NavigationToolbar2QT,
    make_canvas,
    make_toolbar,
    redraw,
)
from radtherm.interface.results_view import TimeCursor, TimeSlider
from radtherm.services.figures import PLOTS, available_plots, make_figure
from radtherm.visualization.style import TemperatureUnit

__all__ = ["FigureView", "PlotsTab"]

Z_DECIMALS = 3


class FigureView(QWidget):
    """A matplotlib Figure on a Qt canvas with the standard toolbar (zoom, pan, save)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.figure: Figure | None = None
        self.canvas: FigureCanvasQTAgg | None = None
        self.toolbar: NavigationToolbar2QT | None = None
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)

    def set_figure(self, figure: Figure | None) -> None:
        """Show ``figure`` (replacing the previous canvas and toolbar)."""
        for widget in (self.toolbar, self.canvas):
            if widget is not None:
                self.box.removeWidget(widget)
                widget.deleteLater()
        self.canvas = self.toolbar = None
        self.figure = figure
        if figure is None:
            return
        self.canvas = make_canvas(figure)
        self.toolbar = make_toolbar(self.canvas, self)
        self.box.addWidget(self.toolbar)
        self.box.addWidget(self.canvas, 1)
        redraw(self.canvas)


class PlotsTab(QWidget):
    """Plot selector, z picker (radial profile) and time slider (transients)."""

    def __init__(self, cursor: TimeCursor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.time_cursor = cursor
        self.unit = TemperatureUnit.CELSIUS
        self.plot_box = QComboBox()
        self.plot_box.setAccessibleName("Plot")
        self.z_box = QDoubleSpinBox()
        self.z_box.setDecimals(Z_DECIMALS)
        self.z_box.setSuffix(" m")
        self.z_box.setSingleStep(0.05)
        self.z_label = QLabel("z")
        self.view = FigureView()
        self.empty = QLabel("No results yet: set the parameters and press Run.")
        top = QHBoxLayout()
        top.addWidget(QLabel("Plot"))
        top.addWidget(self.plot_box, 1)
        top.addWidget(self.z_label)
        top.addWidget(self.z_box)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(TimeSlider(cursor))
        lay.addWidget(self.empty)
        lay.addWidget(self.view, 1)
        self.plot_box.currentIndexChanged.connect(lambda *_: self.redraw())
        self.z_box.editingFinished.connect(self.redraw)
        cursor.resultChanged.connect(lambda _: self.refresh())
        cursor.timeChanged.connect(lambda _: self._time_changed())
        self.refresh()

    @property
    def key(self) -> str | None:
        """Selected plot key."""
        data = self.plot_box.currentData()
        return None if data is None else str(data)

    def select(self, key: str) -> None:
        """Select a plot by key."""
        self.plot_box.setCurrentIndex(self.plot_box.findData(key))

    def refresh(self) -> None:
        """Rebuild the selector for the cursor's result and redraw."""
        result = self.time_cursor.result
        self.empty.setVisible(result is None)
        current = self.key
        self.plot_box.blockSignals(True)
        self.plot_box.clear()
        if result is not None:
            for kind in available_plots(result):
                self.plot_box.addItem(kind.title, kind.key)
            length = result.case.geometry.heated_length_m
            self.z_box.setRange(0.0, length)
            if self.z_box.value() == 0.0 or self.z_box.value() > length:
                self.z_box.setValue(round(length / 2, Z_DECIMALS))
            index = self.plot_box.findData(current) if current else -1
            self.plot_box.setCurrentIndex(max(index, 0))
        self.plot_box.blockSignals(False)
        self.redraw()

    def redraw(self) -> None:
        """Rebuild the selected figure."""
        result = self.time_cursor.result
        key = self.key
        kind = next((p for p in PLOTS if p.key == key), None)
        self.z_box.setVisible(bool(kind and kind.uses_z))
        self.z_label.setVisible(bool(kind and kind.uses_z))
        if result is None or key is None:
            self.view.set_figure(None)
            return
        figure = make_figure(
            key,
            result,
            z_m=self.z_box.value() if kind and kind.uses_z else None,
            time_s=self.time_cursor.time_s,
            unit=self.unit,
        )
        self.view.set_figure(figure)

    def _time_changed(self) -> None:
        kind = next((p for p in PLOTS if p.key == self.key), None)
        if kind is not None and kind.uses_time:
            self.redraw()
