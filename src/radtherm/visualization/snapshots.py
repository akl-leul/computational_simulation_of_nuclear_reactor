"""Pick the temperature field to draw: a steady field or the nearest transient snapshot.

No interpolation: figures show a computed slice / snapshot and state which one (plan Q4).

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

import numpy as np

from radtherm.domain.fields import FieldState
from radtherm.domain.mesh import Mesh
from radtherm.domain.results import SteadyResult, TransientResult

__all__ = ["Result", "axial_index", "field_at", "hottest_slice"]

Result = SteadyResult | TransientResult


def field_at(result: Result, time_s: float | None = None) -> FieldState:
    """Temperature field of a steady result, or the transient snapshot nearest ``time_s``.

    Args:
        result: Steady or transient result.
        time_s: Requested time (s); ignored for steady results; default the last snapshot.

    Raises:
        ValueError: If ``time_s`` lies outside the stored snapshot times.
    """
    if isinstance(result, SteadyResult):
        return result.field
    times = result.times_s
    if time_s is None:
        i = times.size - 1
    else:
        if not times[0] <= time_s <= times[-1]:
            raise ValueError(
                f"time_s = {time_s:g} s is outside the stored snapshots "
                f"[{times[0]:g}, {times[-1]:g}] s"
            )
        i = int(np.argmin(np.abs(times - time_s)))
    return FieldState(
        mesh=result.mesh,
        time_s=float(times[i]),
        T_fuel_K=result.T_fuel_K[i],
        T_clad_K=result.T_clad_K[i],
        T_bulk_K=result.T_bulk_K[i],
        T_wall_K=result.T_wall_K[i],
    )


def axial_index(mesh: Mesh, z_m: float) -> int:
    """Index of the axial cell whose centre is nearest ``z_m``.

    Raises:
        ValueError: If ``z_m`` lies outside the heated length [0, L].
    """
    z0, z1 = float(mesh.z_faces_m[0]), float(mesh.z_faces_m[-1])
    if not z0 <= z_m <= z1:
        raise ValueError(f"z_m = {z_m:g} m is outside the heated length [{z0:g}, {z1:g}] m")
    return int(np.argmin(np.abs(mesh.z_m - z_m)))


def hottest_slice(field: FieldState) -> int:
    """Index of the slice with the highest fuel centreline temperature."""
    return int(np.argmax(field.T_fuel_K[:, 0]))
