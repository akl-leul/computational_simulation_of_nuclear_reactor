"""PlantModel: initial equilibrium, commands, trip and rod motion."""

from __future__ import annotations

import dataclasses

import pytest

from radtherm.plant.commands import (
    MoveRodBank,
    Pause,
    ReactorTrip,
    SetExternalReactivity,
    SetFeedwater,
    SetLoadSetpoint,
    SetPressurizerHeaters,
    SetSpray,
    SetTimeScale,
    StartRCP,
    Step,
    StopRCP,
    TurbineTrip,
)
from radtherm.plant.config import PCM, PlantConfig, load_plant_config
from radtherm.plant.model import PlantModel
from radtherm.utils.exceptions import PlantConfigError, PlantRangeError

CFG = load_plant_config()
MODEL = PlantModel(CFG)
DT = CFG.runtime.time_step_s


def test_initial_state_is_full_power_equilibrium() -> None:
    s = MODEL.initial_state()
    assert s.n == 1.0
    assert s.power_fraction == pytest.approx(1.0)
    assert s.reactivity == 0.0
    assert not s.tripped and s.events == ()
    s1 = MODEL.step(s, DT)
    assert s1.n == pytest.approx(1.0, abs=1e-12)
    assert s1.fuel_K == pytest.approx(s.fuel_K, abs=1e-9)
    assert s1.moderator_K == pytest.approx(s.moderator_K, abs=1e-9)
    assert s1.time_s == pytest.approx(DT)


def test_unknown_bank_is_a_config_error() -> None:
    with pytest.raises(PlantConfigError, match="no rod bank"):
        MODEL.apply(MODEL.initial_state(), MoveRodBank("ZZ", 0.5))


def test_rod_move_is_clamped_and_moves_at_bank_speed() -> None:
    s = MODEL.apply(MODEL.initial_state(), MoveRodBank("CD", 7.0))
    i = MODEL.bank_index("CD")
    assert s.rod_target[i] == 1.0
    assert "CD" in s.events[0]
    x0 = s.rod_insertion[i]
    s = MODEL.step(s, 1.0)
    assert s.rod_insertion[i] == pytest.approx(x0 + MODEL.normal_speed[i] * 1.0)
    assert s.events == ()
    assert s.rho_rods < 0.0  # inserting a bank adds negative reactivity
    s = MODEL.apply(s, MoveRodBank("CD", -1.0))
    assert s.rod_target[i] == 0.0


def test_rod_reaches_target_exactly() -> None:
    s = MODEL.initial_state()
    i = MODEL.bank_index("CD")
    target = s.rod_insertion[i] + 0.5 * MODEL.normal_speed[i] * DT
    s = MODEL.step(MODEL.apply(s, MoveRodBank("CD", target)), DT)
    assert s.rod_insertion[i] == target


def test_external_reactivity_raises_power() -> None:
    s = MODEL.apply(MODEL.initial_state(), SetExternalReactivity(50.0))
    assert s.rho_external == pytest.approx(50.0 * PCM)
    for _ in range(50):
        s = MODEL.step(s, DT)
    assert s.n > 1.05
    assert s.rho_doppler < 0.0  # the fuel heats up


def test_trip_inserts_all_banks_and_is_first_out() -> None:
    s = MODEL.apply(MODEL.initial_state(), ReactorTrip("test"))
    assert s.tripped and s.trip_cause == "test" and s.trip_time_s == 0.0
    assert all(t == 1.0 for t in s.rod_target)
    assert s.events[-1] == "REACTOR TRIP: test"
    again = MODEL.trip(s, "second")
    assert again is s
    for _ in range(round(CFG.protection.rod_drop_time_s / DT) + 1):
        s = MODEL.step(s, DT)
    assert all(x == 1.0 for x in s.rod_insertion)
    assert s.rho_rods < -0.05
    for _ in range(round(5.0 / DT)):
        s = MODEL.step(s, DT)
    assert s.n < 0.05
    assert 0.03 < s.decay_heat_fraction < 0.08


def test_moves_are_ignored_while_tripped() -> None:
    s = MODEL.apply(MODEL.initial_state(), ReactorTrip())
    s2 = MODEL.apply(dataclasses.replace(s, events=()), MoveRodBank("CD", 0.0))
    assert s2.rod_target == s.rod_target
    assert s2.events[0].startswith("ignored while tripped")


