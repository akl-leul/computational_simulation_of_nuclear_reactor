"""Control laws, protection signals and the annunciator (pure functions)."""

from __future__ import annotations

import dataclasses

import pytest
from hypothesis import given
from hypothesis import strategies as st

from radtherm.plant.annunciator import (
    ALARMS,
    acknowledge,
    alarm_conditions,
    initial_alarms,
    reset,
    update_alarms,
)
from radtherm.plant.config import load_plant_config
from radtherm.plant.control import (
    distribute_control_insertion,
    heater_power_W,
    rod_speed_per_s,
    spray_flow_kg_s,
    total_control_insertion,
)
from radtherm.plant.model import PlantModel
from radtherm.plant.protection import (
    TRIP_SIGNALS,
    trip_conditions,
    tripped_signal,
    update_timers,
)

CFG = load_plant_config()
CTL = CFG.control
PZ = CFG.pressurizer
MODEL = PlantModel(CFG)
S0 = MODEL.initial_state()
IDS = [a.id for a in ALARMS]


# --- control -------------------------------------------------------------------------------


def test_rod_speed_zero_in_deadband_and_signed() -> None:
    vmax = 0.01
    assert rod_speed_per_s(0.0, CTL, vmax) == 0.0
    assert rod_speed_per_s(CTL.rod_deadband_K * 0.99, CTL, vmax) == 0.0
    assert rod_speed_per_s(CTL.rod_full_speed_error_K, CTL, vmax) == pytest.approx(vmax)
    assert rod_speed_per_s(-10.0 * CTL.rod_full_speed_error_K, CTL, vmax) == pytest.approx(-vmax)
    mid = 0.5 * (CTL.rod_deadband_K + CTL.rod_full_speed_error_K)
    assert rod_speed_per_s(mid, CTL, vmax) == pytest.approx(0.5 * vmax)


@given(st.floats(-1.0, 5.0), st.integers(1, 6))
def test_distribute_insertion_conserves_total(x: float, n: int) -> None:
    banks = distribute_control_insertion(x, n)
    assert total_control_insertion(banks) == pytest.approx(min(max(x, 0.0), n))
    assert all(0.0 <= b <= 1.0 for b in banks)
    # sequence: a bank moves only when every later bank is fully in
    for j in range(n - 1):
        if banks[j] > 0.0:
            assert banks[j + 1] == 1.0


def test_distribute_last_bank_first() -> None:
    assert distribute_control_insertion(0.5, 3) == (0.0, 0.0, 0.5)
    assert distribute_control_insertion(1.25, 3) == (0.0, 0.25, 1.0)


def test_heaters_proportional_band() -> None:
    sp = CFG.pressure_Pa
    assert heater_power_W(sp, sp, CTL, PZ) == pytest.approx(PZ.heat_loss_W)
    assert heater_power_W(sp - CTL.heater_band_Pa, sp, CTL, PZ) == pytest.approx(PZ.max_heater_W)
    assert heater_power_W(sp - 5 * CTL.heater_band_Pa, sp, CTL, PZ) == pytest.approx(
        PZ.max_heater_W
    )
    assert heater_power_W(sp + CTL.heater_band_Pa, sp, CTL, PZ) == 0.0
    half = heater_power_W(sp + 0.5 * CTL.heater_band_Pa, sp, CTL, PZ)
    assert half == pytest.approx(0.5 * PZ.heat_loss_W)


def test_spray_proportional_band() -> None:
    sp = CFG.pressure_Pa
    assert spray_flow_kg_s(sp, sp, CTL, PZ) == 0.0
    assert spray_flow_kg_s(sp + CTL.spray_start_Pa, sp, CTL, PZ) == 0.0
    assert spray_flow_kg_s(sp + CTL.spray_full_Pa, sp, CTL, PZ) == pytest.approx(PZ.max_spray_kg_s)
    mid = sp + 0.5 * (CTL.spray_start_Pa + CTL.spray_full_Pa)
    assert spray_flow_kg_s(mid, sp, CTL, PZ) == pytest.approx(0.5 * PZ.max_spray_kg_s)


# --- protection ----------------------------------------------------------------------------


def _with_pressure(p: float) -> object:
    return dataclasses.replace(S0, pressurizer=dataclasses.replace(S0.pressurizer, pressure_Pa=p))


def test_no_trip_signal_at_full_power() -> None:
    assert trip_conditions(S0, CFG) == (False,) * len(TRIP_SIGNALS)


