"""Volumetric heat generation q'''(z, t) = q'''₀ · F(z) · G(t)  (equations 1 and 2).

Owner: Geleta S. Jarso.

Conventions (see ``docs/theory.md``, "Heat generation"):

* z is measured upward from the bottom of the heated length, 0 ≤ z ≤ L (m).
* F(z) has unit axial average, (1/L)∫₀ᴸ F dz = 1, so q'''₀ is the *axially averaged*
  volumetric heat rate at G = 1 and q'''₀ = q'_avg / (π R_f²).
* Heat is generated uniformly over the pellet cross-section (no radial flux depression).
* G(t) is the fission-power factor relative to the initial steady state. G = 0 means no heat
  at all: decay heat is reactor kinetics and outside RADTHERM's scope (§2.3).

Axial shapes::

    uniform         F = 1
    sine            F = (π/2) sin(πz/L)
    chopped_cosine  F = C cos(π(z − L/2)/L_e),  L_e = L + 2λ,  C = x / sin x,  x = πL/(2L_e)

λ is the extrapolation length added at each end. For λ = 0 the chopped cosine is the sine shape.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import overload

import numpy as np
from numpy.typing import ArrayLike, NDArray

from radtherm.config.case import RadthermCase
from radtherm.config.operating import AxialProfile
from radtherm.config.scenarios import PowerRamp, PowerStep, Scenario, Tabulated
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = [
    "axial_peaking_factor",
    "axial_shape",
    "axial_shape_cell_average",
    "linear_heat_rate_avg_W_m",
    "power_factor",
    "reference_volumetric_heat_rate_W_m3",
    "total_power_W",
    "volumetric_heat_rate_W_m3",
]

FloatArray = NDArray[np.float64]

_Z_RANGE_REL_TOL = 1.0e-12
"""Round-off tolerance (relative to L) for z slightly outside [0, L]."""

_NOMINAL_POWER_FACTOR = 1.0


# --------------------------------------------------------------------------- validation helpers
def _check_length(length_m: float) -> None:
    if not (math.isfinite(length_m) and length_m > 0.0):
        raise PhysicsRangeError(f"heated length must be positive and finite (got {length_m} m)")


def _check_positions(z_m: ArrayLike, length_m: float, name: str = "z") -> FloatArray:
    """Return z as float64, clipped to [0, L] after checking it lies inside within round-off."""
    _check_length(length_m)
    z = np.asarray(z_m, dtype=np.float64)
    if not np.all(np.isfinite(z)):
        raise PhysicsRangeError(f"{name} contains non-finite values")
    tol = _Z_RANGE_REL_TOL * length_m
    if np.any(z < -tol) or np.any(z > length_m + tol):
        raise PhysicsRangeError(
            f"{name} must lie in the heated length [0, {length_m}] m "
            f"(got min {float(np.min(z)):.6g} m, max {float(np.max(z)):.6g} m)"
        )
    return np.clip(z, 0.0, length_m)


def _extrapolated_length_m(length_m: float, profile: AxialProfile) -> float:
    """L_e = L + 2λ for the chopped cosine (λ per end)."""
    extrapolation = profile.extrapolation_length_m or 0.0
    return length_m + 2.0 * extrapolation


def _chopped_amplitude(length_m: float, extrapolated_m: float) -> float:
    """C = x / sin(x), x = πL/(2L_e); makes the chopped cosine average to 1 over [0, L]."""
    x = math.pi * length_m / (2.0 * extrapolated_m)
    return x / math.sin(x)


# --------------------------------------------------------------------------- axial shape F(z)
def axial_shape(z_m: ArrayLike, length_m: float, profile: AxialProfile) -> FloatArray:
    """Axial power shape F(z) with unit average over the heated length (equation 2).

    Args:
        z_m: Axial position(s) from the bottom of the heated length (m).
        length_m: Heated length L (m).
        profile: Shape selection (``sine``, ``uniform`` or ``chopped_cosine``).

    Returns:
        F(z) (dimensionless), same shape as ``z_m``.

    Raises:
        PhysicsRangeError: If any z lies outside [0, L] or L ≤ 0.

    Validity:
        0 ≤ z ≤ L; λ ≥ 0 for the chopped cosine.
    """
    z = _check_positions(z_m, length_m)
    if profile.shape == "uniform":
        return np.ones_like(z)
    if profile.shape == "sine":
        return (math.pi / 2.0) * np.sin(math.pi * z / length_m)
    extrapolated = _extrapolated_length_m(length_m, profile)
    amplitude = _chopped_amplitude(length_m, extrapolated)
    return amplitude * np.cos(math.pi * (z - length_m / 2.0) / extrapolated)


def _axial_shape_integral(z: FloatArray, length_m: float, profile: AxialProfile) -> FloatArray:
    """Φ(z) = ∫₀ᶻ F dz' (m), closed form; Φ(L) = L."""
    if profile.shape == "uniform":
        return z.copy()
    if profile.shape == "sine":
        return (length_m / 2.0) * (1.0 - np.cos(math.pi * z / length_m))
    extrapolated = _extrapolated_length_m(length_m, profile)
    amplitude = _chopped_amplitude(length_m, extrapolated)
    half_angle = math.pi * length_m / (2.0 * extrapolated)
    return (amplitude * extrapolated / math.pi) * (
        np.sin(math.pi * (z - length_m / 2.0) / extrapolated) + math.sin(half_angle)
    )


