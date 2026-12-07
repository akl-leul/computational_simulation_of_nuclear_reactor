"""Small steady and transient results shared by the visualization tests."""

import pytest

from radtherm.config import load_preset
from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.solver.steady import solve_steady
from radtherm.solver.transient import solve_transient
from radtherm.validation.suite import with_values

SMALL = {"numerics.n_axial": 10, "numerics.n_radial_fuel": 6, "numerics.n_radial_clad": 4}


@pytest.fixture(scope="session")
def steady() -> SteadyResult:
    return solve_steady(with_values(load_preset("pwr_reference"), **SMALL))


@pytest.fixture(scope="session")
def transient() -> TransientResult:
    case = with_values(
        load_preset("pwr_reference"),
        scenario={"kind": "power_step", "time_s": 0.5, "power_factor": 1.2},
        **SMALL,
        **{"numerics.end_time_s": 2.0, "numerics.time_step_s": 0.1},
    )
    return solve_transient(case)


FLOW_STEP_FACTOR = 0.8


@pytest.fixture(scope="session")
def flow_step() -> TransientResult:
    """A mass-flow step (×0.8 at t = 0.5 s), small mesh, 2 s."""
    case = with_values(
        load_preset("pwr_reference"),
        scenario={"kind": "mass_flow_step", "time_s": 0.5, "flow_factor": FLOW_STEP_FACTOR},
        **SMALL,
        **{"numerics.end_time_s": 2.0, "numerics.time_step_s": 0.1},
    )
    return solve_transient(case)
