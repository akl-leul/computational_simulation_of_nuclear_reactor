"""Shared service-level results (solved once per session); fixtures are registered in conftest."""

from __future__ import annotations

import pytest

from radtherm.services.parameters import case_values, validate
from radtherm.services.presets import PresetService
from radtherm.services.simulation_service import SimulationService
from radtherm.services.types import RadthermCase, SteadyResult, TransientResult

SHORT_TRANSIENT = {
    "scenario.kind": "power_step",
    "power_step:scenario.time_s": 1.0,
    "power_step:scenario.power_factor": 1.1,
    "numerics.time_step_s": 0.5,
    "numerics.end_time_s": 3.0,
}


def short_transient_case(base: RadthermCase) -> RadthermCase:
    """The reference case with a 3 s power step (built through the GUI's validation path)."""
    values = case_values(base) | SHORT_TRANSIENT
    case = validate(values, base).case
    assert case is not None
    return case


@pytest.fixture(scope="session")
def reference_case() -> RadthermCase:
    return PresetService().load("pwr_reference")


@pytest.fixture(scope="session")
def steady_result(reference_case: RadthermCase) -> SteadyResult:
    result = SimulationService().run(reference_case, "steady", run_id="test-steady")
    assert isinstance(result, SteadyResult)
    return result


@pytest.fixture(scope="session")
def transient_result(reference_case: RadthermCase) -> TransientResult:
    case = short_transient_case(reference_case)
    result = SimulationService().run(case, "transient", run_id="test-transient")
    assert isinstance(result, TransientResult)
    return result