def axial_shape_cell_average(
    z_faces_m: ArrayLike, length_m: float, profile: AxialProfile
) -> FloatArray:
    """Exact average of F(z) over each axial cell (finite-volume source term).

    F̄ᵢ = [Φ(z_{i+1}) − Φ(z_i)] / (z_{i+1} − z_i), with Φ the closed-form integral of F. Hence
    Σ F̄ᵢ Δzᵢ = Φ(z_N) − Φ(z_0), which equals L to round-off when the faces span [0, L].

    Args:
        z_faces_m: Cell-face positions (m), strictly increasing, at least two, inside [0, L].
        length_m: Heated length L (m).
        profile: Shape selection.

    Returns:
        Cell-averaged F, shape (len(z_faces_m) − 1,).

    Raises:
        PhysicsRangeError: If the faces are not a strictly increasing 1-D array inside [0, L].
    """
    faces = _check_positions(z_faces_m, length_m, name="z_faces_m")
    if faces.ndim != 1 or faces.size < 2:
        raise PhysicsRangeError("z_faces_m must be a 1-D array with at least two faces")
    widths = np.diff(faces)
    if np.any(widths <= 0.0):
        raise PhysicsRangeError("z_faces_m must be strictly increasing")
    return np.diff(_axial_shape_integral(faces, length_m, profile)) / widths


def axial_peaking_factor(length_m: float, profile: AxialProfile) -> float:
    """Maximum of F(z) on [0, L] (axial peaking factor, dimensionless).

    Sine: π/2. Uniform: 1. Chopped cosine: C = x / sin x, x = πL/(2L_e).
    """
    _check_length(length_m)
    if profile.shape == "uniform":
        return 1.0
    if profile.shape == "sine":
        return math.pi / 2.0
    return _chopped_amplitude(length_m, _extrapolated_length_m(length_m, profile))


# --------------------------------------------------------------------------- time factor G(t)
def _power_factor_array(t: FloatArray, scenario: Scenario) -> FloatArray:
    if isinstance(scenario, PowerStep):
        return np.where(t >= scenario.time_s, scenario.power_factor, _NOMINAL_POWER_FACTOR)
    if isinstance(scenario, PowerRamp):
        duration = scenario.end_time_s - scenario.start_time_s
        fraction = np.clip((t - scenario.start_time_s) / duration, 0.0, 1.0)
        return _NOMINAL_POWER_FACTOR + (scenario.final_power_factor - _NOMINAL_POWER_FACTOR) * (
            fraction
        )
    if isinstance(scenario, Tabulated):
        return np.asarray(np.interp(t, scenario.times_s, scenario.power_factor), dtype=np.float64)
    return np.full_like(t, _NOMINAL_POWER_FACTOR)


