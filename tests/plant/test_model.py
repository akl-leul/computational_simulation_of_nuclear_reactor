"""PlantModel: initial equilibrium, commands, trip and rod motion."""

from __future__ import annotations

import dataclasses

import pytest

from radtherm.plant.commands import (
    MoveRodBank,
    Pause,
    ReactorTrip,
    SetExternalReactivity,
    SetTimeScale,
    Step,
)
from radtherm.plant.config import PCM, load_plant_config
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


def test_zero_flow_is_out_of_range() -> None:
    with pytest.raises(PlantRangeError):
        MODEL.step(MODEL.initial_state(), DT, core_flow_kg_s=0.0)


def test_step_uses_given_inlet_and_flow() -> None:
    s = MODEL.step(MODEL.initial_state(), DT, core_inlet_K=560.0, core_flow_kg_s=10000.0)
    assert s.core_inlet_K == 560.0 and s.core_flow_kg_s == 10000.0


def test_command_validation_and_descriptions() -> None:
    with pytest.raises(ValueError, match="time scale"):
        SetTimeScale(3.0)
    with pytest.raises(ValueError, match="steps"):
        Step(0)
    assert ReactorTrip.needs_confirmation and not MoveRodBank.needs_confirmation
    assert Pause().describe() == "Pause"
    assert "+12.0 pcm" in SetExternalReactivity(12.0).describe()
    assert "manual trip" in ReactorTrip().describe()
