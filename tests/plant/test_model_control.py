"""PlantModel: control modes, protection interlocks, alarms and the M4 commands."""

from __future__ import annotations

import dataclasses

import pytest

from radtherm.plant.commands import (
    AckAlarm,
    LatchTurbine,
    MoveRodBank,
    ReactorTrip,
    ResetAlarm,
    ResetReactorTrip,
    SetPressureControl,
    SetPressurizerHeaters,
    SetRodControl,
    SetSpray,
    StopRCP,
    TurbineTrip,
)
from radtherm.plant.config import load_plant_config
from radtherm.plant.model import PlantModel
from radtherm.plant.state import PlantState
from radtherm.utils.exceptions import PlantConfigError

CFG = load_plant_config()
MODEL = PlantModel(CFG)
DT = CFG.runtime.time_step_s


def _run(s: PlantState, seconds: float, model: PlantModel = MODEL) -> PlantState:
    for _ in range(round(seconds / DT)):
        s = model.step(s, DT)
    return s


def _alarm(s: PlantState, alarm_id: str) -> object:
    return next(a for a in s.alarms if a.id == alarm_id)


def test_rod_control_mode_switch() -> None:
    s = MODEL.initial_state()
    assert not s.rod_auto
    s = MODEL.apply(s, SetRodControl(auto=True))
    assert s.rod_auto and "rod control auto" in s.events[-1]
    bank = MODEL.bank_names[MODEL.control_banks[0]]
    s2 = MODEL.apply(s, MoveRodBank(bank=bank, target_insertion=0.5))
    assert s2.rod_target == s.rod_target
    assert "ignored in auto" in s2.events[-1]
    sa = MODEL.bank_names[0]  # a shutdown bank still moves by hand
    s3 = MODEL.apply(s, MoveRodBank(bank=sa, target_insertion=0.2))
    assert s3.rod_target[0] == pytest.approx(0.2)


def test_auto_rods_hold_steady_state() -> None:
    s = MODEL.initial_state(rod_auto=True)
    s = _run(s, 20.0)
    assert abs(s.rcs.average_K - MODEL.reference_average_K(s)) < CFG.control.rod_deadband_K
    assert not s.tripped


def test_manual_heaters_and_spray_switch_pressure_control_to_manual() -> None:
    s = MODEL.initial_state()
    assert s.pressure_auto
    s = MODEL.apply(s, SetPressurizerHeaters(power_W=1e9))
    assert not s.pressure_auto
    assert s.pressurizer.heater_W == CFG.pressurizer.max_heater_W
    s = MODEL.apply(s, SetSpray(flow_kg_s=-1.0))
    assert s.pressurizer.spray_kg_s == 0.0
    s = MODEL.apply(s, SetPressureControl(auto=True))
    assert s.pressure_auto


def test_reactor_trip_trips_turbine_and_lights_first_out() -> None:
    s = MODEL.initial_state()
    s = MODEL.apply(s, ReactorTrip(reason="manual"))
    s = _run(s, 1.0)
    assert s.tripped and s.secondary.turbine_tripped
    assert _alarm(s, "REACTOR TRIPPED").latched  # type: ignore[attr-defined]
    assert _alarm(s, "TURBINE TRIPPED").flashing  # type: ignore[attr-defined]


def test_turbine_trip_at_power_trips_reactor_first_out() -> None:
    s = MODEL.apply(MODEL.initial_state(), TurbineTrip())
    s = _run(s, 0.5)
    assert s.tripped and s.trip_cause == "turbine trip"
    w = _alarm(s, "TRIP TURBINE TRIP")
    assert w.first_out and w.flashing  # type: ignore[attr-defined]


def test_protection_off_ignores_signals() -> None:
    model = PlantModel(CFG, protection=False)
    s = model.apply(model.initial_state(), TurbineTrip())
    s = _run(s, 1.0, model)
    assert not s.tripped


def test_alarm_ack_reset_commands() -> None:
    s = MODEL.apply(MODEL.initial_state(), StopRCP(loop=2))
    s = _run(s, 0.5)
    assert _alarm(s, "RCP STOPPED").flashing  # type: ignore[attr-defined]
    s = MODEL.apply(s, AckAlarm(alarm_id="RCP STOPPED"))
    assert not _alarm(s, "RCP STOPPED").flashing  # type: ignore[attr-defined]
    s = MODEL.apply(s, AckAlarm())
    assert not any(a.flashing for a in s.alarms)
    s = MODEL.apply(s, ResetAlarm())
    assert _alarm(s, "RCP STOPPED").latched  # type: ignore[attr-defined]  # still active
    with pytest.raises(PlantConfigError, match="no annunciator window"):
        MODEL.apply(s, AckAlarm(alarm_id="NOPE"))


def test_reset_reactor_trip_refused_while_signal_present() -> None:
    s = MODEL.apply(MODEL.initial_state(), TurbineTrip())
    s = _run(s, 0.5)
    assert s.tripped
    # the turbine-trip signal clears below the permissive; above it the reset is refused
    s2 = MODEL.apply(dataclasses.replace(s, n=0.5), ResetReactorTrip())
    assert s2.tripped and "refused" in s2.events[-1]


def test_reset_reactor_trip_and_latch_turbine() -> None:
    s = MODEL.apply(MODEL.initial_state(), ReactorTrip(reason="manual"))
    s = _run(s, 30.0)
    assert s.n < CFG.protection.permissive_power_fraction
    assert MODEL.apply(MODEL.initial_state(), ResetReactorTrip()).tripped is False  # no-op
    s = MODEL.apply(s, ResetReactorTrip())
    assert not s.tripped and s.trip_cause == ""
    assert s.rod_target == s.rod_insertion  # the rods stay in
    assert not any(a.first_out for a in s.alarms)
    s = MODEL.apply(s, LatchTurbine())
    sec = s.secondary
    assert not sec.turbine_tripped and sec.turbine_speed == 1.0 and sec.load_setpoint == 0.0
    assert MODEL.apply(s, LatchTurbine()) is s  # already latched: no change


def test_offline_initial_state() -> None:
    s = MODEL.initial_state(0.05, turbine_online=False)
    assert s.secondary.turbine_tripped
    assert s.secondary.turbine_speed == 0.0
    assert all(f > 0.0 for f in s.secondary.dump_flow_kg_s)  # the dump carries the heat
    s1 = _run(s, 5.0)
    assert not s1.tripped  # below the permissive the turbine-trip signal is blocked
    assert s1.n == pytest.approx(0.05, rel=0.02)
