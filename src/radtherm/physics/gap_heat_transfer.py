"""Fuel–cladding gap heat transfer (equation 4).

Owner: Geleta S. Jarso.

    q'' = h_gap (T_fs − T_ci)   →   q' = 2π R_f h_gap (T_fs − T_ci)

The gap is a pure thermal resistance (no heat capacity). The heat flux is referred to the
fuel surface radius R_f (the convention of equation 4).
"""

from __future__ import annotations

import math

from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["gap_conductance_per_length", "gap_heat_flow_per_length", "gap_temperature_drop"]


def _check(fuel_radius_m: float, h_gap_W_m2K: float) -> None:
    if not (fuel_radius_m > 0.0 and math.isfinite(fuel_radius_m)):
        raise PhysicsRangeError(f"fuel radius must be > 0 (got {fuel_radius_m} m)")
    if not (h_gap_W_m2K > 0.0 and math.isfinite(h_gap_W_m2K)):
        raise PhysicsRangeError(f"gap conductance must be > 0 (got {h_gap_W_m2K} W/(m²·K))")


def gap_conductance_per_length(fuel_radius_m: float, h_gap_W_m2K: float) -> float:
    """Gap conductance per unit rod length, 2π R_f h_gap (W/(m·K))."""
    _check(fuel_radius_m, h_gap_W_m2K)
    return 2.0 * math.pi * fuel_radius_m * h_gap_W_m2K


def gap_heat_flow_per_length(
    T_fuel_surface_K: float, T_clad_inner_K: float, fuel_radius_m: float, h_gap_W_m2K: float
) -> float:
    """Linear heat flow across the gap, q' = 2π R_f h_gap (T_fs − T_ci) (W/m)."""
    return gap_conductance_per_length(fuel_radius_m, h_gap_W_m2K) * (
        T_fuel_surface_K - T_clad_inner_K
    )


def gap_temperature_drop(q_lin_W_m: float, fuel_radius_m: float, h_gap_W_m2K: float) -> float:
    """Temperature drop across the gap for a linear heat rate, q' / (2π R_f h_gap) (K)."""
    return q_lin_W_m / gap_conductance_per_length(fuel_radius_m, h_gap_W_m2K)
