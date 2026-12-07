"""Velocity, mass flow, Reynolds and Prandtl numbers, flow regime (eqs. 8, 10).

Owner: Imran N. Abajebal.

    u  = ṁ / (ρ A)                       (eq. 8)
    Re = ρ u D_h / μ = ṁ D_h / (A μ)     (eq. 10)
    Pr = c_p μ / k

All functions accept scalars or 1-D arrays (vectorized over axial cells) and return float64
arrays. Inputs must be finite and strictly positive, otherwise ``PhysicsRangeError``.

Regimes (named constants below): laminar Re < 2 300, transitional 2 300 ≤ Re < 10⁴,
turbulent Re ≥ 10⁴.
"""

from __future__ import annotations

from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray

from radtherm.domain._arrays import FloatArray
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = [
    "RE_LAMINAR_MAX",
    "RE_TURBULENT_MIN",
    "FlowRegime",
    "classify_regime",
    "mass_flow_kg_s",
    "positive_array",
    "prandtl",
    "reynolds",
    "velocity_m_s",
]

#: Upper bound (exclusive) of the laminar regime.
RE_LAMINAR_MAX = 2300.0
#: Lower bound (inclusive) of the fully turbulent regime (Dittus–Boelter range).
RE_TURBULENT_MIN = 1.0e4


class FlowRegime(StrEnum):
    """Flow regime of a cell, from its Reynolds number."""

    LAMINAR = "laminar"
    TRANSITIONAL = "transitional"
    TURBULENT = "turbulent"


def positive_array(name: str, values: ArrayLike) -> FloatArray:
    """Return ``values`` as a float64 array, checking it is finite and > 0.

    Raises:
        PhysicsRangeError: If any value is non-finite or ≤ 0.
    """
    arr = np.asarray(values, dtype=np.float64)
    if not np.all(np.isfinite(arr)):
        raise PhysicsRangeError(f"{name} must be finite")
    if np.any(arr <= 0.0):
        raise PhysicsRangeError(f"{name} must be > 0 (got min {float(np.min(arr))})")
    return arr


def velocity_m_s(mass_flow_kg_s: ArrayLike, density_kg_m3: ArrayLike, area_m2: float) -> FloatArray:
    """Mean axial velocity u = ṁ / (ρ A) (eq. 8), m/s."""
    m = positive_array("mass flow", mass_flow_kg_s)
    rho = positive_array("density", density_kg_m3)
    a = positive_array("flow area", area_m2)
    return np.asarray(m / (rho * a), dtype=np.float64)


def mass_flow_kg_s(velocity: ArrayLike, density_kg_m3: ArrayLike, area_m2: float) -> FloatArray:
    """Mass flow ṁ = ρ A u (inverse of eq. 8), kg/s."""
    u = positive_array("velocity", velocity)
    rho = positive_array("density", density_kg_m3)
    a = positive_array("flow area", area_m2)
    return np.asarray(rho * a * u, dtype=np.float64)


def reynolds(
    mass_flow: ArrayLike, hydraulic_diameter_m: float, area_m2: float, viscosity_Pa_s: ArrayLike
) -> FloatArray:
    """Reynolds number Re = ṁ D_h / (A μ) (eq. 10), dimensionless."""
    m = positive_array("mass flow", mass_flow)
    d = positive_array("hydraulic diameter", hydraulic_diameter_m)
    a = positive_array("flow area", area_m2)
    mu = positive_array("viscosity", viscosity_Pa_s)
    return np.asarray(m * d / (a * mu), dtype=np.float64)


def prandtl(
    specific_heat_J_kgK: ArrayLike, viscosity_Pa_s: ArrayLike, conductivity_W_mK: ArrayLike
) -> FloatArray:
    """Prandtl number Pr = c_p μ / k, dimensionless."""
    cp = positive_array("specific heat", specific_heat_J_kgK)
    mu = positive_array("viscosity", viscosity_Pa_s)
    k = positive_array("conductivity", conductivity_W_mK)
    return np.asarray(cp * mu / k, dtype=np.float64)


def classify_regime(re: ArrayLike) -> NDArray[np.object_]:
    """Flow regime of each Reynolds number (array of :class:`FlowRegime`)."""
    r = np.atleast_1d(positive_array("Reynolds number", re))
    out = np.empty(r.shape, dtype=object)
    out[:] = FlowRegime.TURBULENT
    out[r < RE_TURBULENT_MIN] = FlowRegime.TRANSITIONAL
    out[r < RE_LAMINAR_MAX] = FlowRegime.LAMINAR
    return out
