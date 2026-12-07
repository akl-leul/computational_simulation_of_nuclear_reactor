"""Parameter panel: editors built from the service field table, with live validation.

Every edit is validated (debounced) with the real config models through
:func:`radtherm.services.parameters.validate`. Invalid fields are tinted, carry the message as a
tooltip, and the problems are listed under the editors; ``caseChanged`` then emits ``None`` so
the window can disable Run.

Owner: Leul A. Kassahun · Geleta S. Jarso · Imran N. Abajebal (ranges and units).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QToolBox,
    QVBoxLayout,
    QWidget,
)

from radtherm.services.parameters import (
    GROUPS,
    SCENARIO_KINDS,
    SPECS,
    FieldError,
    FieldSpec,
    ValidationOutcome,
    case_values,
    spec_key,
    validate,
)
from radtherm.services.types import RadthermCase

__all__ = ["INVALID_STYLE", "VALIDATION_DELAY_MS", "ParameterPanel"]

VALIDATION_DELAY_MS = 150
INVALID_STYLE = "background-color: #F8D7DA;"
ADVISORY_STYLE = "color: #8A5300; background-color: #FFF3CD; padding: 4px;"
_TRANSIENT_ONLY = ("numerics.time_step_s", "numerics.end_time_s", "numerics.output_interval_s")


class _Editor:
    """One field's widget(s): a spin box / combo, plus a checkbox for optional fields."""

    def __init__(self, spec: FieldSpec) -> None:
        self.spec = spec
        self.check: QCheckBox | None = None
        self.widget: QWidget
        if spec.kind == "choice":
            combo = QComboBox()
            for value, label in spec.choices:
                combo.addItem(label, value)
            self.input: QWidget = combo
        elif spec.kind == "int":
            box = QSpinBox()
            box.setRange(int(spec.minimum), int(spec.maximum))
            self.input = box
        else:
            dbox = QDoubleSpinBox()
            dbox.setDecimals(spec.decimals)
            dbox.setRange(spec.minimum, spec.maximum)
            dbox.setSingleStep(spec.step)
            if spec.unit:
                dbox.setSuffix(f" {spec.unit}")
            self.input = dbox
        self.input.setObjectName(spec_key(spec))
        self.input.setAccessibleName(spec.label)
        if spec.optional:
            self.check = QCheckBox("set")
            self.check.toggled.connect(self.input.setEnabled)
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(self.check)
            lay.addWidget(self.input, 1)
            self.widget = row
        else:
            self.widget = self.input

    def connect(self, slot: Any) -> None:
        if isinstance(self.input, QComboBox):
            self.input.currentIndexChanged.connect(slot)
        else:
            self.input.valueChanged.connect(slot)  # type: ignore[attr-defined]
        if self.check is not None:
            self.check.toggled.connect(slot)

    def value(self) -> Any:
        if self.check is not None and not self.check.isChecked():
            return None
        if isinstance(self.input, QComboBox):
            return self.input.currentData()
        return self.input.value()  # type: ignore[attr-defined]

    def set_value(self, value: Any) -> None:
        if self.check is not None:
            self.check.setChecked(value is not None)
            self.input.setEnabled(value is not None)
        if value is None:
            return
        if isinstance(self.input, QComboBox):
            self.input.setCurrentIndex(max(self.input.findData(value), 0))
        elif isinstance(self.input, QSpinBox):
            self.input.setValue(int(value))
        elif isinstance(self.input, QDoubleSpinBox):
            self.input.setValue(float(value))

    def mark(self, message: str | None) -> None:
        self.input.setStyleSheet(INVALID_STYLE if message else "")
        self.input.setToolTip(message or "")


