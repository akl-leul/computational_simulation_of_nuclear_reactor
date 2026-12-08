"""Time-dependent channel boundary conditions of the transient scenarios.

Owner: Imran N. Abajebal.

Like the power factor G(t) (eq. 1), steps are right-continuous: the new value applies for
t ≥ t_event. The fission-power factor itself lives in ``heat_generation.power_factor``.

    mass_flow_step (t_s, f):            ṁ(t) = ṁ₀ for t < t_s, f ṁ₀ for t ≥ t_s
    inlet_temperature_step (t_s, T):    T_in(t) = T_in,0 for t < t_s, T for t ≥ t_s
    tabulated (t_k, f_k, T_k):          linear between breakpoints, held after the last
                                        (T_in,0 if the table has no inlet temperatures)
    all other scenarios:                ṁ(t) = ṁ₀, T_in(t) = T_in,0
"""

from __future__ import annotations

import math

import numpy as np

from radtherm.config.case import RadthermCase
from radtherm.config.scenarios import InletTemperatureStep, MassFlowStep, Scenario, Tabulated
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["inlet_temperature_K", "mass_flow_factor", "mass_flow_kg_s"]

_NOMINAL_FLOW_FACTOR = 1.0


def _check_time(t_s: float) -> None:
    if not (math.isfinite(t_s) and t_s >= 0.0):
        raise PhysicsRangeError(f"time must be finite and ≥ 0 (got {t_s} s)")


def mass_flow_factor(t_s: float, scenario: Scenario) -> float:
    """Mass-flow factor ṁ(t)/ṁ₀ of a scenario (-)."""
    _check_time(t_s)
    if isinstance(scenario, MassFlowStep) and t_s >= scenario.time_s:
        return scenario.flow_factor
    if isinstance(scenario, Tabulated):
        return float(np.interp(t_s, scenario.times_s, scenario.flow_factor))
    return _NOMINAL_FLOW_FACTOR


def mass_flow_kg_s(t_s: float, case: RadthermCase) -> float:
    """Channel mass flow ṁ(t) (kg/s)."""
    return case.operating.mass_flow_kg_s * mass_flow_factor(t_s, case.scenario)


def inlet_temperature_K(t_s: float, case: RadthermCase) -> float:
    """Coolant inlet temperature T_in(t) (K)."""
    _check_time(t_s)
    sc = case.scenario
    if isinstance(sc, InletTemperatureStep) and t_s >= sc.time_s:
        return sc.new_inlet_temperature_K
    if isinstance(sc, Tabulated) and sc.inlet_temperature_K is not None:
        return float(np.interp(t_s, sc.times_s, sc.inlet_temperature_K))
    return case.operating.inlet_temperature_K
