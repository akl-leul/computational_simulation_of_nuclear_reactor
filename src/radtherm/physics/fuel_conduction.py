"""Radial heat conduction in the UO₂ pellet (equation 3).

Owner: Geleta S. Jarso.

    ρ_f c_p,f ∂T/∂t = (1/r) ∂/∂r (k_f r ∂T/∂r) + q'''        dT/dr = 0 at r = 0

Finite-volume coefficients per unit axial length: the conductance between neighbouring nodes
across a face at radius r_face is G = 2π r_face k / Δr (W/(m·K)). With these, a uniform q'''
gives the exact parabolic profile at the nodes (see ``docs/theory.md`` §3).
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike, NDArray

from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["cylindrical_face_conductances", "fuel_face_conductances", "fuel_heat_sources"]

FloatArray = NDArray[np.float64]


def cylindrical_face_conductances(
    r_nodes_m: ArrayLike, r_faces_m: ArrayLike, conductivity_W_mK: float
) -> FloatArray:
    """Conductance per unit length between successive radial nodes, G = 2π r_face k / Δr.

    Args:
        r_nodes_m: Node radii (N,), strictly increasing (m).
        r_faces_m: Face radii between the nodes (N − 1,) (m).
        conductivity_W_mK: Thermal conductivity k (W/(m·K)), > 0.

    Returns:
        G for each face (N − 1,), W/(m·K).

    Raises:
        PhysicsRangeError: If k ≤ 0, the node spacing is not positive, or the shapes differ.
    """
    if not (math.isfinite(conductivity_W_mK) and conductivity_W_mK > 0.0):
        raise PhysicsRangeError(f"conductivity must be > 0 (got {conductivity_W_mK} W/(m·K))")
    nodes = np.asarray(r_nodes_m, dtype=np.float64)
    faces = np.asarray(r_faces_m, dtype=np.float64)
    spacing = np.diff(nodes)
    if faces.shape != spacing.shape:
        raise PhysicsRangeError("r_faces_m must have one entry fewer than r_nodes_m")
    if np.any(spacing <= 0.0):
        raise PhysicsRangeError("radial nodes must be strictly increasing")
    return 2.0 * math.pi * faces * conductivity_W_mK / spacing


def fuel_face_conductances(
    r_nodes_m: ArrayLike, r_faces_m: ArrayLike, k_fuel_W_mK: float
) -> FloatArray:
    """Fuel face conductances per unit length (eq. 3 flux term), W/(m·K)."""
    return cylindrical_face_conductances(r_nodes_m, r_faces_m, k_fuel_W_mK)


def fuel_heat_sources(volumes_m2: ArrayLike, q3_W_m3: ArrayLike) -> FloatArray:
    """Heat generated in each fuel control volume per unit length, q''' V (W/m).

    Args:
        volumes_m2: Fuel control volumes per unit length (N_f,), m³/m.
        q3_W_m3: Volumetric heat rate per slice (n,), W/m³, ≥ 0.

    Returns:
        Source array (n, N_f), W/m.
    """
    q3 = np.atleast_1d(np.asarray(q3_W_m3, dtype=np.float64))
    if not np.all(np.isfinite(q3)) or np.any(q3 < 0.0):
        raise PhysicsRangeError("volumetric heat rate must be finite and ≥ 0")
    return np.outer(q3, np.asarray(volumes_m2, dtype=np.float64))