@overload
def power_factor(t_s: float, scenario: Scenario) -> float: ...
@overload
def power_factor(t_s: Sequence[float] | FloatArray, scenario: Scenario) -> FloatArray: ...
def power_factor(
    t_s: float | Sequence[float] | FloatArray, scenario: Scenario
) -> float | FloatArray:
    """Fission-power time factor G(t) relative to the initial steady state (equation 1).

    * no scenario, mass-flow step, inlet-temperature step: G = 1
    * power step (t_s, f): G = 1 for t < t_s, f for t ≥ t_s (right-continuous)
    * power ramp (t₁, t₂, f): linear from 1 at t₁ to f at t₂, constant outside
    * tabulated (t_k, f_k): linear between breakpoints, held after the last (ADR-0002)

    Args:
        t_s: Time(s) since the start of the transient (s), ≥ 0.
        scenario: The case's scenario.

    Returns:
        G(t): a float for scalar input, otherwise an array of the input's shape.

    Raises:
        PhysicsRangeError: If any time is negative or non-finite.
    """
    t = np.asarray(t_s, dtype=np.float64)
    if not np.all(np.isfinite(t)) or np.any(t < 0.0):
        raise PhysicsRangeError("times must be finite and non-negative")
    g = _power_factor_array(t, scenario)
    if g.ndim == 0:
        return float(g)
    return g


# --------------------------------------------------------------------------- conversions
def reference_volumetric_heat_rate_W_m3(q_lin_avg_W_m: float, fuel_radius_m: float) -> float:
    """Axially averaged volumetric heat rate q'''₀ = q'_avg / (π R_f²)  (equation 1).

    Args:
        q_lin_avg_W_m: Average linear heat rate q'_avg (W/m), ≥ 0.
        fuel_radius_m: Pellet radius R_f (m), > 0.

    Returns:
        q'''₀ (W/m³).
    """
    if q_lin_avg_W_m < 0.0:
        raise PhysicsRangeError(f"linear heat rate must be ≥ 0 (got {q_lin_avg_W_m} W/m)")
    if fuel_radius_m <= 0.0:
        raise PhysicsRangeError(f"fuel radius must be > 0 (got {fuel_radius_m} m)")
    return q_lin_avg_W_m / (math.pi * fuel_radius_m**2)


def linear_heat_rate_avg_W_m(q3_ref_W_m3: float, fuel_radius_m: float) -> float:
    """Inverse of :func:`reference_volumetric_heat_rate_W_m3`: q'_avg = π R_f² q'''₀ (W/m)."""
    if q3_ref_W_m3 < 0.0:
        raise PhysicsRangeError(f"volumetric heat rate must be ≥ 0 (got {q3_ref_W_m3} W/m³)")
    if fuel_radius_m <= 0.0:
        raise PhysicsRangeError(f"fuel radius must be > 0 (got {fuel_radius_m} m)")
    return math.pi * fuel_radius_m**2 * q3_ref_W_m3


def total_power_W(q_lin_avg_W_m: float, length_m: float, g: float = 1.0) -> float:
    """Rod (channel) thermal power Q = q'_avg · L · G (W)."""
    _check_length(length_m)
    if q_lin_avg_W_m < 0.0 or g < 0.0:
        raise PhysicsRangeError("linear heat rate and power factor must be ≥ 0")
    return q_lin_avg_W_m * length_m * g


def volumetric_heat_rate_W_m3(z_m: ArrayLike, t_s: float, case: RadthermCase) -> FloatArray:
    """Local volumetric heat rate q'''(z, t) = q'''₀ F(z) G(t) for a case (W/m³), equation 1.

    Args:
        z_m: Axial position(s) in [0, L] (m).
        t_s: Time (s), ≥ 0; use 0 for steady state.
        case: The validated case.

    Returns:
        q''' at each z (W/m³).
    """
    q3_ref = reference_volumetric_heat_rate_W_m3(
        case.operating.linear_heat_rate_avg_W_m, case.geometry.fuel_radius_m
    )
    shape = axial_shape(z_m, case.geometry.heated_length_m, case.operating.axial_profile)
    return q3_ref * power_factor(t_s, case.scenario) * shape
