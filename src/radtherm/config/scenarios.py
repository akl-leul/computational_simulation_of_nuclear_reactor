"""Transient scenario definitions (data only; G(t) and boundary updates arrive in Phases 02/06).

Owner: Leul A. Kassahun.

Scenarios form a discriminated union on ``kind``. Factors are relative to the steady
operating point (power factor 1.0 = q'_avg, flow factor 1.0 = ṁ).
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from radtherm.config._base import FrozenModel
from radtherm.config.constants import WATER_TRIPLE_POINT_K

__all__ = [
    "InletTemperatureStep",
    "MassFlowStep",
    "OperatingPoint",
    "PowerRamp",
    "PowerStep",
    "Scenario",
    "SteadyOnly",
    "Tabulated",
]

_NOMINAL_FACTOR = 1.0
_MIN_TABLE_POINTS = 2

OperatingPoint = tuple[float, float, float | None]
"""(power factor, mass-flow factor, inlet temperature K or None for the nominal one)."""


class _ScenarioBase(FrozenModel):
    """Common queries used by case-level validation."""

    def event_times_s(self) -> tuple[float, ...]:
        """Times (s) at which the scenario changes something."""
        return ()

    def max_power_factor(self) -> float:
        """Largest power factor reached during the scenario (-)."""
        return _NOMINAL_FACTOR

    def min_flow_factor(self) -> float:
        """Smallest mass-flow factor reached during the scenario (-)."""
        return _NOMINAL_FACTOR

    def inlet_temperatures_K(self) -> tuple[float, ...]:
        """Inlet temperatures imposed by the scenario, besides the nominal one (K)."""
        return ()

    def operating_points(self) -> tuple[OperatingPoint, ...] | None:
        """States to check the outlet-temperature estimate at, or None.

        None (all step / ramp kinds) means the conservative combination of the largest power
        factor, the smallest flow factor and the highest inlet temperature. A ``tabulated``
        scenario returns its breakpoints, because a pump coast-down at low power would
        otherwise pair full power with the lowest flow.
        """
        return None


class SteadyOnly(_ScenarioBase):
    """No transient: steady-state calculation only."""

    kind: Literal["none"] = "none"


class PowerStep(_ScenarioBase):
    """Power jumps from 1 to ``power_factor`` at ``time_s``."""

    kind: Literal["power_step"] = "power_step"
    time_s: float = Field(ge=0.0)
    power_factor: float = Field(gt=0.0)

    def event_times_s(self) -> tuple[float, ...]:  # noqa: D102 - documented on base
        return (self.time_s,)

    def max_power_factor(self) -> float:  # noqa: D102
        return max(_NOMINAL_FACTOR, self.power_factor)


class PowerRamp(_ScenarioBase):
    """Power changes linearly from 1 to ``final_power_factor`` between start and end time."""

    kind: Literal["power_ramp"] = "power_ramp"
    start_time_s: float = Field(ge=0.0)
    end_time_s: float = Field(gt=0.0)
    final_power_factor: float = Field(ge=0.0)

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if self.end_time_s <= self.start_time_s:
            raise ValueError(
                f"end_time_s ({self.end_time_s} s) must be after start_time_s "
                f"({self.start_time_s} s)"
            )
        return self

    def event_times_s(self) -> tuple[float, ...]:  # noqa: D102
        return (self.start_time_s, self.end_time_s)

    def max_power_factor(self) -> float:  # noqa: D102
        return max(_NOMINAL_FACTOR, self.final_power_factor)


class MassFlowStep(_ScenarioBase):
    """Mass flow jumps from ṁ to ``flow_factor``·ṁ at ``time_s`` (e.g. pump coast-down step)."""

    kind: Literal["mass_flow_step"] = "mass_flow_step"
    time_s: float = Field(ge=0.0)
    flow_factor: float = Field(gt=0.0)

    def event_times_s(self) -> tuple[float, ...]:  # noqa: D102
        return (self.time_s,)

    def min_flow_factor(self) -> float:  # noqa: D102
        return min(_NOMINAL_FACTOR, self.flow_factor)


class InletTemperatureStep(_ScenarioBase):
    """Inlet temperature jumps to ``new_inlet_temperature_K`` at ``time_s``."""

    kind: Literal["inlet_temperature_step"] = "inlet_temperature_step"
    time_s: float = Field(ge=0.0)
    new_inlet_temperature_K: float = Field(gt=WATER_TRIPLE_POINT_K)

    def event_times_s(self) -> tuple[float, ...]:  # noqa: D102
        return (self.time_s,)

    def inlet_temperatures_K(self) -> tuple[float, ...]:  # noqa: D102
        return (self.new_inlet_temperature_K,)


class Tabulated(_ScenarioBase):
    """Piecewise-linear history of power factor, mass-flow factor and inlet temperature (ADR-0002).

    Values between breakpoints are interpolated linearly and held constant after the last one.
    Used by the Power Plant add-on to drive the hot rod from the plant model.
    """

    kind: Literal["tabulated"] = "tabulated"
    times_s: tuple[float, ...] = Field(min_length=_MIN_TABLE_POINTS)
    power_factor: tuple[float, ...] = Field(min_length=_MIN_TABLE_POINTS)
    flow_factor: tuple[float, ...] = Field(min_length=_MIN_TABLE_POINTS)
    inlet_temperature_K: tuple[float, ...] | None = None

    @model_validator(mode="after")
    def _check_table(self) -> Self:
        n = len(self.times_s)
        problems = []
        if self.times_s[0] != 0.0:
            problems.append(f"times_s must start at 0 (got {self.times_s[0]} s)")
        if any(b <= a for a, b in zip(self.times_s, self.times_s[1:], strict=False)):
            problems.append("times_s must be strictly increasing")
        columns = {"power_factor": self.power_factor, "flow_factor": self.flow_factor}
        if self.inlet_temperature_K is not None:
            columns["inlet_temperature_K"] = self.inlet_temperature_K
        for name, values in columns.items():
            if len(values) != n:
                problems.append(f"{name} has {len(values)} values for {n} times")
        if any(not v >= 0.0 for v in self.power_factor):
            problems.append("power_factor values must be ≥ 0")
        if any(not v > 0.0 for v in self.flow_factor):
            problems.append("flow_factor values must be > 0 (zero flow is outside the model)")
        if self.inlet_temperature_K is not None and any(
            not v > WATER_TRIPLE_POINT_K for v in self.inlet_temperature_K
        ):
            problems.append(f"inlet_temperature_K values must exceed {WATER_TRIPLE_POINT_K} K")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def event_times_s(self) -> tuple[float, ...]:  # noqa: D102
        return self.times_s[1:-1]

    def max_power_factor(self) -> float:  # noqa: D102
        return max(self.power_factor)

    def min_flow_factor(self) -> float:  # noqa: D102
        return min(self.flow_factor)

    def inlet_temperatures_K(self) -> tuple[float, ...]:  # noqa: D102
        return self.inlet_temperature_K or ()

    def operating_points(self) -> tuple[OperatingPoint, ...]:  # noqa: D102
        temps: tuple[float | None, ...] = self.inlet_temperature_K or (None,) * len(self.times_s)
        return tuple(zip(self.power_factor, self.flow_factor, temps, strict=True))


Scenario = Annotated[
    SteadyOnly | PowerStep | PowerRamp | MassFlowStep | InletTemperatureStep | Tabulated,
    Field(discriminator="kind"),
]
"""Any supported scenario, selected by its ``kind`` key."""
