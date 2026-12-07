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
    "PowerRamp",
    "PowerStep",
    "Scenario",
    "SteadyOnly",
]

_NOMINAL_FACTOR = 1.0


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


Scenario = Annotated[
    SteadyOnly | PowerStep | PowerRamp | MassFlowStep | InletTemperatureStep,
    Field(discriminator="kind"),
]
"""Any supported scenario, selected by its ``kind`` key."""
