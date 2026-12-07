"""Radial (and, from Phase 05, axial) computational grids.

Owner: Mulisa T. Chali.

Radial grid: vertex-centred finite volumes. Fuel nodes run uniformly from r = 0 to r = R_f, and
cladding nodes uniformly from r_ci to r_co. Faces sit midway between nodes; the first and last
node of each region own a half cell. Per unit axial length, a node's control volume is
π(r₊² − r₋²), so the volumes tile the pellet and the cladding exactly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from radtherm.config.geometry import Geometry
from radtherm.config.numerics import Numerics
from radtherm.domain._arrays import FloatArray, freeze_array, set_frozen_attr
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["RadialGrid", "build_radial_grid", "make_radial_grid"]

_MIN_NODES = 2


def _region(r_in: float, r_out: float, n: int) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Nodes, interior faces and control volumes (per unit length) of one annular region."""
    nodes = np.linspace(r_in, r_out, n)
    faces = 0.5 * (nodes[:-1] + nodes[1:])
    bounds = np.concatenate(([r_in], faces, [r_out]))
    volumes = math.pi * (bounds[1:] ** 2 - bounds[:-1] ** 2)
    return nodes, faces, volumes


@dataclass(frozen=True, eq=False)
class RadialGrid:
    """Radial nodes, faces and control volumes for fuel and cladding.

    Attributes:
        fuel_radius_m: R_f (m).
        clad_inner_radius_m: r_ci (m).
        clad_outer_radius_m: r_co (m).
        r_fuel_m: Fuel node radii (N_f,), from 0 to R_f.
        r_clad_m: Cladding node radii (N_c,), from r_ci to r_co.
        fuel_faces_m: Interior fuel face radii (N_f − 1,).
        clad_faces_m: Interior cladding face radii (N_c − 1,).
        fuel_volumes_m2: Fuel control volumes per unit length (N_f,), m³/m.
        clad_volumes_m2: Cladding control volumes per unit length (N_c,), m³/m.
    """

    fuel_radius_m: float
    clad_inner_radius_m: float
    clad_outer_radius_m: float
    r_fuel_m: FloatArray
    r_clad_m: FloatArray
    fuel_faces_m: FloatArray
    clad_faces_m: FloatArray
    fuel_volumes_m2: FloatArray
    clad_volumes_m2: FloatArray

    def __post_init__(self) -> None:
        for name in (
            "r_fuel_m",
            "r_clad_m",
            "fuel_faces_m",
            "clad_faces_m",
            "fuel_volumes_m2",
            "clad_volumes_m2",
        ):
            arr = getattr(self, name)
            set_frozen_attr(self, name, freeze_array(name, arr, np.shape(arr)))

    @property
    def n_fuel(self) -> int:
        """Number of fuel nodes N_f."""
        return int(self.r_fuel_m.size)

    @property
    def n_clad(self) -> int:
        """Number of cladding nodes N_c."""
        return int(self.r_clad_m.size)

    @property
    def n_nodes(self) -> int:
        """Unknowns per axial slice, N_f + N_c."""
        return self.n_fuel + self.n_clad


def make_radial_grid(
    fuel_radius_m: float,
    clad_inner_radius_m: float,
    clad_outer_radius_m: float,
    n_fuel: int,
    n_clad: int,
) -> RadialGrid:
    """Build a radial grid from explicit radii and node counts.

    Raises:
        PhysicsRangeError: If the radii are not 0 < R_f < r_ci < r_co or a count is below 2.
    """
    if not 0.0 < fuel_radius_m < clad_inner_radius_m < clad_outer_radius_m:
        raise PhysicsRangeError("radii must satisfy 0 < R_f < r_ci < r_co")
    if n_fuel < _MIN_NODES or n_clad < _MIN_NODES:
        raise PhysicsRangeError(f"each region needs at least {_MIN_NODES} radial nodes")
    r_f, f_faces, f_vol = _region(0.0, fuel_radius_m, n_fuel)
    r_c, c_faces, c_vol = _region(clad_inner_radius_m, clad_outer_radius_m, n_clad)
    return RadialGrid(
        fuel_radius_m=fuel_radius_m,
        clad_inner_radius_m=clad_inner_radius_m,
        clad_outer_radius_m=clad_outer_radius_m,
        r_fuel_m=r_f,
        r_clad_m=r_c,
        fuel_faces_m=f_faces,
        clad_faces_m=c_faces,
        fuel_volumes_m2=f_vol,
        clad_volumes_m2=c_vol,
    )


def build_radial_grid(geometry: Geometry, numerics: Numerics) -> RadialGrid:
    """Radial grid for a case's geometry and mesh settings."""
    return make_radial_grid(
        geometry.fuel_radius_m,
        geometry.clad_inner_radius_m,
        geometry.clad_outer_radius_m,
        numerics.n_radial_fuel,
        numerics.n_radial_clad,
    )
