"""Scenario event timeline and the pump/flow state (master prompt §4B.3, "see when it flows").

Event labels are built from the scenario's own values (time, factors), never hard-coded numbers.
The flow state comes from the computed ṁ(t) relative to the nominal ṁ (Phase 11 Q3):

- FLOWING: ṁ ≥ 95 % of nominal;
- STARTING: below that and rising;
- REDUCED: below that and not rising;
- STOPPED: below ``MIN_MASS_FLOW_KG_S``. Validation rejects such runs (ṁ = 0 is outside the
  model), so this state exists only for completeness.

Owner: Siyam S. Buzuneh · Leul A. Kassahun (timeline API for the GUI).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

from radtherm.config import RadthermCase
from radtherm.config.constants import MIN_MASS_FLOW_KG_S
from radtherm.config.scenarios import (
    InletTemperatureStep,
    MassFlowStep,
    PowerRamp,
    PowerStep,
)

__all__ = [
    "FLOWING_FRACTION",
    "FlowState",
    "TimelineEvent",
    "flow_state",
    "flow_states",
    "timeline_events",
]

FLOWING_FRACTION = 0.95
"""ṁ / ṁ_nominal at or above which the flow counts as FLOWING."""
_RISING_TOLERANCE = 1e-12
"""Relative ṁ change below which the flow is not considered rising."""


class FlowState(StrEnum):
    """Pump / flow status shown on screen."""

    FLOWING = "FLOWING"
    REDUCED = "REDUCED"
    STARTING = "STARTING"
    STOPPED = "STOPPED"


@dataclass(frozen=True)
class TimelineEvent:
    """One scenario event on the timeline."""

    time_s: float
    label: str


def timeline_events(case: RadthermCase) -> tuple[TimelineEvent, ...]:
    """The scenario's events, in time order, with labels from the scenario values."""
    s = case.scenario
    if isinstance(s, PowerStep):
        return (TimelineEvent(s.time_s, f"power step ×{s.power_factor:g} at t = {s.time_s:g} s"),)
    if isinstance(s, PowerRamp):
        return (
            TimelineEvent(s.start_time_s, f"power ramp starts at t = {s.start_time_s:g} s"),
            TimelineEvent(
                s.end_time_s,
                f"power ramp ends (×{s.final_power_factor:g}) at t = {s.end_time_s:g} s",
            ),
        )
    if isinstance(s, MassFlowStep):
        return (TimelineEvent(s.time_s, f"flow step ×{s.flow_factor:g} at t = {s.time_s:g} s"),)
    if isinstance(s, InletTemperatureStep):
        celsius = s.new_inlet_temperature_K - 273.15
        return (TimelineEvent(s.time_s, f"inlet T step to {celsius:.1f} °C at t = {s.time_s:g} s"),)
    return ()


def flow_state(mass_flow_kg_s: float, nominal_kg_s: float, previous_kg_s: float) -> FlowState:
    """Flow state from the current ṁ, the nominal ṁ and the ṁ of the previous snapshot."""
    if mass_flow_kg_s < MIN_MASS_FLOW_KG_S:
        return FlowState.STOPPED
    if mass_flow_kg_s >= FLOWING_FRACTION * nominal_kg_s:
        return FlowState.FLOWING
    if mass_flow_kg_s > previous_kg_s * (1.0 + _RISING_TOLERANCE):
        return FlowState.STARTING
    return FlowState.REDUCED


def flow_states(mass_flow_kg_s: NDArray[np.float64], nominal_kg_s: float) -> list[FlowState]:
    """Flow state of every snapshot (the first is compared with itself: not rising)."""
    m = np.asarray(mass_flow_kg_s, dtype=np.float64)
    previous = np.concatenate(([m[0]], m[:-1]))
    return [flow_state(float(a), nominal_kg_s, float(b)) for a, b in zip(m, previous, strict=True)]
