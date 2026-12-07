import math

import numpy as np
import pytest

from radtherm.solver.spatial_grid import make_radial_grid
from radtherm.utils.exceptions import PhysicsRangeError
from tests.radial_case import grid_for, reference_case


def test_grid_from_numerics() -> None:
    grid = grid_for(reference_case())
    assert (grid.n_fuel, grid.n_clad, grid.n_nodes) == (30, 8, 38)


def test_grid_volumes_tile() -> None:
    case = reference_case()
    g = case.geometry
    grid = grid_for(case)
    assert grid.fuel_volumes_m2.sum() == pytest.approx(math.pi * g.fuel_radius_m**2, rel=1e-14)
    assert grid.clad_volumes_m2.sum() == pytest.approx(
        math.pi * (g.clad_outer_radius_m**2 - g.clad_inner_radius_m**2), rel=1e-14
    )
    assert grid.r_fuel_m[0] == 0.0
    assert grid.r_fuel_m[-1] == g.fuel_radius_m
    assert grid.r_clad_m[0] == g.clad_inner_radius_m
    assert grid.r_clad_m[-1] == g.clad_outer_radius_m
    np.testing.assert_allclose(grid.fuel_faces_m, 0.5 * (grid.r_fuel_m[1:] + grid.r_fuel_m[:-1]))
    assert not grid.r_fuel_m.flags.writeable


@pytest.mark.parametrize(
    ("radii", "counts"),
    [
        ((4e-3, 3e-3, 5e-3), (5, 5)),
        ((0.0, 4.1e-3, 4.7e-3), (5, 5)),
        ((4e-3, 4.1e-3, 4.7e-3), (1, 5)),
    ],
)
def test_invalid_grid(radii: tuple[float, float, float], counts: tuple[int, int]) -> None:
    with pytest.raises(PhysicsRangeError):
        make_radial_grid(*radii, *counts)
