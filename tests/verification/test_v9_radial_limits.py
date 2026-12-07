"""V9 limiting cases for the radial solve."""

import math

import numpy as np
import pytest

from tests.radial_case import T_BULK, grid_for, q3_reference, reference_case, solve, with_gap

pytestmark = pytest.mark.verification


def test_v9a_zero_power_uniform() -> None:
    case = reference_case()
    sol = solve(case, grid_for(case), 0.0)
    assert np.max(np.abs(sol.T_fuel_K - T_BULK)) < 1e-9
    assert np.max(np.abs(sol.T_clad_K - T_BULK)) < 1e-9


def test_v9b_infinite_h() -> None:
    case = reference_case()
    h = 1e12
    sol = solve(case, grid_for(case), q3_reference(case), h=h)
    film = float(sol.T_wall_K[0] - T_BULK)
    assert film < 1e-5
    assert film == pytest.approx(
        17.8e3 / (2 * math.pi * case.geometry.clad_outer_radius_m * h), rel=1e-4
    )


def test_v9c_infinite_gap_conductance() -> None:
    case = reference_case()
    sol = solve(case, grid_for(case), q3_reference(case), materials=with_gap(case, 1e12))
    assert float(sol.T_fuel_surface_K[0] - sol.T_clad_inner_K[0]) < 1e-5
