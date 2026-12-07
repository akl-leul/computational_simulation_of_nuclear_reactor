"""Sensitivity-study helper: steady peak temperatures against one input at a time.

For each parameter (ṁ, q'_avg, h_gap, T_in) the reference case is modified with a re-validated
copy, the coupled steady state is solved, and the peak fuel, peak clad and outlet temperatures
are recorded. A point the model cannot represent (the configuration check rejects it, e.g. the
estimated outlet reaches T_sat, or the solver raises a range error) is recorded with its status
and message instead of stopping the sweep.

The normalised sensitivity coefficient at the nominal value is

    S = (x / (y − T_in)) · ∂y/∂x

(central difference), i.e. the relative change of the temperature *rise* above the inlet per
relative change of the input. For T_in the coefficient is reported as ∂y/∂T_in (K/K) because a
relative change of a Kelvin value has no meaning.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

from radtherm.config import RadthermCase
from radtherm.physics.properties import PropertyProvider
from radtherm.solver.steady import solve_steady
from radtherm.utils.exceptions import ConfigError, PhysicsRangeError
from radtherm.validation.suite import with_values

__all__ = [
    "DEFAULT_FACTORS",
    "DEFAULT_INLET_OFFSETS_K",
    "PointStatus",
    "SensitivityParameter",
    "SensitivityPoint",
    "SensitivitySweep",
    "sensitivity_study",
    "sensitivity_sweep",
]

FloatArray = NDArray[np.float64]

logger = logging.getLogger(__name__)

DEFAULT_FACTORS: tuple[float, ...] = (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3)  # ±30 % (plan Q5)
DEFAULT_INLET_OFFSETS_K: tuple[float, ...] = (-30.0, -20.0, -10.0, 0.0, 10.0, 20.0, 30.0)

QUANTITIES = ("peak_fuel_K", "peak_clad_K", "outlet_K")


class SensitivityParameter(StrEnum):
    """Inputs of the sensitivity study; the value is the dotted config path."""

    MASS_FLOW = "operating.mass_flow_kg_s"
    LINEAR_HEAT_RATE = "operating.linear_heat_rate_avg_W_m"
    GAP_CONDUCTANCE = "materials.gap.conductance_W_m2K"
    INLET_TEMPERATURE = "operating.inlet_temperature_K"

    @property
    def label(self) -> str:
        """Axis label with unit."""
        return _LABELS[self]

    def nominal(self, case: RadthermCase) -> float:
        """Value of this parameter in ``case``."""
        node: object = case
        for key in self.value.split("."):
            node = getattr(node, key)
        return float(node)  # type: ignore[arg-type]


_LABELS = {
    SensitivityParameter.MASS_FLOW: "ṁ (kg/s)",
    SensitivityParameter.LINEAR_HEAT_RATE: "q'_avg (W/m)",
    SensitivityParameter.GAP_CONDUCTANCE: "h_gap (W/(m²·K))",
    SensitivityParameter.INLET_TEMPERATURE: "T_in (K)",
}


class PointStatus(StrEnum):
    """Outcome of one sweep point."""

    OK = "ok"
    INVALID = "invalid"  # ConfigError: the case is outside the model (e.g. outlet ≥ T_sat)
    OUT_OF_RANGE = "out_of_range"  # PhysicsRangeError raised by the solver


@dataclass(frozen=True)
class SensitivityPoint:
    """One solved (or rejected) point. Temperatures are NaN unless ``status`` is OK."""

    value: float
    peak_fuel_K: float
    peak_clad_K: float
    outlet_K: float
    status: PointStatus = PointStatus.OK
    message: str = ""


@dataclass(frozen=True)
class SensitivitySweep:
    """All points of one parameter sweep, in the order given."""

    parameter: SensitivityParameter
    nominal_value: float
    inlet_temperature_K: float
    points: tuple[SensitivityPoint, ...]

    @property
    def values(self) -> FloatArray:
        """Parameter values (all points)."""
        return np.array([p.value for p in self.points], dtype=np.float64)

    def series(self, quantity: str) -> FloatArray:
        """``peak_fuel_K``, ``peak_clad_K`` or ``outlet_K`` per point (NaN where not OK)."""
        if quantity not in QUANTITIES:
            raise ValueError(f"unknown quantity {quantity!r}; expected one of {QUANTITIES}")
        return np.array([getattr(p, quantity) for p in self.points], dtype=np.float64)

    @property
    def rejected(self) -> tuple[SensitivityPoint, ...]:
        """Points that are not OK."""
        return tuple(p for p in self.points if p.status is not PointStatus.OK)

    def normalised_coefficient(self, quantity: str) -> float:
        """Sensitivity at the nominal value from the two neighbouring OK points.

        ``(x/(y − T_in)) ∂y/∂x`` for ṁ, q' and h_gap; ``∂y/∂T_in`` (K/K) for T_in. NaN if the
        nominal value is not bracketed by OK points.
        """
        x = self.values
        y = self.series(quantity)
        ok = np.isfinite(y)
        below = np.flatnonzero(ok & (x < self.nominal_value))
        above = np.flatnonzero(ok & (x > self.nominal_value))
        at = np.flatnonzero(ok & (x == self.nominal_value))
        if below.size == 0 or above.size == 0 or at.size == 0:
            return math.nan
        lo = below[np.argmax(x[below])]
        hi = above[np.argmin(x[above])]
        slope = float((y[hi] - y[lo]) / (x[hi] - x[lo]))
        if self.parameter is SensitivityParameter.INLET_TEMPERATURE:
            return slope
        rise = float(y[at[0]]) - self.inlet_temperature_K
        return self.nominal_value / rise * slope


def _solve_point(
    case: RadthermCase,
    parameter: SensitivityParameter,
    value: float,
    provider: PropertyProvider | None,
) -> SensitivityPoint:
    nan = math.nan
    try:
        res = solve_steady(with_values(case, **{parameter.value: value}), provider)
    except ConfigError as exc:
        logger.warning("Sensitivity %s = %g rejected: %s", parameter.name, value, exc)
        return SensitivityPoint(value, nan, nan, nan, PointStatus.INVALID, str(exc))
    except PhysicsRangeError as exc:
        logger.warning("Sensitivity %s = %g out of range: %s", parameter.name, value, exc)
        return SensitivityPoint(value, nan, nan, nan, PointStatus.OUT_OF_RANGE, str(exc))
    s = res.summary
    return SensitivityPoint(
        value, s.max_fuel_temperature_K, s.max_clad_temperature_K, s.outlet_temperature_K
    )


def sensitivity_sweep(
    case: RadthermCase,
    parameter: SensitivityParameter,
    values: Sequence[float],
    *,
    provider: PropertyProvider | None = None,
) -> SensitivitySweep:
    """Solve the steady state for each value of one parameter (others at ``case`` values).

    Args:
        case: Base case (its value of ``parameter`` is the nominal value).
        parameter: Input to vary.
        values: Absolute parameter values, SI units.
        provider: Coolant property provider (default: from the case).
    """
    points = tuple(_solve_point(case, parameter, float(v), provider) for v in values)
    return SensitivitySweep(
        parameter=parameter,
        nominal_value=parameter.nominal(case),
        inlet_temperature_K=case.operating.inlet_temperature_K,
        points=points,
    )


def sensitivity_study(
    case: RadthermCase,
    *,
    factors: Sequence[float] = DEFAULT_FACTORS,
    inlet_offsets_K: Sequence[float] = DEFAULT_INLET_OFFSETS_K,
    provider: PropertyProvider | None = None,
) -> tuple[SensitivitySweep, ...]:
    """Sweep ṁ, q'_avg and h_gap by ``factors`` and T_in by ``inlet_offsets_K``.

    Returns:
        Four sweeps in the order MASS_FLOW, LINEAR_HEAT_RATE, GAP_CONDUCTANCE, INLET_TEMPERATURE.
    """
    sweeps = []
    for parameter in SensitivityParameter:
        nominal = parameter.nominal(case)
        if parameter is SensitivityParameter.INLET_TEMPERATURE:
            values = [nominal + d for d in inlet_offsets_K]
        else:
            values = [nominal * f for f in factors]
        sweeps.append(sensitivity_sweep(case, parameter, values, provider=provider))
    return tuple(sweeps)
