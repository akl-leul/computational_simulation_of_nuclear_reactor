"""Analytical reference solutions used by the verification tests and report (V1–V3).

Coolant (V3), sine profile, constant c_p::

    T_b(z) = T_in + q'_avg L (1 − cos(πz/L)) / (2 ṁ c_p)

Owner: Mulisa T. Chali.

Steady radial slice with uniform q''' in the fuel, constant properties (docs/theory.md §3)::

    q'   = π R_f² q'''
    T_co = T_b + q' / (2π r_co h)
    T_ci = T_co + q' ln(r_co/r_ci) / (2π k_c)
    T_fs = T_ci + q' / (2π R_f h_gap)
    T(r) = T_fs + q''' R_f² / (4 k_f) (1 − r²/R_f²)     0 ≤ r ≤ R_f
    T(r) = T_ci − q' ln(r/r_ci) / (2π k_c)              r_ci ≤ r ≤ r_co
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

__all__ = ["AnalyticalSlice", "analytical_slice", "coolant_temperature_sine_K", "fuel_parabola_K"]

FloatArray = NDArray[np.float64]


def fuel_parabola_K(
    r_m: ArrayLike, T_surface_K: float, q3_W_m3: float, fuel_radius_m: float, k_fuel_W_mK: float
) -> FloatArray:
    """Fuel temperature T(r) = T_s + q''' R_f²/(4k_f) (1 − r²/R_f²) (K) — the V1 reference."""
    r = np.asarray(r_m, dtype=np.float64)
    return T_surface_K + q3_W_m3 * fuel_radius_m**2 / (4.0 * k_fuel_W_mK) * (
        1.0 - (r / fuel_radius_m) ** 2
    )


@dataclass(frozen=True)
class AnalyticalSlice:
    """Exact steady slice temperatures (K) and the inputs that produced them."""

    q3_W_m3: float
    fuel_radius_m: float
    clad_inner_radius_m: float
    clad_outer_radius_m: float
    k_fuel_W_mK: float
    k_clad_W_mK: float
    T_bulk_K: float
    T_wall_K: float
    T_clad_inner_K: float
    T_fuel_surface_K: float

    @property
    def linear_power_W_m(self) -> float:
        """Linear heat rate q' = π R_f² q''' (W/m)."""
        return math.pi * self.fuel_radius_m**2 * self.q3_W_m3

    @property
    def T_centre_K(self) -> float:
        """Fuel centreline temperature (K)."""
        return float(self.fuel_temperature_K(0.0))

    def fuel_temperature_K(self, r_m: ArrayLike) -> FloatArray:
        """T(r) in the fuel (K)."""
        return fuel_parabola_K(
            r_m, self.T_fuel_surface_K, self.q3_W_m3, self.fuel_radius_m, self.k_fuel_W_mK
        )

    def clad_temperature_K(self, r_m: ArrayLike) -> FloatArray:
        """T(r) in the cladding (K)."""
        r = np.asarray(r_m, dtype=np.float64)
        return self.T_clad_inner_K - self.linear_power_W_m * np.log(
            r / self.clad_inner_radius_m
        ) / (2.0 * math.pi * self.k_clad_W_mK)


def analytical_slice(
    *,
    q3_W_m3: float,
    h_W_m2K: float,
    T_bulk_K: float,
    fuel_radius_m: float,
    clad_inner_radius_m: float,
    clad_outer_radius_m: float,
    k_fuel_W_mK: float,
    k_clad_W_mK: float,
    h_gap_W_m2K: float,
) -> AnalyticalSlice:
    """Exact steady solution of one slice (uniform q''', constant properties)."""
    q_lin = math.pi * fuel_radius_m**2 * q3_W_m3
    t_wall = T_bulk_K + q_lin / (2.0 * math.pi * clad_outer_radius_m * h_W_m2K)
    t_ci = t_wall + q_lin * math.log(clad_outer_radius_m / clad_inner_radius_m) / (
        2.0 * math.pi * k_clad_W_mK
    )
    t_fs = t_ci + q_lin / (2.0 * math.pi * fuel_radius_m * h_gap_W_m2K)
    return AnalyticalSlice(
        q3_W_m3=q3_W_m3,
        fuel_radius_m=fuel_radius_m,
        clad_inner_radius_m=clad_inner_radius_m,
        clad_outer_radius_m=clad_outer_radius_m,
        k_fuel_W_mK=k_fuel_W_mK,
        k_clad_W_mK=k_clad_W_mK,
        T_bulk_K=T_bulk_K,
        T_wall_K=t_wall,
        T_clad_inner_K=t_ci,
        T_fuel_surface_K=t_fs,
    )


def coolant_temperature_sine_K(
    z_m: ArrayLike,
    inlet_temperature_K: float,
    q_lin_avg_W_m: float,
    length_m: float,
    mass_flow_kg_s: float,
    specific_heat_J_kgK: float,
) -> FloatArray:
    """Bulk temperature for the sine profile, T_in + q'_avg L (1 − cos πz/L) / (2 ṁ c_p) (V3)."""
    z = np.asarray(z_m, dtype=np.float64)
    rise = q_lin_avg_W_m * length_m / (2.0 * mass_flow_kg_s * specific_heat_J_kgK)
    return np.asarray(
        inlet_temperature_K + rise * (1.0 - np.cos(math.pi * z / length_m)), dtype=np.float64
    )
