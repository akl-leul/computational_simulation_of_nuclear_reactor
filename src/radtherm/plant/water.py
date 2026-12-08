"""Saturation helpers for the plant (pressurizer and SG secondary), from IAPWS-IF97 region 4.

Only the saturation line is used: T_sat(p) (``radtherm.physics.saturation``, IF97 eq. 31), its
slope by a central difference, and the inverse p_sat(T) by root finding (start-up only). Other
saturated properties (densities, latent heat, specific heats) are constants in the plant
configuration.

Owner: Imran N. Abajebal.
"""

from __future__ import annotations

from scipy.optimize import brentq

from radtherm.physics.saturation import (
    CRITICAL_PRESSURE_PA,
    TRIPLE_POINT_PRESSURE_PA,
    saturation_temperature_K,
)
from radtherm.utils.exceptions import PlantRangeError

__all__ = ["check_pressure", "saturation_pressure_Pa", "saturation_slope_K_Pa", "t_sat_K"]

_RELATIVE_STEP = 1.0e-4
"""Relative pressure step of the central difference for dT_sat/dp."""
_LOW_PA = 1.0e3
_HIGH_PA = 0.999 * CRITICAL_PRESSURE_PA


def check_pressure(pressure_Pa: float) -> float:
    """Return ``pressure_Pa`` if it lies on the saturation line.

    Raises:
        PlantRangeError: Below the triple point or above the critical pressure.
    """
    if not TRIPLE_POINT_PRESSURE_PA <= pressure_Pa <= CRITICAL_PRESSURE_PA:
        raise PlantRangeError(
            f"pressure {pressure_Pa / 1e6:.4g} MPa is outside the saturation line of the model"
        )
    return pressure_Pa


def t_sat_K(pressure_Pa: float) -> float:
    """T_sat(p) (K).

    Raises:
        PlantRangeError: Outside the saturation line (below the triple point or above critical).
    """
    return saturation_temperature_K(check_pressure(pressure_Pa))


def saturation_slope_K_Pa(pressure_Pa: float) -> float:
    """dT_sat/dp (K/Pa), central difference of IF97 eq. 31."""
    h = _RELATIVE_STEP * pressure_Pa
    lo = max(pressure_Pa - h, TRIPLE_POINT_PRESSURE_PA)
    hi = min(pressure_Pa + h, CRITICAL_PRESSURE_PA)
    return (t_sat_K(hi) - t_sat_K(lo)) / (hi - lo)


def saturation_pressure_Pa(temperature_K: float) -> float:
    """p_sat(T) (Pa): the inverse of IF97 eq. 31 by Brent's method.

    Raises:
        PlantRangeError: If T is outside about 280 K … 647 K.
    """
    lo, hi = t_sat_K(_LOW_PA), t_sat_K(_HIGH_PA)
    if not lo <= temperature_K <= hi:
        raise PlantRangeError(f"no saturation pressure for {temperature_K:.2f} K in the model")
    return float(
        brentq(lambda p: t_sat_K(p) - temperature_K, _LOW_PA, _HIGH_PA, xtol=1e-6, rtol=1e-14)
    )
