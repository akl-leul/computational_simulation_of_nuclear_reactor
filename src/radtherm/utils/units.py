"""Unit conversions applied only at the UI / export boundary.

RADTHERM works in SI internally (temperatures in kelvin). Further conversions are added in the
phases that first need them.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

__all__ = [
    "ZERO_CELSIUS_K",
    "celsius_to_kelvin",
    "kelvin_to_celsius",
    "kelvin_to_celsius_array",
]

ZERO_CELSIUS_K = 273.15
"""Temperature of 0 °C expressed in kelvin (exact by definition)."""


def celsius_to_kelvin(temp_C: float) -> float:
    """Convert a temperature from degrees Celsius to kelvin.

    Args:
        temp_C: Temperature in °C.

    Returns:
        Temperature in K.
    """
    return temp_C + ZERO_CELSIUS_K


def kelvin_to_celsius(temp_K: float) -> float:
    """Convert a temperature from kelvin to degrees Celsius.

    Args:
        temp_K: Temperature in K.

    Returns:
        Temperature in °C.
    """
    return temp_K - ZERO_CELSIUS_K


def kelvin_to_celsius_array(temp_K: ArrayLike) -> NDArray[np.float64]:
    """Element-wise kelvin → degrees Celsius for arrays (display boundary).

    Args:
        temp_K: Temperatures in K (any array-like).

    Returns:
        Temperatures in °C as a float64 array.
    """
    return np.asarray(temp_K, dtype=np.float64) - ZERO_CELSIUS_K
