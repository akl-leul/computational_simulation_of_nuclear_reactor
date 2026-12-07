"""Summary tab (the dashboard): animated 2D flow schematic, metric cards, correlations, warnings.

The cards are built by :func:`metric_cards` (a pure function of the result) from
``ResultSummary`` and the result itself, so every number on the dashboard is a computed value.

Owner: Leul A. Kassahun · Siyam S. Buzuneh (schematic).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.mpl_qt import FigureCanvasQTAgg, make_canvas, redraw
from radtherm.interface.results_view import TimeCursor, TimeSlider
from radtherm.services.types import Result, SteadyResult, TransientResult
from radtherm.visualization.flow.schematic_2d import FlowSchematic
from radtherm.visualization.style import TemperatureUnit

__all__ = ["SCHEMATIC_FPS", "MetricCard", "SummaryTab", "metric_cards"]

SCHEMATIC_FPS = 30
SCHEMATIC_MIN_WIDTH_PX = 380
"""Wide enough for the inlet / outlet / pump labels beside the channel."""
CARD_COLUMNS = 3
_WARN_COLOUR = "#A61B29"


@dataclass(frozen=True)
class MetricCard:
    """One dashboard card."""

    title: str
    value: str
    detail: str = ""


def metric_cards(
    result: Result,
    *,
    unit: TemperatureUnit = TemperatureUnit.CELSIUS,
    runtime_s: float | None = None,
) -> list[MetricCard]:
    """Dashboard cards for ``result`` (values from ``ResultSummary`` and the result)."""
    s = result.summary
    sym = unit.value

    def t(kelvin: float) -> str:
        return f"{float(unit.convert(kelvin)):.1f} {sym}"

    cards = [
        MetricCard("Max fuel temperature", t(s.max_fuel_temperature_K), "centreline"),
        MetricCard("Average fuel temperature", t(s.avg_fuel_temperature_K)),
        MetricCard("Max cladding temperature", t(s.max_clad_temperature_K)),
        MetricCard(
            "Coolant outlet",
            t(s.outlet_temperature_K),
            f"inlet {t(s.inlet_temperature_K)}, ΔT = "
            f"{s.outlet_temperature_K - s.inlet_temperature_K:.2f} K",
        ),
        MetricCard("Thermal power", f"{s.power_W / 1e3:.2f} kW"),
        MetricCard("Mass flow", f"{s.mass_flow_kg_s:.4f} kg/s"),
        MetricCard(
            "Reynolds number",
            f"{s.reynolds_avg:,.0f}",
            f"inlet {s.reynolds_inlet:,.0f}, outlet {s.reynolds_outlet:,.0f}",
        ),
        MetricCard("Pressure drop", f"{s.pressure_drop_total_Pa / 1e3:.2f} kPa"),
        MetricCard(
            "Energy-balance error",
            f"{s.energy_balance_rel_error:.2e}",
            "relative (numerical verification)",
        ),
    ]
    if isinstance(result, SteadyResult):
        conv = result.convergence
        state = "converged" if conv.converged else "NOT converged"
        cards.append(MetricCard("Picard iterations", str(conv.iterations), state))
    elif isinstance(result, TransientResult):
        end = float(result.times_s[-1])
        state = "completed" if result.completed else f"cancelled at t = {end:.4g} s"
        cards.append(MetricCard("Time steps", str(result.n_steps), state))
    cards.append(
        MetricCard(
            "Run ID",
            s.run_id,
            "" if runtime_s is None else f"runtime {runtime_s:.2f} s",
        )
    )
    return cards


class _Card(QFrame):
    def __init__(self, card: MetricCard) -> None:
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setObjectName("metricCard")
        lay = QVBoxLayout(self)
        self.title = QLabel(card.title)
        self.title.setObjectName("cardTitle")
        self.value = QLabel(card.value)
        self.value.setObjectName("cardValue")
        self.detail = QLabel(card.detail)
        self.detail.setObjectName("cardDetail")
        self.detail.setWordWrap(True)
        for w in (self.title, self.value, self.detail):
            lay.addWidget(w)


class SummaryTab(QWidget):
    """Dashboard: schematic (left), cards (right), correlations and warnings (below)."""

    def __init__(self, cursor: TimeCursor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.time_cursor = cursor
        self.unit = TemperatureUnit.CELSIUS
        self.runtime_s: float | None = None
        self.schematic: FlowSchematic | None = None
        self.canvas: FigureCanvasQTAgg | None = None
        self.cards: list[MetricCard] = []
        self.phase = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(round(1000 / SCHEMATIC_FPS))
        self.timer.timeout.connect(self._tick)

        self.empty = QLabel("No results yet: set the parameters and press Run.")
        self.schematic_box = QVBoxLayout()
        self.card_grid = QGridLayout()
        self.correlations = QListWidget()
        self.correlations.setAccessibleName("Correlations used")
        self.warnings = QListWidget()
        self.warnings.setAccessibleName("Warnings")
        right = QVBoxLayout()
        right.addLayout(self.card_grid)
        lists = QHBoxLayout()
        for title, widget in (("Correlations", self.correlations), ("Warnings", self.warnings)):
            col = QVBoxLayout()
            col.addWidget(QLabel(title))
            col.addWidget(widget)
            lists.addLayout(col)
        right.addLayout(lists, 1)
        body = QHBoxLayout()
        body.addLayout(self.schematic_box, 2)
        body.addLayout(right, 5)
        lay = QVBoxLayout(self)
        lay.addWidget(self.empty)
        lay.addWidget(TimeSlider(cursor))
        lay.addLayout(body, 1)
        cursor.resultChanged.connect(lambda _: self.refresh())
        cursor.timeChanged.connect(self._time_changed)
        self.refresh()

    def set_runtime(self, runtime_s: float | None) -> None:
        """Run time shown on the Run ID card."""
        self.runtime_s = runtime_s

    def refresh(self) -> None:
        """Rebuild for the cursor's result."""
        result = self.time_cursor.result
        self.empty.setVisible(result is None)
        while self.card_grid.count():
            item = self.card_grid.takeAt(0)
            if item is not None and item.widget() is not None:
                item.widget().deleteLater()  # type: ignore[union-attr]
        self.correlations.clear()
        self.warnings.clear()
        if self.canvas is not None:
            self.schematic_box.removeWidget(self.canvas)
            self.canvas.deleteLater()
            self.canvas = None
        self.schematic = None
        self.timer.stop()
        if result is None:
            self.cards = []
            return
        self.cards = metric_cards(result, unit=self.unit, runtime_s=self.runtime_s)
        for k, card in enumerate(self.cards):
            self.card_grid.addWidget(_Card(card), k // CARD_COLUMNS, k % CARD_COLUMNS)
        for line in result.summary.correlations:
            self.correlations.addItem(line)
        for line in result.summary.warnings:
            entry = QListWidgetItem(line)
            entry.setForeground(QBrush(QColor(_WARN_COLOUR)))
            self.warnings.addItem(entry)
        if not result.summary.warnings:
            self.warnings.addItem("none")
        self.schematic = FlowSchematic(
            result, unit=self.unit, time_s=self.time_cursor.time_s or 0.0
        )
        self.canvas = make_canvas(self.schematic.figure)
        self.canvas.setMinimumWidth(SCHEMATIC_MIN_WIDTH_PX)
        self.schematic_box.addWidget(self.canvas)
        self.timer.start()

    def _time_changed(self, time_s: float) -> None:
        if self.schematic is not None:
            self.schematic.set_time(time_s)
            if self.canvas is not None:
                redraw(self.canvas)

    def _tick(self) -> None:
        if self.schematic is None or self.canvas is None or not self.isVisible():
            return
        self.phase += 1.0 / SCHEMATIC_FPS
        self.schematic.draw_frame(self.phase)
        redraw(self.canvas)
