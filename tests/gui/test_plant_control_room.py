"""M9 control-room widgets against a real plant model stepped in the test."""

from __future__ import annotations

import itertools

import pytest
from PySide6.QtCore import QPoint, Qt
from pytestqt.qtbot import QtBot

from radtherm.interface.plant.annunciator_panel import AnnunciatorPanel
from radtherm.interface.plant.console import OperatorConsole
from radtherm.interface.plant.mimic import MimicDiagram, mimic_key, temperature_colour
from radtherm.interface.plant.trends import PlantTrends
from radtherm.plant.config import load_plant_config
from radtherm.plant.model import PlantModel
from radtherm.services.plant_controls import (
    AckAlarm,
    Command,
    MoveRodBank,
    Pause,
    PlantState,
    ReactorTrip,
    ResetAlarm,
    Resume,
    SetLoadSetpoint,
    SetRodControl,
    SetTimeScale,
    StartRCP,
    StopRCP,
    TrendSample,
)

TRIP_WATCH_S = 5.0
"""PV9: after a trip the power is below 10 % within 5 s."""
COASTDOWN_S = 10.0


class _Plant:
    """A model, its state and the trend buffer the runtime would keep (one sample per second)."""

    def __init__(self) -> None:
        self.cfg = load_plant_config()
        self.model = PlantModel(self.cfg)
        self.state: PlantState = self.model.initial_state()
        self.trends = [TrendSample.of(self.state)]
        self.dt = self.cfg.runtime.time_step_s

    def submit(self, command: Command) -> None:
        if isinstance(command, (Pause, Resume, SetTimeScale)):
            return  # time control belongs to the runtime
        self.state = self.model.apply(self.state, command)

    def run(self, seconds: float) -> None:
        for _ in range(round(seconds / self.dt)):
            self.state = self.model.step(self.state, self.dt)
            if self.state.time_s >= self.trends[-1].time_s + 1.0 - 1e-9:
                self.trends.append(TrendSample.of(self.state))


@pytest.fixture(scope="module")
def plant_model() -> _Plant:
    return _Plant()


def test_console_trip_drops_the_rods_and_power_falls(qtbot: QtBot) -> None:
    plant = _Plant()
    asked: list[Command] = []
    console = OperatorConsole(
        plant.submit,
        tuple(b.name for b in plant.cfg.rod_banks),
        plant.cfg.loops,
        confirm=lambda c: asked.append(c) or True,
    )
    qtbot.addWidget(console)
    trends = PlantTrends()
    qtbot.addWidget(trends)
    console.set_state(plant.state)
    console.trip_button.click()
    assert isinstance(asked[-1], ReactorTrip) and plant.state.tripped
    plant.run(TRIP_WATCH_S)
    console.set_state(plant.state)
    assert all(x > 0.95 for x in plant.state.rod_insertion)  # rods dropped
    assert plant.state.power_fraction < 0.10
    assert console.reset_trip_button.isEnabled()
    trends.set_samples(plant.trends)
    _, power = trends.series("power_fraction")
    assert power[0] == pytest.approx(100.0, abs=1.0) and power[-1] < 10.0
    _, t_in = trends.series("core_inlet_K")
    assert t_in[0] == pytest.approx(plant.trends[0].core_inlet_K - 273.15)


def test_rcp_stop_shows_a_coastdown_in_the_trends(qtbot: QtBot) -> None:
    plant = _Plant()
    console = OperatorConsole(
        plant.submit,
        tuple(b.name for b in plant.cfg.rod_banks),
        plant.cfg.loops,
        confirm=lambda c: True,
    )
    qtbot.addWidget(console)
    trends = PlantTrends()
    qtbot.addWidget(trends)
    console.set_state(plant.state)
    assert all(b.isChecked() for b in console.pump_buttons)
    console.pump_buttons[0].click()  # stop RCP 1
    assert isinstance(console.sent[-1], StopRCP) and console.sent[-1].loop == 1
    assert not plant.state.rcs.pump_running[0]
    plant.run(COASTDOWN_S)
    trends.set_samples(plant.trends)
    _, flow = trends.series("core_flow_kg_s")
    assert flow[-1] < flow[0]  # the flow coasts down
    assert all(b <= a for a, b in itertools.pairwise(flow))  # and never rises
    console.set_state(plant.state)
    assert not console.pump_buttons[0].isChecked()


