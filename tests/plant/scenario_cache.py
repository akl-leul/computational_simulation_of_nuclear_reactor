"""Run each bundled scenario at most once per test session (they take seconds to a minute)."""

from __future__ import annotations

from functools import cache

from radtherm.plant.config import load_plant_config
from radtherm.plant.scenarios import ScenarioResult, load_scenario, run_scenario

CFG = load_plant_config()


@cache
def scenario_result(stem: str) -> ScenarioResult:
    """The result of a bundled scenario (cached)."""
    return run_scenario(load_scenario(stem), CFG)


def trip_time_s(result: ScenarioResult) -> float | None:
    """Simulated time of the first recorded sample with a trip cause."""
    for t, cause in zip(result.times_s, result.trip_causes, strict=True):
        if cause:
            return t
    return None
