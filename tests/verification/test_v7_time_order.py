"""V7 — time-step refinement: backward Euler is first order (numerical verification).

Δt = 0.2 / 0.1 / 0.05 / 0.025 s (the asymptotic range; Δt = 0.4 s is pre-asymptotic, see the
Phase 06 report). Order from successive differences of T at t = 5 s.
"""

import math

import numpy as np
import pytest

from radtherm.solver.transient import solve_transient
from tests.steady_case import modified

DTS = (0.2, 0.1, 0.05, 0.025)


@pytest.mark.parametrize(
    "scenario",
    [
        {"kind": "power_step", "time_s": 0.0, "power_factor": 1.2},
        {"kind": "mass_flow_step", "time_s": 0.0, "flow_factor": 0.8},
    ],
    ids=lambda s: s["kind"],
)
def test_v7_time_order(scenario: dict[str, object]) -> None:
    values = []
    for dt in DTS:
        case = modified(
            scenario=scenario, **{"numerics.time_step_s": dt, "numerics.end_time_s": 5.0}
        )
        res = solve_transient(case)
        values.append((float(np.max(res.T_fuel_K[-1, :, 0])), float(res.T_bulk_K[-1, -1])))
    v = np.array(values)
    d = np.diff(v, axis=0)
    for col in range(2):
        orders = [math.log2(d[i, col] / d[i + 1, col]) for i in range(len(DTS) - 2)]
        assert all(0.9 < p < 1.1 for p in orders), orders
