import pytest

from radtherm.physics.boundary_conditions import (
    inlet_temperature_K,
    mass_flow_factor,
    mass_flow_kg_s,
)
from radtherm.utils.exceptions import PhysicsRangeError
from tests.steady_case import modified


def test_flow_step_right_continuous() -> None:
    case = modified(scenario={"kind": "mass_flow_step", "time_s": 2.0, "flow_factor": 0.8})
    assert mass_flow_factor(1.999, case.scenario) == 1.0
    assert mass_flow_factor(2.0, case.scenario) == 0.8
    assert mass_flow_kg_s(5.0, case) == pytest.approx(0.24)
    assert inlet_temperature_K(5.0, case) == case.operating.inlet_temperature_K


def test_inlet_step() -> None:
    case = modified(
        scenario={"kind": "inlet_temperature_step", "time_s": 1.0, "new_inlet_temperature_K": 570.0}
    )
    assert inlet_temperature_K(0.5, case) == 565.15
    assert inlet_temperature_K(1.0, case) == 570.0
    assert mass_flow_kg_s(3.0, case) == 0.3


@pytest.mark.parametrize(
    "scenario",
    [
        {"kind": "none"},
        {"kind": "power_step", "time_s": 1.0, "power_factor": 1.2},
        {"kind": "power_ramp", "start_time_s": 1.0, "end_time_s": 2.0, "final_power_factor": 0.5},
    ],
)
def test_other_scenarios_nominal(scenario: dict[str, object]) -> None:
    case = modified(scenario=scenario)
    assert mass_flow_kg_s(10.0, case) == 0.3
    assert inlet_temperature_K(10.0, case) == 565.15


@pytest.mark.parametrize("t", [-1.0, float("nan")])
def test_invalid_time(t: float) -> None:
    case = modified()
    with pytest.raises(PhysicsRangeError):
        mass_flow_factor(t, case.scenario)
    with pytest.raises(PhysicsRangeError):
        inlet_temperature_K(t, case)
