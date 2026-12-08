"""Mimic diagram (M9): a live one-line schematic of the plant.

Primary loop (vessel → hot leg → steam generator → pump → cold leg), the pressurizer, the steam
line to the turbine-generator, condenser and feedwater. Pipes are coloured by temperature, the
pumps and turbine by running state, and the parts carry their key live values. The part keys
are the 3D pickable keys, so a card's "Show in mimic" highlights the same part here, and a
click on a part asks the 3D view to select it.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from radtherm.services.plant_controls import PlantState
from radtherm.utils.units import kelvin_to_celsius

COLD_C, HOT_C = 280.0, 330.0
"""Pipe colour range (°C): blue at COLD_C, red at HOT_C."""

HIGHLIGHT = QColor("#f2c94c")
RUNNING = QColor("#2a9d8f")
STOPPED = QColor("#8a9199")
TRIPPED = QColor("#d0312d")
BODY = QColor("#3a4148")
TEXT = QColor("#e6e6e6")
STEAM = QColor("#b8c4cc")

LABEL_OVERHANG = 30.0
"""Labels may run this far past a narrow symbol's sides (drawing units)."""

DESIGN_W, DESIGN_H = 760.0, 360.0
"""Drawing coordinates; the widget scales them to its size."""


@dataclass(frozen=True)
class _Part:
    key: str
    rect: QRectF
    label: str


PARTS = (
    _Part("vessel", QRectF(40, 120, 90, 170), "Reactor"),
    _Part("pressurizer", QRectF(170, 30, 50, 90), "Pressurizer"),
    _Part("sg1", QRectF(300, 60, 80, 200), "Steam generators"),
    _Part("rcp1", QRectF(200, 270, 60, 50), "RCPs"),
    _Part("turbine", QRectF(470, 60, 140, 70), "Turbine-generator"),
    _Part("condenser1", QRectF(480, 200, 120, 60), "Condenser"),
    _Part("fw_pump1", QRectF(420, 285, 60, 45), "Feed pumps"),
    _Part("transformer", QRectF(650, 70, 80, 50), "Grid"),
)
"""Mimic parts (one symbol stands for all loops / shells of its kind)."""

ALIASES = {
    **{f"sg{k}": "sg1" for k in range(1, 9)},
    **{f"rcp{k}": "rcp1" for k in range(1, 9)},
    **{f"loop{k}_piping": "vessel" for k in range(1, 9)},
    "condenser2": "condenser1",
    "fw_pump2": "fw_pump1",
    "cooling_tower1": "condenser1",
    "cooling_tower2": "condenser1",
    "turbine_hall": "turbine",
    "containment": "vessel",
}
"""3D keys that map onto a shared mimic symbol."""


def temperature_colour(temp_K: float) -> QColor:
    """Blue (cold) → red (hot) pipe colour."""
    t = (kelvin_to_celsius(temp_K) - COLD_C) / (HOT_C - COLD_C)
    t = min(max(t, 0.0), 1.0)
    return QColor.fromRgbF(0.2 + 0.75 * t, 0.35 * (1.0 - t) + 0.2, 0.9 * (1.0 - t) + 0.1)


def mimic_key(key: str) -> str | None:
    """The mimic symbol of a 3D key, or None if the mimic does not show it."""
    key = ALIASES.get(key, key)
    return key if any(p.key == key for p in PARTS) else None


