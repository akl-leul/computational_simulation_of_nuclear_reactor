"""1D coolant energy equation, steady form (eq. 7).

Owner: Imran N. Abajebal.

Steady, flow in +z:  ṁ c_p dT_b/dz = h P_w (T_w − T_b) = q'_wall(z).

First-order upwind (donor-cell) finite volume over cell i with faces z_i, z_{i+1}:

    ṁ c_p,i (T_{i+½} − T_{i−½}) = Q_i,      T_{½} = T_in,      T_b,i = T_{i+½}

where Q_i (W) is the heat transferred from the wall to the coolant in cell i. The face
temperatures are exact whenever Q_i is the exact cell heat; the cell (donor) values carry the
outlet-face value and are first-order accurate at the cell centres. Validity: single-phase
liquid (T_b < T_sat), ṁ > 0.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from radtherm.domain._arrays import FloatArray
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["CoolantMarch", "coolant_march", "enthalpy_rise_W"]


@dataclass(frozen=True, eq=False)
class CoolantMarch:
    """Result of a steady coolant march.

    Attributes:
        T_faces_K: Bulk temperature at the n + 1 axial faces (K).
        T_cells_K: Donor-cell bulk temperature of the n cells, = outlet face value (K).
    """

    T_faces_K: FloatArray
    T_cells_K: FloatArray

    @property
    def T_outlet_K(self) -> float:
        """Channel outlet bulk temperature (K)."""
        return float(self.T_faces_K[-1])


def coolant_march(
    inlet_temperature_K: float,
    mass_flow_kg_s: float,
    specific_heat_J_kgK: ArrayLike,
    cell_heat_W: ArrayLike,
    *,
    saturation_temperature_K: float | None = None,
) -> CoolantMarch:
    """March the steady coolant energy balance upward through the n axial cells (eq. 7).

    Args:
        inlet_temperature_K: T_in (K), > 0.
        mass_flow_kg_s: ṁ (kg/s), > 0.
        specific_heat_J_kgK: c_p per cell (scalar or (n,)), > 0.
        cell_heat_W: Heat added to the coolant in each cell Q_i (n,), W (may be negative).
        saturation_temperature_K: If given, any bulk temperature ≥ T_sat raises.

    Raises:
        PhysicsRangeError: On invalid inputs or if the coolant reaches saturation.
    """
    q = np.atleast_1d(np.asarray(cell_heat_W, dtype=np.float64))
    if q.ndim != 1 or q.size < 1 or not np.all(np.isfinite(q)):
        raise PhysicsRangeError("cell heat must be a finite 1-D array with at least one cell")
    try:
        cp = np.broadcast_to(np.asarray(specific_heat_J_kgK, dtype=np.float64), q.shape)
    except ValueError as exc:
        raise PhysicsRangeError(f"specific heat does not match {q.size} cells") from exc
    if not (np.all(np.isfinite(cp)) and np.all(cp > 0.0)):
        raise PhysicsRangeError("specific heat must be finite and > 0")
    if not (np.isfinite(mass_flow_kg_s) and mass_flow_kg_s > 0.0):
        raise PhysicsRangeError(f"mass flow must be > 0 (got {mass_flow_kg_s} kg/s)")
    if not (np.isfinite(inlet_temperature_K) and inlet_temperature_K > 0.0):
        raise PhysicsRangeError(f"inlet temperature must be > 0 K (got {inlet_temperature_K})")

    faces = np.empty(q.size + 1)
    faces[0] = inlet_temperature_K
    faces[1:] = inlet_temperature_K + np.cumsum(q / (mass_flow_kg_s * cp))
    if np.any(faces <= 0.0):
        raise PhysicsRangeError("coolant temperature dropped to ≤ 0 K (non-physical cooling)")
    if saturation_temperature_K is not None and np.any(faces >= saturation_temperature_K):
        z = int(np.argmax(faces >= saturation_temperature_K))
        raise PhysicsRangeError(
            f"coolant bulk temperature reaches saturation ({saturation_temperature_K:.2f} K) at "
            f"face {z}: boiling is outside the single-phase model"
        )
    faces.setflags(write=False)
    cells = faces[1:].copy()
    cells.setflags(write=False)
    return CoolantMarch(T_faces_K=faces, T_cells_K=cells)


def enthalpy_rise_W(
    mass_flow_kg_s: float, specific_heat_J_kgK: ArrayLike, T_faces_K: ArrayLike
) -> float:
    """Convected power Σ ṁ c_p,i (T_{i+½} − T_{i−½}) (W), the steady energy-balance term."""
    faces = np.asarray(T_faces_K, dtype=np.float64)
    cp = np.broadcast_to(np.asarray(specific_heat_J_kgK, dtype=np.float64), (faces.size - 1,))
    return float(np.sum(mass_flow_kg_s * cp * np.diff(faces)))