def test_runtime_commands_leave_the_state_alone() -> None:
    s = MODEL.initial_state()
    for cmd in (Pause(), SetTimeScale(10.0), Step(3)):
        assert MODEL.apply(s, cmd) is s


def test_boiling_in_the_core_is_out_of_range() -> None:
    s = MODEL.initial_state()
    low = dataclasses.replace(s.pressurizer, pressure_Pa=9.0e6)  # T_sat 576 K < T_out
    with pytest.raises(PlantRangeError, match="saturation"):
        MODEL.step(dataclasses.replace(s, pressurizer=low), DT)


@pytest.mark.parametrize("f", [1.0, 0.75, 0.5, 0.2])
def test_part_load_initial_state_is_steady_and_critical(f: float) -> None:
    s0 = MODEL.initial_state(f)
    assert s0.power_fraction == pytest.approx(f)
    assert s0.reactivity == pytest.approx(0.0, abs=1e-15)
    assert s0.rcs.average_K == pytest.approx(CFG.average_temperature_program_K(f))
    s = s0
    for _ in range(round(10.0 / DT)):
        s = MODEL.step(s, DT)
    assert s.power_fraction == pytest.approx(f, rel=1e-9)
    assert s.pressurizer.pressure_Pa == pytest.approx(CFG.pressure_Pa, rel=1e-9)
    assert s.secondary.steam_pressure_Pa[0] == pytest.approx(
        s0.secondary.steam_pressure_Pa[0], rel=1e-9
    )
    assert s.secondary.electric_W == pytest.approx(s0.secondary.electric_W, rel=1e-9)


def test_steam_pressure_falls_with_load_on_the_program() -> None:
    p = [MODEL.initial_state(f).secondary.steam_pressure_Pa[0] for f in (0.2, 0.5, 1.0)]
    assert p[0] > p[1] > p[2] == CFG.steam_generators.full_power_steam_pressure_Pa


@pytest.mark.parametrize("f", [0.0, -0.1, 1.2])
def test_initial_power_outside_range_is_rejected(f: float) -> None:
    with pytest.raises(PlantConfigError):
        MODEL.initial_state(f)


def test_part_load_needing_more_than_the_dump_has_no_steady_state() -> None:
    raw = CFG.model_dump(round_trip=True)
    raw["steam_dump"]["opening_pressure_Pa"] = 6.95e6  # below the low-load steam pressure
    model = PlantModel(PlantConfig.model_validate(raw))
    assert model.initial_state(1.0).power_fraction == pytest.approx(1.0)
    with pytest.raises(PlantRangeError, match="no steady state"):
        model.initial_state(0.2)


def test_unknown_loop_is_a_config_error() -> None:
    with pytest.raises(PlantConfigError, match="no loop 5"):
        MODEL.apply(MODEL.initial_state(), StopRCP(5))


def test_pump_stop_and_restart() -> None:
    s = MODEL.apply(MODEL.initial_state(), StopRCP(2))
    assert s.rcs.pump_running == (True, False, True, True)
    for _ in range(round(10.0 / DT)):
        s = MODEL.step(s, DT)
    w = s.rcs.loop_flow_kg_s
    assert w[1] < 0.6 * CFG.loop_flow_kg_s
    assert w[0] == pytest.approx(CFG.loop_flow_kg_s)
    assert s.rcs.pump_speed[1] == pytest.approx(w[1] / CFG.loop_flow_kg_s)
    assert s.core_flow_kg_s == pytest.approx((1 - CFG.core.bypass_fraction) * sum(w))
    assert s.rcs.total_flow_kg_s == pytest.approx(sum(w))
    s = MODEL.apply(s, StartRCP(2))
    for _ in range(round(CFG.pumps.start_time_s / DT) + 50):
        s = MODEL.step(s, DT)
    assert s.rcs.pump_speed[1] == 1.0
    assert s.rcs.loop_flow_kg_s[1] > 0.95 * CFG.loop_flow_kg_s


def test_stopped_loop_flow_holds_at_natural_circulation() -> None:
    s = MODEL.initial_state()
    for k in range(1, 5):
        s = MODEL.apply(s, StopRCP(k))
    s = MODEL.apply(s, ReactorTrip("all pumps off"))
    s = MODEL.apply(s, TurbineTrip("reactor trip"))  # the M4 interlock does this on its own
    for _ in range(round(400.0 / DT)):
        s = MODEL.step(s, DT)
    floor = CFG.pumps.natural_circulation_fraction * CFG.loop_flow_kg_s
    assert s.rcs.loop_flow_kg_s == pytest.approx((floor,) * 4)


