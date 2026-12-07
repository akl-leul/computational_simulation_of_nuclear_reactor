"""V8 — a constant-power transient converges to the steady solution (numerical verification)."""

import numpy as np

from radtherm.domain.fields import FieldState
from radtherm.solver.steady import solve_steady
from radtherm.solver.transient import solve_transient
from tests.steady_case import modified


def test_v8_from_uniform_state() -> None:
    case = modified(**{"numerics.end_time_s": 100.0})
    steady = solve_steady(case)
    m = steady.mesh
    t_in = case.operating.inlet_temperature_K
    uniform = FieldState(
        mesh=m,
        time_s=0.0,
        T_fuel_K=np.full((m.n_axial, m.n_fuel), t_in),
        T_clad_K=np.full((m.n_axial, m.n_clad), t_in),
        T_bulk_K=np.full(m.n_axial, t_in),
        T_wall_K=np.full(m.n_axial, t_in),
    )
    res = solve_transient(case, initial_state=uniform)
    for got, ref in (
        (res.T_fuel_K[-1], steady.field.T_fuel_K),
        (res.T_clad_K[-1], steady.field.T_clad_K),
        (res.T_bulk_K[-1], steady.field.T_bulk_K),
    ):
        assert np.max(np.abs(got - ref)) < 0.1


def test_v8_steady_is_fixed_point() -> None:
    case = modified(**{"numerics.end_time_s": 10.0})
    res = solve_transient(case)
    assert np.max(np.abs(res.T_fuel_K - res.T_fuel_K[0])) < 1e-8
    assert np.max(np.abs(res.T_bulk_K - res.T_bulk_K[0])) < 1e-8
