"""Plant trends (M9): power, temperatures, reactivity and core flow against plant time.

Reads the runtime's trend ring buffer (1 Hz, at least an hour). Display units: % for power,
°C for temperatures, pcm and kg/s.
"""

from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from radtherm.services.plant_controls import TrendSample
from radtherm.utils.units import kelvin_to_celsius

AXIS_WIDTH_PX = 56
"""Width of the value axis, so every plot keeps its tick labels."""

PLOT_HEIGHT_PX = 130
"""Height of each plot."""

SERIES: dict[str, tuple[tuple[str, str, str], ...]] = {
    # plot: ((sample attribute, legend, colour), …)
    "Power (%)": (
        ("power_fraction", "thermal", "#d0312d"),
        ("fission_fraction", "fission", "#4a90d9"),
        ("decay_heat_fraction", "decay heat", "#e8a317"),
    ),
    "Temperature (°C)": (
        ("core_outlet_K", "core outlet", "#d0312d"),
        ("average_coolant_K", "T_avg", "#e8a317"),
        ("core_inlet_K", "core inlet", "#4a90d9"),
    ),
    "Reactivity (pcm)": (("reactivity_pcm", "total", "#7b5ea7"),),
    "Core flow (kg/s)": (("core_flow_kg_s", "core flow", "#2a9d8f"),),
}
"""What each plot shows."""


def _convert(attr: str, values: list[float]) -> list[float]:
    if attr.endswith("_fraction"):
        return [100.0 * v for v in values]
    if attr.endswith("_K"):
        return [kelvin_to_celsius(v) for v in values]
    return values


class PlantTrends(QWidget):
    """Stacked trend plots sharing the time axis."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 0, 0)
        # the stacked plots scroll inside the page, so they never force the tab's height
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidget(inner)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll_area)
        self.plots: dict[str, pg.PlotWidget] = {}
        self.curves: dict[str, pg.PlotDataItem] = {}
        first: pg.PlotWidget | None = None
        for title, series in SERIES.items():
            plot = pg.PlotWidget(title=title)
            plot.setMinimumHeight(PLOT_HEIGHT_PX)
            plot.showGrid(x=True, y=True, alpha=0.25)
            plot.addLegend(offset=(5, 5))
            plot.setLabel("bottom", "plant time", units="s")
            plot.getAxis("left").setWidth(AXIS_WIDTH_PX)  # room for "-5000" or "18000"
            if first is None:
                first = plot
            else:
                plot.setXLink(first)
            for attr, name, colour in series:
                self.curves[attr] = plot.plot([], [], name=name, pen=pg.mkPen(colour, width=1.6))
            self.plots[title] = plot
            lay.addWidget(plot)
        self.samples = 0

    def set_samples(self, samples: list[TrendSample]) -> None:
        """Redraw from the trend buffer (oldest first)."""
        self.samples = len(samples)
        t = [s.time_s for s in samples]
        for attr, curve in self.curves.items():
            curve.setData(t, _convert(attr, [getattr(s, attr) for s in samples]))

    def series(self, attr: str) -> tuple[list[float], list[float]]:
        """Plotted (time, value) of one series, in display units (tests)."""
        x, y = self.curves[attr].getData()
        if x is None or y is None:
            return [], []
        return [float(v) for v in x], [float(v) for v in y]
