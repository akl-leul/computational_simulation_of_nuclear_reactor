"""Prescribed radial velocity profiles over the subchannel (visual only, not CFD).

The solver is 1D in the coolant: it gives the mean axial velocity u(z). For the particle
animation the local speed is ``u(z) · φ(η)``. η is a wall coordinate across the subchannel:

    η = (r − r_co) / (r_box(θ) − r_co) ∈ [0, 1],

with η = 0 on the clad surface and η = 1 on the square subchannel boundary, a symmetry line
where the speed is largest. The shape is prescribed from the computed regime:

- turbulent (and transitional, Phase 11 Q1): 1/7 power law, φ = c_t · η^(1/7);
- laminar: parabola, φ = c_l · (2η − η²).

c_t and c_l make the area mean of φ over the subchannel exactly 1. The mean particle then moves
at u(z), and the ensemble carries the computed flow rate.

Owner: Siyam S. Buzuneh · Imran N. Abajebal (profiles).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

__all__ = [
    "POWER_LAW_EXPONENT",
    "ProfileConstants",
    "box_radius",
    "profile_constants",
    "profile_factor",
    "uses_power_law",
    "wall_coordinate",
]

POWER_LAW_EXPONENT = 1.0 / 7.0
"""Exponent of the turbulent power-law profile."""
_QUADRATURE_POINTS = 64
"""Gauss–Legendre points per octant for the θ integral (the integrand is smooth there)."""
_ETA_MOMENT_POWER = (1.0 / (1.0 + POWER_LAW_EXPONENT), 1.0 / (2.0 + POWER_LAW_EXPONENT))
"""∫₀¹ η^(1/7) dη and ∫₀¹ η^(1/7)·η dη."""
_ETA_MOMENT_PARABOLA = (2.0 / 3.0, 5.0 / 12.0)
"""∫₀¹ (2η − η²) dη and ∫₀¹ (2η − η²)·η dη."""


def box_radius(theta: ArrayLike, pitch_m: float) -> NDArray[np.float64]:
    """Distance from the rod axis to the square subchannel boundary at angle θ (m)."""
    th = np.asarray(theta, dtype=np.float64)
    return np.asarray(
        (pitch_m / 2.0) / np.maximum(np.abs(np.cos(th)), np.abs(np.sin(th))), dtype=np.float64
    )


def wall_coordinate(
    r: ArrayLike, theta: ArrayLike, clad_outer_radius_m: float, pitch_m: float
) -> NDArray[np.float64]:
    """η = (r − r_co) / (r_box(θ) − r_co), clipped to [0, 1]."""
    rb = box_radius(theta, pitch_m)
    eta = (np.asarray(r, dtype=np.float64) - clad_outer_radius_m) / (rb - clad_outer_radius_m)
    return np.asarray(np.clip(eta, 0.0, 1.0), dtype=np.float64)


def uses_power_law(regime: str) -> bool:
    """True for the 1/7 power law (turbulent and transitional), False for the parabola."""
    return regime != "laminar"


@dataclass(frozen=True)
class ProfileConstants:
    """Normalisation constants of the two shapes for one subchannel geometry."""

    power_law: float
    parabola: float


def _area_moment(moments: tuple[float, float], r_co: float, pitch_m: float) -> float:
    """∫∫ shape(η) dA over the subchannel, using exact η-moments and Gauss–Legendre in θ.

    With r = r_co + η·Λ(θ), Λ = r_box − r_co: dA = (r_co + ηΛ) Λ dη dθ, so the η integral is
    Λ (r_co·m₀ + Λ·m₁). By symmetry the θ integral is 8 × the integral over [0, π/4].
    """
    nodes, weights = np.polynomial.legendre.leggauss(_QUADRATURE_POINTS)
    half = math.pi / 8.0
    theta = half * (nodes + 1.0)
    lam = box_radius(theta, pitch_m) - r_co
    integrand = lam * (r_co * moments[0] + lam * moments[1])
    return float(8.0 * half * np.sum(weights * integrand))


def profile_constants(clad_outer_radius_m: float, pitch_m: float) -> ProfileConstants:
    """c_t and c_l so that the area mean of φ over the subchannel is 1.

    Raises:
        ValueError: If the rod does not fit inside the pitch.
    """
    if not 0.0 < clad_outer_radius_m < pitch_m / 2.0:
        raise ValueError("the clad outer radius must be positive and smaller than p/2")
    area = pitch_m**2 - math.pi * clad_outer_radius_m**2
    return ProfileConstants(
        power_law=area / _area_moment(_ETA_MOMENT_POWER, clad_outer_radius_m, pitch_m),
        parabola=area / _area_moment(_ETA_MOMENT_PARABOLA, clad_outer_radius_m, pitch_m),
    )


def profile_factor(
    eta: ArrayLike, power_law: ArrayLike, constants: ProfileConstants
) -> NDArray[np.float64]:
    """φ(η): local speed / u(z), for the power law where ``power_law`` is True, else parabola."""
    e = np.clip(np.asarray(eta, dtype=np.float64), 0.0, 1.0)
    turbulent = constants.power_law * e**POWER_LAW_EXPONENT
    laminar = constants.parabola * (2.0 * e - e * e)
    return np.asarray(np.where(np.asarray(power_law, dtype=bool), turbulent, laminar))
