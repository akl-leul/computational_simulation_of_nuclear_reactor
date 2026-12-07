"""V1 (fuel parabola), V2 (cladding log profile), gap ΔT and radial mesh convergence."""

import math

import numpy as np
import pytest

from tests.radial_case import analytic, grid_for, q3_reference, reference_case, solve

pytestmark = pytest.mark.verification

V_THRESHOLD = 0.005  # 0.5 %


def test_v1_fuel_profile_vs_analytical() -> None:
    case = reference_case()
    grid = grid_for(case)
    q3 = q3_reference(case)
    sol = solve(case, grid, q3)
    t_s = float(sol.T_fuel_surface_K[0])
    k_f = case.materials.fuel.conductivity_W_mK
    r_f = case.geometry.fuel_radius_m
    exact = t_s + q3 * r_f**2 / (4 * k_f) * (1 - (grid.r_fuel_m / r_f) ** 2)
    rise = exact[0] - t_s
    rel = np.max(np.abs(sol.T_fuel_K[0] - exact)) / rise
    assert rel < V_THRESHOLD
    assert rel < 1e-10  # the scheme is exact for uniform q''' (plan §3.3)


def test_v1b_full_slice_vs_analytical() -> None:
    case = reference_case()
    grid = grid_for(case)
    q3 = q3_reference(case)
    sol = solve(case, grid, q3)
    ana = analytic(case, q3)
    rise_fuel = ana.fuel_temperature_K(grid.r_fuel_m) - ana.T_bulk_K
    rise_clad = ana.clad_temperature_K(grid.r_clad_m) - ana.T_bulk_K
    rel_fuel = np.max(np.abs(sol.T_fuel_K[0] - ana.T_bulk_K - rise_fuel) / rise_fuel)
    rel_clad = np.max(np.abs(sol.T_clad_K[0] - ana.T_bulk_K - rise_clad) / rise_clad)
    assert max(rel_fuel, rel_clad) < V_THRESHOLD
    assert sol.T_wall_K[0] == pytest.approx(ana.T_wall_K, rel=1e-12)


def _clad_drop_error(n_clad: int) -> float:
    case = reference_case()
    q3 = q3_reference(case)
    sol = solve(case, grid_for(case, n_clad=n_clad), q3)
    ana = analytic(case, q3)
    num = float(sol.T_clad_inner_K[0] - sol.T_wall_K[0])
    exact = ana.T_clad_inner_K - ana.T_wall_K
    return abs(num - exact) / exact


def test_v2_clad_profile_vs_analytical() -> None:
    case = reference_case()
    grid = grid_for(case)
    q3 = q3_reference(case)
    sol = solve(case, grid, q3)
    ana = analytic(case, q3)
    drop = ana.T_clad_inner_K - ana.T_wall_K
    # profile relative to the numerical inner temperature, normalized by the clad ΔT
    shape_exact = ana.clad_temperature_K(grid.r_clad_m) - ana.T_clad_inner_K
    shape_num = sol.T_clad_K[0] - sol.T_clad_inner_K[0]
    assert np.max(np.abs(shape_num - shape_exact)) / drop < V_THRESHOLD
    assert _clad_drop_error(case.numerics.n_radial_clad) < V_THRESHOLD


def test_gap_temperature_drop() -> None:
    case = reference_case()
    sol = solve(case, grid_for(case), q3_reference(case))
    numerical = float(sol.T_fuel_surface_K[0] - sol.T_clad_inner_K[0])
    expected = 17.8e3 / (2 * math.pi * case.geometry.fuel_radius_m * 5700.0)
    assert numerical == pytest.approx(expected, rel=1e-10)


def test_mesh_convergence_clad() -> None:
    errors = [_clad_drop_error(n) for n in (4, 8, 16, 32)]
    # node spacing halves when the number of intervals doubles: use n-1 intervals
    intervals = [3, 7, 15, 31]
    orders = [
        math.log(errors[i] / errors[i + 1]) / math.log(intervals[i + 1] / intervals[i])
        for i in range(3)
    ]
    for order in orders:
        assert abs(order - 2.0) < 0.1, orders


@pytest.mark.parametrize("n_fuel", [3, 10, 30, 60])
def test_mesh_convergence_fuel_exact(n_fuel: int) -> None:
    case = reference_case()
    q3 = q3_reference(case)
    grid = grid_for(case, n_fuel=n_fuel)
    sol = solve(case, grid, q3)
    t_s = float(sol.T_fuel_surface_K[0])
    r_f = case.geometry.fuel_radius_m
    exact = t_s + q3 * r_f**2 / (4 * 3.0) * (1 - (grid.r_fuel_m / r_f) ** 2)
    assert np.max(np.abs(sol.T_fuel_K[0] - exact)) / (exact[0] - t_s) < 1e-10
