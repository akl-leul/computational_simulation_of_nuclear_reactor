"""Computational mesh container.

Owner: Mulisa T. Chali. The mesh is *built* by ``solver.spatial_grid`` (Phase 03/05); this
module only defines the validated, immutable container.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from radtherm.domain._arrays import FloatArray, freeze_array, set_frozen_attr

__all__ = ["Mesh"]


def _check_increasing(name: str, arr: FloatArray) -> None:
    if arr.size > 1 and not np.all(np.diff(arr) > 0.0):
        raise ValueError(f"{name} must be strictly increasing")


@dataclass(frozen=True, eq=False)
class Mesh:
    """Radial node positions in fuel and cladding, and axial cell centres/faces (m).

    Attributes:
        r_fuel_m: Fuel radial node positions, shape (N_f,).
        r_clad_m: Cladding radial node positions, shape (N_c,).
        z_m: Axial cell centres, shape (N_z,).
        z_faces_m: Axial cell faces, shape (N_z + 1,).
    """

    r_fuel_m: FloatArray
    r_clad_m: FloatArray
    z_m: FloatArray
    z_faces_m: FloatArray

    def __post_init__(self) -> None:
        sizes = {
            "r_fuel_m": np.size(self.r_fuel_m),
            "r_clad_m": np.size(self.r_clad_m),
            "z_m": np.size(self.z_m),
        }
        for name, size in sizes.items():
            if size < 1:
                raise ValueError(f"{name} must contain at least one node")
            arr = freeze_array(name, getattr(self, name), (int(size),))
            _check_increasing(name, arr)
            set_frozen_attr(self, name, arr)
        faces = freeze_array("z_faces_m", self.z_faces_m, (self.n_axial + 1,))
        _check_increasing("z_faces_m", faces)
        set_frozen_attr(self, "z_faces_m", faces)
        if not np.all((faces[:-1] < self.z_m) & (self.z_m < faces[1:])):
            raise ValueError("each z_m cell centre must lie between its two z_faces_m")
        if self.r_fuel_m[-1] >= self.r_clad_m[0]:
            raise ValueError("fuel nodes must lie inside the cladding nodes (r_fuel < r_clad)")

    @property
    def n_fuel(self) -> int:
        """Number of fuel radial nodes N_f."""
        return int(self.r_fuel_m.size)

    @property
    def n_clad(self) -> int:
        """Number of cladding radial nodes N_c."""
        return int(self.r_clad_m.size)

    @property
    def n_axial(self) -> int:
        """Number of axial cells N_z."""
        return int(np.size(self.z_m))
