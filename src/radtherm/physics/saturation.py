"""Saturation temperature of water as a function of pressure (IAPWS-IF97, region 4).

Used by input validation (inlet and estimated outlet temperature must stay below saturation,
because RADTHERM models single-phase coolant only).

This is a **leaf module**: it imports nothing from radtherm except ``radtherm.utils``, so the
config layer may import it without an import cycle (ADR-0001, enforced by the architecture test).

Owner: Imran N. Abajebal.

Reference:
    IAPWS, "Revised Release on the IAPWS Industrial Formulation 1997 for the Thermodynamic
    Properties of Water and Steam" (IAPWS-IF97), 2007, eq. (31) (saturation-temperature
    equation) with the coefficients of Table 34; check values from Table 35.
"""

from __future__ import annotations

import math

from radtherm.utils.exceptions import PhysicsRangeError

__all__ = [
    "CRITICAL_PRESSURE_PA",
    "TRIPLE_POINT_PRESSURE_PA",
    "saturation_temperature_K",
]

TRIPLE_POINT_PRESSURE_PA = 611.213
"""Lower validity limit of the IF97 region-4 equation (Pa)."""

CRITICAL_PRESSURE_PA = 22.064e6
"""Critical pressure of water; upper validity limit of the region-4 equation (Pa)."""

_REFERENCE_PRESSURE_PA = 1.0e6  # p* in IF97 eq. (31)
_REFERENCE_TEMPERATURE_K = 1.0  # T* in IF97 eq. (31)

# IF97 Table 34, n1 ... n10.
_N1 = 0.11670521452767e4
_N2 = -0.72421316703206e6
_N3 = -0.17073846940092e2
_N4 = 0.12020824702470e5
_N5 = -0.32325550322333e7
_N6 = 0.14915108613530e2
_N7 = -0.48232657361591e4
_N8 = 0.40511340542057e6
_N9 = -0.23855557567849
_N10 = 0.65017534844798e3


def saturation_temperature_K(pressure_Pa: float) -> float:
    """Saturation temperature of water, IAPWS-IF97 eq. (31).

    Args:
        pressure_Pa: Absolute pressure in Pa.

    Returns:
        Saturation temperature in K.

    Raises:
        PhysicsRangeError: If the pressure is outside 611.213 Pa ≤ p ≤ 22.064 MPa.

    Validity:
        Triple point to critical point. Agreement with IF97 check values better than 1e-6 K.
    """
    if not (TRIPLE_POINT_PRESSURE_PA <= pressure_Pa <= CRITICAL_PRESSURE_PA):
        raise PhysicsRangeError(
            f"Pressure {pressure_Pa:.6g} Pa is outside the IAPWS-IF97 saturation range "
            f"[{TRIPLE_POINT_PRESSURE_PA} Pa, {CRITICAL_PRESSURE_PA:.6g} Pa]."
        )
    beta = math.sqrt(math.sqrt(pressure_Pa / _REFERENCE_PRESSURE_PA))  # (p/p*)^(1/4)
    e = beta * beta + _N3 * beta + _N6
    f = _N1 * beta * beta + _N4 * beta + _N7
    g = _N2 * beta * beta + _N5 * beta + _N8
    d = 2.0 * g / (-f - math.sqrt(f * f - 4.0 * e * g))
    theta = (_N10 + d - math.sqrt((_N10 + d) * (_N10 + d) - 4.0 * (_N9 + _N10 * d))) / 2.0
    return theta * _REFERENCE_TEMPERATURE_K
