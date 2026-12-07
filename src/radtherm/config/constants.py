"""Named physical constants and input limits used by the configuration layer.

Owner: Leul A. Kassahun. Values used by physics/solver code must come from here or from the
case configuration: no magic numbers.
"""

from __future__ import annotations

from radtherm.physics.saturation import CRITICAL_PRESSURE_PA

__all__ = [
    "CRITICAL_PRESSURE_PA",
    "GRAVITY_M_S2",
    "MAX_RELATIVE_ROUGHNESS",
    "MIN_MASS_FLOW_KG_S",
    "MIN_N_AXIAL",
    "MIN_N_RADIAL_CLAD",
    "MIN_N_RADIAL_FUEL",
    "MIN_PRESSURE_PA",
    "SUBCOOLING_WARNING_MARGIN_K",
    "WATER_TRIPLE_POINT_K",
]

GRAVITY_M_S2 = 9.80665
"""Standard gravitational acceleration (m/s²), CGPM 1901."""

WATER_TRIPLE_POINT_K = 273.16
"""Triple-point temperature of water (K); lower bound for any liquid-water temperature input."""

MIN_PRESSURE_PA = 0.1e6
"""Lowest accepted system pressure (Pa). RADTHERM targets pressurized-water conditions."""

MIN_MASS_FLOW_KG_S = 0.01
"""Lowest accepted subchannel mass flow (kg/s). Zero flow (natural circulation) is out of scope."""

MAX_RELATIVE_ROUGHNESS = 0.05
"""Upper limit of ε/D_h covered by the Colebrook equation (Moody chart range)."""

SUBCOOLING_WARNING_MARGIN_K = 5.0
"""A WARNING is logged when the estimated outlet temperature is closer than this to T_sat (K)."""

MIN_N_RADIAL_FUEL = 3
MIN_N_RADIAL_CLAD = 2
MIN_N_AXIAL = 2
