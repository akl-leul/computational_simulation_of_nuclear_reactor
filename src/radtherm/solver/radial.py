"""Steady radial conduction solve for one or many axial slices (equations 3–5).

Owner: Mulisa T. Chali.

Given q''', h and T_b per slice, solve fuel + gap + cladding temperatures with one sparse
solve. Axial conduction in the solids is neglected (1.5D model).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike
from scipy.sparse.linalg import spsolve

from radtherm.config.materials import Materials
from radtherm.domain._arrays import FloatArray, freeze_array, set_frozen_attr
from radtherm.solver.assembly import assemble_radial_steady, prepare_inputs
from radtherm.solver.spatial_grid import RadialGrid

__all__ = ["RadialSolution", "solve_radial_steady"]


@dataclass(frozen=True, eq=False)
class RadialSolution:
    """Steady radial temperatures for n slices.

    Attributes:
        grid: The radial grid.
        T_fuel_K: Fuel node temperatures (n, N_f), K.
        T_clad_K: Cladding node temperatures (n, N_c), K.
        q3_W_m3, h_W_m2K, T_bulk_K: The slice inputs (n,).
    """

    grid: RadialGrid
    T_fuel_K: FloatArray
    T_clad_K: FloatArray
    q3_W_m3: FloatArray
    h_W_m2K: FloatArray
    T_bulk_K: FloatArray

    def __post_init__(self) -> None:
        n = int(np.size(self.q3_W_m3))
        shapes = {
            "T_fuel_K": (n, self.grid.n_fuel),
            "T_clad_K": (n, self.grid.n_clad),
            "q3_W_m3": (n,),
            "h_W_m2K": (n,),
            "T_bulk_K": (n,),
        }
        for name, shape in shapes.items():
            set_frozen_attr(self, name, freeze_array(name, getattr(self, name), shape))

    @property
    def n_slices(self) -> int:
        """Number of slices n."""
        return int(self.q3_W_m3.size)

    @property
    def T_centre_K(self) -> FloatArray:
        """Fuel centreline temperature (n,), K."""
        return self.T_fuel_K[:, 0]

    @property
    def T_fuel_surface_K(self) -> FloatArray:
        """Fuel surface temperature T_fs (n,), K."""
        return self.T_fuel_K[:, -1]

    @property
    def T_clad_inner_K(self) -> FloatArray:
        """Cladding inner-surface temperature T_ci (n,), K."""
        return self.T_clad_K[:, 0]

    @property
    def T_wall_K(self) -> FloatArray:
        """Cladding outer-wall temperature T_co = T_w (n,), K."""
        return self.T_clad_K[:, -1]

    @property
    def wall_heat_flux_W_m2(self) -> FloatArray:
        """Convective wall heat flux q'' = h (T_w − T_b) (n,), W/m²."""
        return self.h_W_m2K * (self.T_wall_K - self.T_bulk_K)

    @property
    def linear_power_W_m(self) -> FloatArray:
        """Linear heat rate generated in the slice, q' = π R_f² q''' (n,), W/m."""
        return math.pi * self.grid.fuel_radius_m**2 * self.q3_W_m3


def solve_radial_steady(
    grid: RadialGrid,
    materials: Materials,
    q3_W_m3: ArrayLike,
    h_W_m2K: ArrayLike,
    T_bulk_K: ArrayLike,
) -> RadialSolution:
    """Solve steady radial conduction in fuel, gap and cladding for n slices.

    Args:
        grid: Radial grid.
        materials: Materials (k_f, k_c and h_gap are used).
        q3_W_m3: Volumetric heat rate per slice (scalar or (n,)), W/m³, ≥ 0.
        h_W_m2K: Convective coefficient at the cladding outer wall per slice, W/(m²·K), > 0.
        T_bulk_K: Coolant bulk temperature per slice, K.

    Returns:
        The radial solution.

    Raises:
        PhysicsRangeError: For invalid inputs.
    """
    q3, h, t_b = prepare_inputs(q3_W_m3, h_W_m2K, T_bulk_K)
    matrix, rhs = assemble_radial_steady(grid, materials, q3, h, t_b)
    temps = np.asarray(spsolve(matrix.tocsc(), rhs), dtype=np.float64).reshape(
        q3.size, grid.n_nodes
    )
    return RadialSolution(
        grid=grid,
        T_fuel_K=temps[:, : grid.n_fuel],
        T_clad_K=temps[:, grid.n_fuel :],
        q3_W_m3=q3,
        h_W_m2K=h,
        T_bulk_K=t_b,
    )
