import math
import time

import numpy as np
import pytest

from radtherm.physics.cladding_conduction import clad_temperature_drop
from radtherm.physics.fuel_conduction import cylindrical_face_conductances, fuel_heat_sources
from radtherm.physics.gap_heat_transfer import (
    gap_conductance_per_length,
    gap_heat_flow_per_length,
    gap_temperature_drop,
)
from radtherm.solver.assembly import assemble_radial_steady
from radtherm.solver.radial import solve_radial_steady
from radtherm.utils.exceptions import PhysicsRangeError
from tests.radial_case import H_ILLUSTRATIVE, T_BULK, grid_for, q3_reference, reference_case, solve


def test_gap_functions() -> None:
    g = gap_conductance_per_length(4.096e-3, 5700.0)
    assert g == pytest.approx(2 * math.pi * 4.096e-3 * 5700.0, rel=1e-15)
    assert gap_temperature_drop(17800.0, 4.096e-3, 5700.0) == pytest.approx(17800.0 / g)
    assert gap_heat_flow_per_length(700.0, 600.0, 4.096e-3, 5700.0) == pytest.approx(100.0 * g)
    for bad in ((0.0, 5700.0), (4e-3, 0.0), (4e-3, float("inf"))):
        with pytest.raises(PhysicsRangeError):
            gap_conductance_per_length(*bad)


def test_clad_drop_function() -> None:
    expected = 17800.0 * math.log(4.75 / 4.18) / (2 * math.pi * 17.0)
    assert clad_temperature_drop(17800.0, 4.18e-3, 4.75e-3, 17.0) == pytest.approx(expected)
    with pytest.raises(PhysicsRangeError):
        clad_temperature_drop(1.0, 4.75e-3, 4.18e-3, 17.0)


def test_face_conductance_errors() -> None:
    with pytest.raises(PhysicsRangeError):
        cylindrical_face_conductances([0.0, 1.0], [0.5], 0.0)
    with pytest.raises(PhysicsRangeError):
        cylindrical_face_conductances([0.0, 1.0, 2.0], [0.5], 1.0)
    with pytest.raises(PhysicsRangeError):
        cylindrical_face_conductances([0.0, 0.0], [0.0], 1.0)
    with pytest.raises(PhysicsRangeError):
        fuel_heat_sources([1.0], [-1.0])


def test_energy_conservation() -> None:
    case = reference_case()
    sol = solve(case, grid_for(case), q3_reference(case))
    wall_flow = 2 * math.pi * case.geometry.clad_outer_radius_m * sol.wall_heat_flux_W_m2
    assert wall_flow[0] == pytest.approx(17.8e3, rel=1e-12)
    assert sol.linear_power_W_m[0] == pytest.approx(17.8e3, rel=1e-14)


def test_matrix_symmetric_and_sparse() -> None:
    case = reference_case()
    grid = grid_for(case)
    n_slices = 4
    matrix, rhs = assemble_radial_steady(
        grid,
        case.materials,
        np.full(n_slices, 1e8),
        np.full(n_slices, 3e4),
        np.full(n_slices, 560.0),
    )
    n = grid.n_nodes * n_slices
    assert matrix.shape == (n, n)
    assert rhs.shape == (n,)
    assert abs(matrix - matrix.T).max() == 0.0
    assert matrix.nnz == n_slices * (3 * grid.n_nodes - 2)
    # blocks are decoupled
    dense = matrix.toarray()
    assert dense[grid.n_nodes - 1, grid.n_nodes] == 0.0
    assert np.all(np.linalg.eigvalsh(dense) > 0.0)


def test_vectorized_matches_single() -> None:
    case = reference_case()
    grid = grid_for(case)
    rng = np.random.default_rng(7)
    q3 = rng.uniform(0.0, 5e8, 50)
    h = rng.uniform(1e4, 6e4, 50)
    t_b = rng.uniform(560.0, 600.0, 50)
    together = solve_radial_steady(grid, case.materials, q3, h, t_b)
    for i in range(50):
        single = solve_radial_steady(grid, case.materials, q3[i], h[i], t_b[i])
        np.testing.assert_allclose(together.T_fuel_K[i], single.T_fuel_K[0], atol=1e-9)
        np.testing.assert_allclose(together.T_clad_K[i], single.T_clad_K[0], atol=1e-9)


def test_solution_accessors() -> None:
    case = reference_case()
    sol = solve(case, grid_for(case), q3_reference(case))
    assert sol.n_slices == 1
    assert sol.T_centre_K[0] > sol.T_fuel_surface_K[0] > sol.T_clad_inner_K[0]
    assert sol.T_clad_inner_K[0] > sol.T_wall_K[0] > T_BULK
    assert not sol.T_fuel_K.flags.writeable


@pytest.mark.parametrize(
    ("q3", "h", "t_b"),
    [
        (-1.0, H_ILLUSTRATIVE, T_BULK),
        (1e8, 0.0, T_BULK),
        (1e8, H_ILLUSTRATIVE, 0.0),
        (float("nan"), H_ILLUSTRATIVE, T_BULK),
        (np.ones(3), np.ones(2), T_BULK),
        (np.ones((2, 2)), H_ILLUSTRATIVE, T_BULK),
    ],
)
def test_invalid_inputs(q3: object, h: object, t_b: object) -> None:
    case = reference_case()
    with pytest.raises(PhysicsRangeError):
        solve_radial_steady(grid_for(case), case.materials, q3, h, t_b)  # type: ignore[arg-type]


@pytest.mark.slow
def test_performance() -> None:
    case = reference_case()
    grid = grid_for(case)
    q3 = np.full(50, q3_reference(case))
    solve_radial_steady(grid, case.materials, q3, H_ILLUSTRATIVE, T_BULK)  # warm-up
    start = time.perf_counter()
    for _ in range(20):
        solve_radial_steady(grid, case.materials, q3, H_ILLUSTRATIVE, T_BULK)
    elapsed = (time.perf_counter() - start) / 20
    print(f"\n50-slice radial solve: {elapsed * 1e3:.2f} ms")
    assert elapsed < 0.05
