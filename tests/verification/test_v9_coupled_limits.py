"""V9 (coupled) — limiting cases of the steady solver (numerical verification)."""

import numpy as np

from radtherm.solver.steady import solve_steady
from tests.steady_case import LinearProvider, modified


def test_zero_power_uniform_inlet_temperature() -> None:
    res = solve_steady(modified(**{"operating.linear_heat_rate_avg_W_m": 0.0}))
    t_in = res.case.operating.inlet_temperature_K
    f = res.field
    for arr in (f.T_fuel_K, f.T_clad_K, f.T_bulk_K, f.T_wall_K, res.T_bulk_faces_K):
        assert np.max(np.abs(arr - t_in)) < 1e-9
    assert res.summary.energy_balance_rel_error == 0.0


def test_huge_h_wall_follows_bulk() -> None:
    # h = Nu k / D_h with Nu ∝ Pr^0.4 ∝ k^-0.4, so h ∝ k^0.6: k × 1e10 gives h × 1e6
    res = solve_steady(modified(), LinearProvider(scale_k=1.0e10))
    assert np.max(res.field.T_wall_K - res.field.T_bulk_K) < 1e-3
