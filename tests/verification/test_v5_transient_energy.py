"""V5 — transient energy balance at every step (numerical verification)."""

import numpy as np
import pytest

from radtherm.solver.transient import solve_transient
from radtherm.validation.conservation import transient_energy_balance
from tests.steady_case import modified

SCENARIOS = [
    {"kind": "power_step", "time_s": 1.0, "power_factor": 1.15},
    {"kind": "power_ramp", "start_time_s": 1.0, "end_time_s": 8.0, "final_power_factor": 0.6},
    {"kind": "mass_flow_step", "time_s": 1.0, "flow_factor": 0.8},
    {"kind": "inlet_temperature_step", "time_s": 1.0, "new_inlet_temperature_K": 570.15},
]


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s["kind"])
def test_v5_energy_balance_every_step(scenario: dict[str, object]) -> None:
    case = modified(scenario=scenario, **{"numerics.end_time_s": 20.0})
    res = solve_transient(case)
    assert np.max(res.energy_balance_rel_error) < 0.01
    assert np.max(res.energy_balance_rel_error) < 1e-10
    independent = transient_energy_balance(res)
    assert independent.shape == (res.n_steps,)
    assert np.max(independent) < 0.01
    assert np.max(independent) < 1e-10
    assert res.stored_power_W[0] == 0.0


def test_independent_check_requirements() -> None:
    sparse_out = solve_transient(
        modified(**{"numerics.end_time_s": 1.0, "numerics.output_interval_s": 0.5})
    )
    with pytest.raises(ValueError, match="every step"):
        transient_energy_balance(sparse_out)


def test_independent_check_needs_constant_properties(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "CoolProp", None)
    monkeypatch.setitem(sys.modules, "CoolProp.CoolProp", None)
    res = solve_transient(
        modified(**{"numerics.end_time_s": 0.5, "materials.coolant.model": "coolprop"})
    )
    with pytest.raises(ValueError, match="constant coolant properties"):
        transient_energy_balance(res)