@pytest.mark.parametrize(
    ("change", "signal"),
    [
        (lambda s: dataclasses.replace(s, n=1.2), "high neutron flux"),
        (
            lambda s: dataclasses.replace(
                s, pressurizer=dataclasses.replace(s.pressurizer, pressure_Pa=16.8e6)
            ),
            "high pressurizer pressure",
        ),
        (
            lambda s: dataclasses.replace(
                s, pressurizer=dataclasses.replace(s.pressurizer, pressure_Pa=12.9e6)
            ),
            "low pressurizer pressure",
        ),
        (
            lambda s: dataclasses.replace(
                s,
                rcs=dataclasses.replace(
                    s.rcs, loop_flow_kg_s=(0.5 * s.rcs.loop_flow_kg_s[0], *s.rcs.loop_flow_kg_s[1:])
                ),
            ),
            "low RCS flow",
        ),
        (
            lambda s: dataclasses.replace(
                s, secondary=dataclasses.replace(s.secondary, turbine_tripped=True)
            ),
            "turbine trip",
        ),
    ],
)
def test_each_signal_detected(change: object, signal: str) -> None:
    cond = trip_conditions(change(S0), CFG)  # type: ignore[operator]
    assert cond[TRIP_SIGNALS.index(signal)]


def test_permissive_blocks_low_power_signals() -> None:
    low = MODEL.initial_state(0.05)
    low = dataclasses.replace(
        low,
        pressurizer=dataclasses.replace(low.pressurizer, pressure_Pa=12.9e6),
        secondary=dataclasses.replace(low.secondary, turbine_tripped=True),
    )
    cond = trip_conditions(low, CFG)
    assert not cond[TRIP_SIGNALS.index("low pressurizer pressure")]
    assert not cond[TRIP_SIGNALS.index("turbine trip")]


def test_timers_and_delay() -> None:
    n = len(TRIP_SIGNALS)
    flux = (True,) + (False,) * (n - 1)
    timers = (0.0,) * n
    delay = CFG.protection.signal_delay_s
    dt = 0.1
    steps = 0
    while tripped_signal(timers, delay) is None:
        timers = update_timers(timers, flux, dt)
        steps += 1
        assert steps < 100
    assert steps * dt == pytest.approx(delay)
    assert tripped_signal(timers, delay) == "high neutron flux"
    assert update_timers(timers, (False,) * n, dt) == (0.0,) * n


def test_turbine_trip_signal_has_no_delay() -> None:
    n = len(TRIP_SIGNALS)
    cond = tuple(name == "turbine trip" for name in TRIP_SIGNALS)
    timers = update_timers((0.0,) * n, cond, 0.05)
    assert tripped_signal(timers, CFG.protection.signal_delay_s) == "turbine trip"


# --- annunciator ---------------------------------------------------------------------------


def _cond(*on: str) -> tuple[bool, ...]:
    return tuple(i in on for i in IDS)


def test_initial_alarms_are_acknowledged() -> None:
    alarms = initial_alarms(_cond("RCP STOPPED"))
    rcp = alarms[IDS.index("RCP STOPPED")]
    assert rcp.latched and rcp.acked and not rcp.flashing


def test_alarm_lifecycle_and_first_out() -> None:
    alarms = initial_alarms(_cond())
    alarms, new = update_alarms(alarms, _cond("TRIP LOW RCS FLOW", "RCP STOPPED"))
    assert set(new) == {"TRIP LOW RCS FLOW", "RCP STOPPED"}
    low = alarms[IDS.index("TRIP LOW RCS FLOW")]
    assert low.flashing and low.first_out
    assert not alarms[IDS.index("RCP STOPPED")].first_out
    # a later trip window does not take the first-out mark
    alarms, new = update_alarms(alarms, _cond("TRIP LOW RCS FLOW", "TRIP HIGH T_AVG"))
    assert new == ("TRIP HIGH T_AVG",)
    assert not alarms[IDS.index("TRIP HIGH T_AVG")].first_out
    # condition clears: stays latched (lit) until acknowledged and reset
    alarms, new = update_alarms(alarms, _cond())
    assert new == ()
    assert alarms[IDS.index("RCP STOPPED")].latched
    alarms = reset(alarms)  # not acknowledged yet: reset still clears cleared windows
    assert not any(a.latched for a in alarms)


def test_acknowledge_and_reset_single_window() -> None:
    alarms, _ = update_alarms(initial_alarms(_cond()), _cond("PZR LEVEL HIGH"))
    alarms = acknowledge(alarms, "PZR LEVEL HIGH")
    w = alarms[IDS.index("PZR LEVEL HIGH")]
    assert w.latched and w.acked and not w.flashing
    alarms = reset(alarms, "PZR LEVEL HIGH")  # still active: stays lit
    assert alarms[IDS.index("PZR LEVEL HIGH")].latched
    alarms, _ = update_alarms(alarms, _cond())
    alarms = reset(alarms, "PZR LEVEL HIGH")
    assert not alarms[IDS.index("PZR LEVEL HIGH")].latched


def test_unknown_window_raises_key_error() -> None:
    alarms = initial_alarms(_cond())
    with pytest.raises(KeyError):
        acknowledge(alarms, "NO SUCH WINDOW")
    with pytest.raises(KeyError):
        reset(alarms, "NO SUCH WINDOW")


def test_alarm_conditions_at_full_power_are_quiet() -> None:
    trips = trip_conditions(S0, CFG)
    cond = alarm_conditions(S0, CFG, trips, MODEL.reference_average_K(S0))
    assert len(cond) == len(ALARMS)
    assert not any(cond)