class MimicDiagram(QWidget):
    """The live schematic.

    Signals:
        partClicked(str): A symbol was clicked (its pickable key).
    """

    partClicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state: PlantState | None = None
        self.highlighted: str | None = None
        self.setMinimumSize(380, 180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_state(self, state: PlantState) -> None:
        """Show a plant snapshot."""
        self.state = state
        self.update()

    def highlight(self, key: str | None) -> str | None:
        """Highlight the symbol of a 3D key (None clears); returns the symbol key shown."""
        self.highlighted = mimic_key(key) if key is not None else None
        self.update()
        return self.highlighted

    def labels(self) -> dict[str, str]:
        """Value text of each symbol (also used by tests)."""
        s = self.state
        if s is None:
            return {}
        sec, rcs, pzr = s.secondary, s.rcs, s.pressurizer
        running = sum(rcs.pump_running)
        return {
            "vessel": f"{100.0 * s.power_fraction:.1f} %"
            + (f"\nTRIP: {s.trip_cause}" if s.tripped else ""),
            "pressurizer": f"{pzr.pressure_Pa / 1e6:.2f} MPa\n{100.0 * pzr.level_fraction:.0f} %",
            "sg1": f"{sum(sec.steam_pressure_Pa) / len(sec.steam_pressure_Pa) / 1e6:.2f} MPa",
            "rcp1": f"{running}/{len(rcs.pump_running)} running",
            "turbine": f"{100.0 * sec.turbine_speed:.0f} % speed"
            + ("\nTRIPPED" if sec.turbine_tripped else ""),
            "condenser1": f"{sec.condenser_W / 1e6:.0f} MW",
            "fw_pump1": f"{sum(sec.feed_flow_kg_s):.0f} kg/s",
            "transformer": f"{sec.electric_W / 1e6:.0f} MWe",
        }

    # -- painting ---------------------------------------------------------------------------
    def _scale(self) -> float:
        return min(self.width() / DESIGN_W, self.height() / DESIGN_H)

    def part_at(self, x: float, y: float) -> str | None:
        """Symbol key under a widget point."""
        k = self._scale()
        p = QPointF(x / k, y / k)
        for part in PARTS:
            if part.rect.contains(p):
                return part.key
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Clicking a symbol selects that part."""
        key = self.part_at(event.position().x(), event.position().y())
        if key is not None:
            self.partClicked.emit(key)
        super().mousePressEvent(event)

    def _colour(self, key: str) -> QColor:
        s = self.state
        if s is None:
            return BODY
        if key == "rcp1":
            return RUNNING if any(s.rcs.pump_running) else STOPPED
        if key == "turbine":
            return TRIPPED if s.secondary.turbine_tripped else RUNNING
        if key == "vessel" and s.tripped:
            return TRIPPED
        return BODY

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw pipes, symbols, values and the highlight."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self._scale()
        p.scale(k, k)
        s = self.state
        hot = temperature_colour(s.rcs.hot_leg_K[0]) if s else STOPPED
        cold = temperature_colour(s.rcs.cold_leg_K[0]) if s else STOPPED
        pipes = (
            (hot, ((130, 150), (340, 150), (340, 60))),  # hot leg to the SG inlet
            (cold, ((340, 260), (340, 295), (260, 295))),  # SG outlet to the pump
            (cold, ((200, 295), (85, 295), (85, 290))),  # pump to the vessel
            (hot, ((195, 120), (195, 150))),  # surge line
            (STEAM, ((380, 80), (470, 80))),  # steam line
            (STEAM, ((540, 130), (540, 200))),  # exhaust to the condenser
            (STEAM, ((540, 260), (540, 307), (480, 307))),  # condensate
            (cold, ((420, 307), (400, 307), (400, 240), (380, 240))),  # feedwater
            (TEXT, ((610, 95), (650, 95))),  # generator to the grid
        )
        for colour, pts in pipes:
            pen = QPen(colour, 6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            for a, b in itertools.pairwise(pts):
                p.drawLine(QPointF(*a), QPointF(*b))
        labels = self.labels()
        small = QFont(self.font())
        small.setPointSizeF(8.0)
        for part in PARTS:
            lit = part.key == self.highlighted
            p.setPen(QPen(HIGHLIGHT if lit else TEXT, 3 if lit else 1))
            p.setBrush(self._colour(part.key))
            p.drawRoundedRect(part.rect, 6, 6)
            p.setPen(TEXT)
            p.setFont(small)
            text = part.label + ("\n" + labels[part.key] if part.key in labels else "")
            area = part.rect.adjusted(-LABEL_OVERHANG, 3, LABEL_OVERHANG, -3)
            p.drawText(area, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)
        p.end()