def test_console_commands_and_refused_confirmation(qtbot: QtBot, plant_model: _Plant) -> None:
    sent: list[Command] = []
    console = OperatorConsole(
        sent.append,
        tuple(b.name for b in plant_model.cfg.rod_banks),
        plant_model.cfg.loops,
        confirm=lambda c: False,
    )
    qtbot.addWidget(console)
    console.set_state(plant_model.state)
    console.trip_button.click()
    console.pump_buttons[1].click()
    assert sent == [] and console.pump_buttons[1].isChecked()  # refused: nothing sent
    console.rod_auto.setChecked(not console.rod_auto.isChecked())
    assert isinstance(sent[-1], SetRodControl)
    console.load_spin.setValue(80.0)
    console.load_button.click()
    assert sent[-1] == SetLoadSetpoint(fraction=0.8)
    console.bank_box.setCurrentIndex(0)
    console.rod_slider.setValue(250)
    console._move_rods()
    assert sent[-1] == MoveRodBank(bank=console.bank_box.currentText(), target_insertion=0.25)
    console.speed_box.setCurrentIndex(console.speed_box.count() - 1)
    assert isinstance(sent[-1], SetTimeScale)
    console.pause_button.click()
    console.pause_button.click()
    assert isinstance(sent[-2], Pause) and isinstance(sent[-1], Resume)
    console._pump(0, True)  # start does not need confirmation
    assert sent[-1] == StartRCP(loop=1)


def test_annunciator_flashes_until_acknowledged(qtbot: QtBot) -> None:
    plant = _Plant()
    panel = AnnunciatorPanel(plant.submit)
    qtbot.addWidget(panel)
    panel.set_alarms(plant.state.alarms)
    assert panel.state_of("REACTOR TRIPPED") == "dark"
    plant.submit(ReactorTrip(reason="manual"))
    plant.run(1.0)
    panel.set_alarms(plant.state.alarms)
    assert panel.state_of("REACTOR TRIPPED") == "flashing"
    style = panel.windows["REACTOR TRIPPED"].styleSheet()
    panel._flash()
    assert panel.windows["REACTOR TRIPPED"].styleSheet() != style  # it blinks
    panel.ack_button.click()
    panel.set_alarms(plant.state.alarms)
    assert panel.state_of("REACTOR TRIPPED") == "steady"
    panel.reset_button.click()  # the condition is still present: stays lit
    panel.set_alarms(plant.state.alarms)
    assert panel.state_of("REACTOR TRIPPED") == "steady"
    sent: list[Command] = []
    p2 = AnnunciatorPanel(sent.append)
    qtbot.addWidget(p2)
    p2.ack_button.click()
    p2.reset_button.click()
    assert sent == [AckAlarm(), ResetAlarm()]


def test_mimic_shows_live_values_and_highlights(qtbot: QtBot, plant_model: _Plant) -> None:
    mimic = MimicDiagram()
    qtbot.addWidget(mimic)
    mimic.resize(760, 360)
    assert mimic.labels() == {}
    mimic.grab()  # paints without a state
    s = plant_model.state
    mimic.set_state(s)
    labels = mimic.labels()
    assert labels["pressurizer"].startswith(f"{s.pressurizer.pressure_Pa / 1e6:.2f} MPa")
    assert labels["transformer"] == f"{s.secondary.electric_W / 1e6:.0f} MWe"
    assert labels["rcp1"] == f"{plant_model.cfg.loops}/{plant_model.cfg.loops} running"
    assert mimic.highlight("sg3") == "sg1" and mimic.highlight("assembly5") is None
    assert mimic.highlight(None) is None
    assert mimic_key("loop2_piping") == "vessel" and mimic_key("bank:A") is None
    mimic.grab()
    with qtbot.waitSignal(mimic.partClicked) as sig:
        qtbot.mouseClick(mimic, Qt.MouseButton.LeftButton, pos=QPoint(85, 200))
    assert sig.args == ["vessel"]
    assert mimic.part_at(5.0, 5.0) is None
    cold, hot = temperature_colour(280.0 + 273.15), temperature_colour(330.0 + 273.15)
    assert cold.blueF() > cold.redF() and hot.redF() > hot.blueF()