class ParameterPanel(QWidget):
    """Grouped case editors.

    Signals:
        caseChanged(object): The validated case, or ``None`` while the values are invalid.
    """

    caseChanged = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.base: RadthermCase | None = None
        self.outcome: ValidationOutcome | None = None
        self.editors: dict[str, _Editor] = {}
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(VALIDATION_DELAY_MS)
        self._timer.timeout.connect(self.validate_now)

        self.toolbox = QToolBox()
        self.scenario_pages = QStackedWidget()
        self._build()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("validationStatus")
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.toolbox)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.status)
        self.advisory = QLabel()
        self.advisory.setWordWrap(True)
        self.advisory.setObjectName("advisory")
        self.advisory.setStyleSheet(ADVISORY_STYLE)
        self.advisory.setAccessibleName("Input-range warnings")
        self.advisory.setVisible(False)
        layout.addWidget(self.advisory)

    # -- building -----------------------------------------------------------------------------
    def _build(self) -> None:
        forms: dict[str, QFormLayout] = {}
        for group in GROUPS:
            page = QWidget()
            forms[group] = QFormLayout(page)
            self.toolbox.addItem(page, group)
        scenario_forms: dict[str, QFormLayout] = {}
        for kind in SCENARIO_KINDS:
            page = QWidget()
            scenario_forms[kind] = QFormLayout(page)
            self.scenario_pages.addWidget(page)
        scenario_forms["none"].addRow(
            QLabel("Steady state only: choose a scenario to run a transient.")
        )
        for s in SPECS:
            editor = _Editor(s)
            key = spec_key(s)
            self.editors[key] = editor
            editor.connect(self._edited)
            # float editors show the unit as a suffix; others get it in the label
            label = f"{s.label} ({s.unit})" if s.unit and s.kind != "float" else s.label
            if s.scenario is not None:
                scenario_forms[s.scenario].addRow(label, editor.widget)
            else:
                forms[s.group].addRow(label, editor.widget)
        forms[GROUPS[-1]].addRow(self.scenario_pages)
        self.editors["scenario.kind"].connect(self._scenario_changed)

    # -- public API ---------------------------------------------------------------------------
    def set_case(self, case: RadthermCase) -> None:
        """Fill every editor from ``case`` (it also becomes the base for non-editable parts)."""
        self.base = case
        self._loading = True
        try:
            for key, value in case_values(case).items():
                self.editors[key].set_value(value)
        finally:
            self._loading = False
        self._scenario_changed()
        self.validate_now()

    def values(self) -> dict[str, Any]:
        """Display values of every editor, keyed by spec key."""
        return {key: editor.value() for key, editor in self.editors.items()}

    def set_value(self, key: str, value: Any) -> None:
        """Set one editor (as if the user typed it)."""
        self.editors[key].set_value(value)

    @property
    def case(self) -> RadthermCase | None:
        """The validated case, or ``None`` while invalid (or before :meth:`set_case`)."""
        return self.outcome.case if self.outcome is not None else None

    @property
    def errors(self) -> tuple[FieldError, ...]:
        """Current problems (empty when valid)."""
        return self.outcome.errors if self.outcome is not None else ()

    def set_transient_fields_enabled(self, on: bool) -> None:
        """Δt, end time and output interval only matter in transient mode."""
        for key in _TRANSIENT_ONLY:
            self.editors[key].widget.setEnabled(on)

    def validate_now(self) -> None:
        """Validate immediately and emit ``caseChanged``."""
        self._timer.stop()
        if self.base is None:
            return
        self.outcome = validate(self.values(), self.base)
        messages: dict[str, str] = {}
        for err in self.outcome.errors:
            messages[err.key] = (
                f"{messages[err.key]}\n{err.message}" if err.key in messages else err.message
            )
        for key, editor in self.editors.items():
            editor.mark(messages.get(key))
        if self.outcome.ok:
            self.status.setText("")
        else:
            lines = sorted({e.message for e in self.outcome.errors})
            self.status.setText("Invalid input:\n" + "\n".join(f"• {m}" for m in lines))
        self.status.setStyleSheet("" if self.outcome.ok else "color: #A61B29;")
        advisories = self.outcome.advisories
        self.advisory.setText(
            "Warning (the case can still run):\n" + "\n".join(f"• {a}" for a in advisories)
            if advisories
            else ""
        )
        self.advisory.setVisible(bool(advisories))
        self.caseChanged.emit(self.outcome.case)

    @property
    def advisories(self) -> tuple[str, ...]:
        """Input-range warnings of the current values (the case may still be valid)."""
        return self.outcome.advisories if self.outcome is not None else ()

    # -- slots --------------------------------------------------------------------------------
    def _edited(self, *_: Any) -> None:
        if not self._loading:
            self._timer.start()

    def _scenario_changed(self, *_: Any) -> None:
        kind = self.editors["scenario.kind"].value()
        self.scenario_pages.setCurrentIndex(SCENARIO_KINDS.index(kind))
