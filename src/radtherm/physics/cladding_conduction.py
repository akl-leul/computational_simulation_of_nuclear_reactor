"""Radial heat conduction in the Zircaloy cladding (equation 5).

Owner: Geleta S. Jarso.

    ρ_c c_p,c ∂T/∂t = (1/r) ∂/∂r (k_c r ∂T/∂r)        (no heat source)

At steady state the exact profile is logarithmic, with ΔT = q' ln(r_co/r_ci) / (2π k_c).
The finite-volume face conductance G = 2π r_face k_c / Δr is second-order accurate for it.
"""

from __future__ import annotations

import math

from numpy.typing import ArrayLike

from radtherm.physics.fuel_conduction import FloatArray, cylindrical_face_conductances
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["clad_face_conductances", "clad_temperature_drop"]


def clad_face_conductances(
    r_nodes_m: ArrayLike, r_faces_m: ArrayLike, k_clad_W_mK: float
) -> FloatArray:
    """Cladding face conductances per unit length (eq. 5 flux term), W/(m·K)."""
    return cylindrical_face_conductances(r_nodes_m, r_faces_m, k_clad_W_mK)


def clad_temperature_drop(
    q_lin_W_m: float, clad_inner_radius_m: float, clad_outer_radius_m: float, k_clad_W_mK: float
) -> float:
    """Exact steady temperature drop across the cladding, q' ln(r_co/r_ci)/(2π k_c) (K).

    Validity: steady state, constant k_c, no heat source in the cladding.
    """
    if not 0.0 < clad_inner_radius_m < clad_outer_radius_m or k_clad_W_mK <= 0.0:
        raise PhysicsRangeError("need 0 < r_ci < r_co and k_c > 0")
    return (
        q_lin_W_m
        * math.log(clad_outer_radius_m / clad_inner_radius_m)
        / (2.0 * math.pi * k_clad_W_mK)
    )
