"""Info card of the picked plant part (M8): text, live values, sparklines and actions.

Values arrive in SI from the service; this widget converts them for display (K → °C, Pa → MPa,
W → MW). A value the plant model does not compute carries an "illustrative" badge.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from radtherm.services.plant_service import CardValue, InfoCard

ILLUSTRATIVE_BADGE = "illustrative"
"""Badge text for values that are visual only."""

_SCALE: dict[str, tuple[str, float, float]] = {
    # SI unit: (display unit, factor, offset) → display = value × factor + offset
    "K": ("°C", 1.0, -273.15),
    "Pa": ("MPa", 1e-6, 0.0),
    "W": ("MW", 1e-6, 0.0),
    "kg/s": ("kg/s", 1.0, 0.0),
    "pcm": ("pcm", 1.0, 0.0),
    "": ("", 1.0, 0.0),
}


def display_value(v: CardValue) -> str:
    """A value as shown on the card (flags as on/off, fractions as %)."""
    if isinstance(v.value, bool):
        return "yes" if v.value else "no"
    if v.unit == "":
        return f"{100.0 * v.value:.1f} %"
    unit, factor, offset = _SCALE.get(v.unit, (v.unit, 1.0, 0.0))
    shown = v.value * factor + offset
    return f"{shown:,.1f} {unit}" if abs(shown) >= 10 else f"{shown:.3g} {unit}"


class Sparkline(QWidget):
    """A tiny line chart of recent values (no axes)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.values: tuple[float, ...] = ()
        self.setFixedSize(72, 18)

    def set_values(self, values: tuple[float, ...]) -> None:
        """Show these values, oldest first."""
        self.values = values
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw the line (needs two points)."""
        if len(self.values) < 2:
            return
        lo, hi = min(self.values), max(self.values)
        span = hi - lo or 1.0
        w, h = self.width() - 2, self.height() - 2
        n = len(self.values) - 1
        poly = QPolygonF(
            [
                QPointF(1 + w * i / n, 1 + h * (1.0 - (v - lo) / span))
                for i, v in enumerate(self.values)
            ]
        )
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#4a90d9"), 1.4))
        p.drawPolyline(poly)
        p.end()


class InfoCardPanel(QFrame):
    """The card of one picked part.

    Signals:
        focusRequested(str): Frame the part in the 3D view.
        cutawayToggled(str, bool): Show the part cut open (or whole).
        showInMimic(str): Highlight the part on the mimic diagram (M9).
        closed(): The card was closed.
    """

    focusRequested = Signal(str)
    cutawayToggled = Signal(str, bool)
    showInMimic = Signal(str)
    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.key: str | None = None
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: bold;")
        self.badge = QLabel(ILLUSTRATIVE_BADGE)
        self.badge.setStyleSheet(
            "background: #d9a441; color: black; border-radius: 3px; padding: 0 4px;"
        )
        self.badge.setToolTip(
            "Marked values are visual only: the plant model does not compute them."
        )
        close = QPushButton("×")
        close.setFlat(True)
        close.setFixedWidth(22)
        close.clicked.connect(self.close_card)
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(self.badge)
        head.addWidget(close)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.grid = QGridLayout()
        self.rows: dict[str, tuple[QLabel, QLabel, Sparkline]] = {}
        self.focus_button = QPushButton("Focus")
        self.cutaway_button = QPushButton("Cutaway")
        self.cutaway_button.setCheckable(True)
        self.mimic_button = QPushButton("Show in mimic")
        self.mimic_button.setEnabled(False)
        self.mimic_button.setToolTip("The mimic diagram arrives with the operator console.")
        self.focus_button.clicked.connect(self._focus)
        self.cutaway_button.toggled.connect(self._cut)
        self.mimic_button.clicked.connect(self._mimic)
        actions = QHBoxLayout()
        for b in (self.focus_button, self.cutaway_button, self.mimic_button):
            actions.addWidget(b)
        lay = QVBoxLayout(self)
        lay.addLayout(head)
        lay.addWidget(self.text)
        lay.addLayout(self.grid)
        lay.addLayout(actions)
        self.hide()

    def _focus(self) -> None:
        if self.key is not None:
            self.focusRequested.emit(self.key)

    def _cut(self, on: bool) -> None:
        if self.key is not None:
            self.cutawayToggled.emit(self.key, on)

    def _mimic(self) -> None:
        if self.key is not None:
            self.showInMimic.emit(self.key)

    def show_card(self, card: InfoCard, *, can_cut: bool, cut: bool = False) -> None:
        """Show a new card (rebuilds the value rows)."""
        self.key = card.key
        self.title.setText(card.title)
        self.text.setText(card.text)
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.rows = {}
        for r, v in enumerate(card.values):
            label = QLabel(v.label + (" *" if v.illustrative else ""))
            value = QLabel()
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            spark = Sparkline()
            self.grid.addWidget(label, r, 0)
            self.grid.addWidget(value, r, 1)
            self.grid.addWidget(spark, r, 2)
            self.rows[v.key] = (label, value, spark)
        self.cutaway_button.blockSignals(True)
        self.cutaway_button.setChecked(cut)
        self.cutaway_button.blockSignals(False)
        self.cutaway_button.setEnabled(can_cut)
        self.refresh(card)
        self.show()

    def refresh(self, card: InfoCard, history: dict[str, tuple[float, ...]] | None = None) -> None:
        """Update the live values (and sparklines) of the card shown."""
        if card.key != self.key:
            return
        self.badge.setVisible(card.illustrative)
        for v in card.values:
            row = self.rows.get(v.key)
            if row is None:
                continue
            row[1].setText(display_value(v))
            if history is not None:
                row[2].set_values(history.get(v.key, ()))

    def value_text(self, key: str) -> str:
        """The text shown for a value key (tests)."""
        return self.rows[key][1].text()

    def close_card(self) -> None:
        """Hide the card."""
        self.key = None
        self.hide()
        self.closed.emit()
