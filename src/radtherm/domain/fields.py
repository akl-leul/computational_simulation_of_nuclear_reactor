"""Temperature field snapshot.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from radtherm.domain._arrays import FloatArray, freeze_array, set_frozen_attr
from radtherm.domain.mesh import Mesh

__all__ = ["FieldState"]


@dataclass(frozen=True, eq=False)
class FieldState:
    """Temperatures of all regions at one instant (K).

    Attributes:
        mesh: The mesh the arrays refer to.
        time_s: Simulation time (s); 0 for steady state.
        T_fuel_K: Fuel temperatures, shape (N_z, N_f).
        T_clad_K: Cladding temperatures, shape (N_z, N_c).
        T_bulk_K: Coolant bulk temperature per axial cell, shape (N_z,).
        T_wall_K: Cladding outer-wall temperature per axial cell, shape (N_z,).
    """

    mesh: Mesh
    time_s: float
    T_fuel_K: FloatArray
    T_clad_K: FloatArray
    T_bulk_K: FloatArray
    T_wall_K: FloatArray

    def __post_init__(self) -> None:
        m = self.mesh
        if not np.isfinite(self.time_s):
            raise ValueError("time_s must be finite")
        shapes = {
            "T_fuel_K": (m.n_axial, m.n_fuel),
            "T_clad_K": (m.n_axial, m.n_clad),
            "T_bulk_K": (m.n_axial,),
            "T_wall_K": (m.n_axial,),
        }
        for name, shape in shapes.items():
            set_frozen_attr(self, name, freeze_array(name, getattr(self, name), shape))