def test_turbine_trip_closes_the_valves_and_opens_the_breaker() -> None:
    s = MODEL.apply(MODEL.initial_state(), TurbineTrip())
    assert s.secondary.turbine_tripped and "turbine trip" in s.events[0]
    assert MODEL.apply(s, TurbineTrip()) is s
    for _ in range(round(1.0 / DT)):
        s = MODEL.step(s, DT)
    sec = s.secondary
    assert sec.valve == 0.0 and sec.electric_W == 0.0 and sec.steam_flow_kg_s == 0.0
    assert sec.turbine_speed < 1.0
    for _ in range(round(10.0 / DT)):
        s = MODEL.step(s, DT)
    assert sum(s.secondary.dump_flow_kg_s) > 0.0  # the dump takes the steam


def test_load_setpoint_ramps_at_the_limit() -> None:
    s = MODEL.apply(MODEL.initial_state(), SetLoadSetpoint(0.5))
    for _ in range(round(60.0 / DT)):
        s = MODEL.step(s, DT)
    ramp = CFG.turbine.load_ramp_per_min / 100.0
    assert s.secondary.load_reference == pytest.approx(1.0 - ramp, abs=1e-9)
    assert s.secondary.electric_W < MODEL.initial_state().secondary.electric_W


def test_heaters_raise_and_spray_lowers_pressure() -> None:
    p0 = CFG.pressure_Pa
    up = MODEL.apply(MODEL.initial_state(), SetPressurizerHeaters(1e9))
    assert up.pressurizer.heater_W == CFG.pressurizer.max_heater_W
    down = MODEL.apply(MODEL.initial_state(), SetSpray(1e9))
    assert down.pressurizer.spray_kg_s == CFG.pressurizer.max_spray_kg_s
    for _ in range(round(10.0 / DT)):
        up = MODEL.step(up, DT)
        down = MODEL.step(down, DT)
    assert up.pressurizer.pressure_Pa > p0 > down.pressurizer.pressure_Pa


def test_manual_feedwater_and_bumpless_return_to_auto() -> None:
    s = MODEL.initial_state()
    flow = s.secondary.feed_flow_kg_s[0]
    s = MODEL.apply(s, SetFeedwater(1, auto=False, flow_kg_s=0.8 * flow))
    for _ in range(round(30.0 / DT)):
        s = MODEL.step(s, DT)
    assert s.secondary.feed_flow_kg_s[0] == pytest.approx(0.8 * flow)
    assert s.secondary.level_fraction[0] < CFG.steam_generators.nominal_level_fraction - 0.05
    s = MODEL.apply(s, SetFeedwater(1, auto=True))
    assert s.secondary.feed_auto[0]
    for _ in range(round(600.0 / DT)):
        s = MODEL.step(s, DT)
    assert s.secondary.level_fraction[0] == pytest.approx(
        CFG.steam_generators.nominal_level_fraction, abs=0.01
    )


def test_command_validation_and_descriptions() -> None:
    with pytest.raises(ValueError, match="time scale"):
        SetTimeScale(3.0)
    with pytest.raises(ValueError, match="steps"):
        Step(0)
    assert ReactorTrip.needs_confirmation and not MoveRodBank.needs_confirmation
    assert Pause().describe() == "Pause"
    assert "+12.0 pcm" in SetExternalReactivity(12.0).describe()
    assert "manual trip" in ReactorTrip().describe()
    with pytest.raises(ValueError, match="load setpoint"):
        SetLoadSetpoint(1.5)
    assert StopRCP.needs_confirmation and TurbineTrip.needs_confirmation
    assert not StartRCP.needs_confirmation
    texts = [
        StartRCP(1).describe(),
        StopRCP(1).describe(),
        SetLoadSetpoint(0.5).describe(),
        SetPressurizerHeaters(1e6).describe(),
        SetSpray(5.0).describe(),
        SetFeedwater(2, auto=True).describe(),
        SetFeedwater(2, auto=False, flow_kg_s=100.0).describe(),
        TurbineTrip().describe(),
    ]
    assert texts == [
        "RCP 1 start",
        "RCP 1 stop",
        "load setpoint 50.0 %",
        "pressurizer heaters 1000 kW",
        "pressurizer spray 5.0 kg/s",
        "feedwater SG 2 auto",
        "feedwater SG 2 manual 100 kg/s",
        "turbine trip (manual turbine trip)",
    ]
