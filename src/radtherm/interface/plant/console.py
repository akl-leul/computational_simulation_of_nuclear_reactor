"""Operator console (M9): the plant's controls as command objects.

Every control sends a command to the running plant through ``submit``. Commands that the model
marks ``needs_confirmation`` (reactor trip, turbine trip, RCP stop, trip reset) ask first,
through ``confirm``, so tests can answer without a dialog.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from radtherm.services.plant_controls import TIME_SCALES as TIME_SCALES
from radtherm.services.plant_controls import (
    Command,
    LatchTurbine,
    MoveRodBank,
    Pause,
    PlantState,
    ReactorTrip,
    ResetReactorTrip,
    Resume,
    SetLoadSetpoint,
    SetPressureControl,
    SetRodControl,
    SetTimeScale,
    StartRCP,
    StopRCP,
    TurbineTrip,
)

SLIDER_STEPS = 1000
"""Resolution of the rod and load sliders."""


def ask(parent: QWidget, command: Command) -> bool:
    """Default confirmation: a Yes / No dialog naming the command."""
    answer = QMessageBox.question(
        parent,
        "Confirm",
        f"{command.describe()}: are you sure?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return answer == QMessageBox.StandardButton.Yes


class OperatorConsole(QWidget):
    """Rods, load, pumps, trips and time control.

    Args:
        submit: Sends a command to the running plant.
        bank_names: Rod-bank names in config order.
        loops: Number of loops (one RCP each).
        confirm: Asks before a ``needs_confirmation`` command (default: a dialog).
    """

    def __init__(
        self,
        submit: Callable[[Command], None],
        bank_names: tuple[str, ...],
        loops: int,
        *,
        confirm: Callable[[Command], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._submit = submit
        self.confirm = confirm or (lambda c: ask(self, c))
        self.sent: list[Command] = []

        # rods
        self.rod_auto = QCheckBox("Automatic rod control (T_avg program)")
        self.rod_auto.toggled.connect(lambda on: self.send(SetRodControl(auto=on)))
        self.bank_box = QComboBox()
        self.bank_box.addItems(list(bank_names))
        self.rod_slider = QSlider(Qt.Orientation.Horizontal)
        self.rod_slider.setRange(0, SLIDER_STEPS)
        self.rod_slider.setToolTip("Target insertion: 0 % withdrawn … 100 % inserted")
        self.rod_slider.sliderReleased.connect(self._move_rods)
        self.rod_label = QLabel()
        rods = QFormLayout()
        rods.addRow(self.rod_auto)
        rods.addRow("Bank", self.bank_box)
        rods.addRow("Insertion", self.rod_slider)
        rods.addRow("", self.rod_label)
        rod_box = QGroupBox("Control rods")
        rod_box.setLayout(rods)

        # load and pressure
        self.load_spin = QDoubleSpinBox()
        self.load_spin.setRange(0.0, 100.0)
        self.load_spin.setSuffix(" %")
        self.load_spin.setDecimals(1)
        self.load_button = QPushButton("Set load")
        self.load_button.clicked.connect(
            lambda: self.send(SetLoadSetpoint(fraction=self.load_spin.value() / 100.0))
        )
        self.pressure_auto = QCheckBox("Automatic pressure control")
        self.pressure_auto.toggled.connect(lambda on: self.send(SetPressureControl(auto=on)))
        load = QHBoxLayout()
        load.addWidget(QLabel("Turbine load"))
        load.addWidget(self.load_spin)
        load.addWidget(self.load_button)
        secondary = QVBoxLayout()
        secondary.addLayout(load)
        secondary.addWidget(self.pressure_auto)
        sec_box = QGroupBox("Load and pressure")
        sec_box.setLayout(secondary)

        # pumps
        pumps = QHBoxLayout()
        self.pump_buttons: list[QPushButton] = []
        for k in range(loops):
            b = QPushButton(f"RCP {k + 1}")
            b.setCheckable(True)
            b.clicked.connect(lambda on, loop=k: self._pump(loop, on))
            pumps.addWidget(b)
            self.pump_buttons.append(b)
        pump_box = QGroupBox("Reactor coolant pumps")
        pump_box.setLayout(pumps)

        # trips
        self.trip_button = QPushButton("REACTOR TRIP")
        self.trip_button.setStyleSheet("background: #d0312d; color: white; font-weight: bold;")
        self.trip_button.clicked.connect(lambda: self.send(ReactorTrip(reason="manual trip")))
        self.reset_trip_button = QPushButton("Reset trip")
        self.reset_trip_button.clicked.connect(lambda: self.send(ResetReactorTrip()))
        self.turbine_trip_button = QPushButton("Turbine trip")
        self.turbine_trip_button.clicked.connect(lambda: self.send(TurbineTrip()))
        self.latch_button = QPushButton("Latch turbine")
        self.latch_button.clicked.connect(lambda: self.send(LatchTurbine()))
        trips = QHBoxLayout()
        for b in (
            self.trip_button,
            self.reset_trip_button,
            self.turbine_trip_button,
            self.latch_button,
        ):
            trips.addWidget(b)
        trip_box = QGroupBox("Trips")
        trip_box.setLayout(trips)

        # time
        self.speed_box = QComboBox()
        for s in TIME_SCALES:
            self.speed_box.addItem(f"{s:g}×", s)
        self.speed_box.setCurrentIndex(TIME_SCALES.index(1.0))
        self.speed_box.currentIndexChanged.connect(
            lambda: self.send(SetTimeScale(scale=self.speed_box.currentData()))
        )
        self.pause_button = QPushButton("Pause")
        self.pause_button.setCheckable(True)
        self.pause_button.toggled.connect(lambda on: self.send(Pause() if on else Resume()))
        time_row = QHBoxLayout()
        time_row.addWidget(QLabel("Speed"))
        time_row.addWidget(self.speed_box)
        time_row.addWidget(self.pause_button)
        time_row.addStretch(1)
        time_box = QGroupBox("Simulation time")
        time_box.setLayout(time_row)

        lay = QVBoxLayout(self)
        for box in (trip_box, rod_box, sec_box, pump_box, time_box):
            lay.addWidget(box)
        lay.addStretch(1)

    # -- commands -----------------------------------------------------------------------------
    def send(self, command: Command) -> bool:
        """Submit a command (after confirmation if it needs one); returns whether it was sent."""
        if command.needs_confirmation and not self.confirm(command):
            return False
        self._submit(command)
        self.sent.append(command)
        return True

    def _move_rods(self) -> None:
        self.send(
            MoveRodBank(
                bank=self.bank_box.currentText(),
                target_insertion=self.rod_slider.value() / SLIDER_STEPS,
            )
        )

    def _pump(self, loop: int, on: bool) -> None:
        n = loop + 1  # commands number the loops from 1
        if not self.send(StartRCP(loop=n) if on else StopRCP(loop=n)):
            b = self.pump_buttons[loop]
            b.blockSignals(True)
            b.setChecked(not on)
            b.blockSignals(False)

    # -- state ----------------------------------------------------------------------------------
    def set_state(self, state: PlantState) -> None:
        """Bring the indicators in line with the plant (never sends commands)."""
        for widget, value in (
            (self.rod_auto, state.rod_auto),
            (self.pressure_auto, state.pressure_auto),
        ):
            if widget.isChecked() != value:
                widget.blockSignals(True)
                widget.setChecked(value)
                widget.blockSignals(False)
        for b, running in zip(self.pump_buttons, state.rcs.pump_running, strict=True):
            if b.isChecked() != running:
                b.blockSignals(True)
                b.setChecked(running)
                b.blockSignals(False)
        i = self.bank_box.currentIndex()
        if i >= 0:
            ins = state.rod_insertion[i]
            self.rod_label.setText(
                f"now {100.0 * ins:.1f} % in, target {100.0 * state.rod_target[i]:.1f} %"
            )
            if not self.rod_slider.isSliderDown():
                self.rod_slider.blockSignals(True)
                self.rod_slider.setValue(round(state.rod_target[i] * SLIDER_STEPS))
                self.rod_slider.blockSignals(False)
        self.rod_slider.setEnabled(not state.rod_auto)
        self.reset_trip_button.setEnabled(state.tripped)
        self.latch_button.setEnabled(state.secondary.turbine_tripped)
        if not self.load_spin.hasFocus():
            self.load_spin.setValue(100.0 * state.secondary.load_setpoint)
