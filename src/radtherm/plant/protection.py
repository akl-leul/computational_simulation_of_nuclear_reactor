"""Simplified reactor protection (PLAN §4.5): trip signals, delays and first-out.

Each signal compares a state value with a configured setpoint. A trip happens when a signal
has been true for its delay (the turbine-trip signal has none); the first one recorded is the
first-out cause (``PlantModel.trip`` keeps the first). Low-pressure, low-flow and turbine-trip
signals are blocked below the "at power" permissive (one simplified permissive for all three).

Overtemperature ΔT (simplified): trip when the largest loop ΔT exceeds

    ΔT_100 · [K1 − K2 (T_avg − T_avg,100) + K3 (p − p_nom)]

Educational only: no real-plant setpoints, logic trains or security details.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState

__all__ = ["TRIP_SIGNALS", "trip_conditions", "tripped_signal", "update_timers"]

TRIP_SIGNALS: tuple[str, ...] = (
    "high neutron flux",
    "high pressurizer pressure",
    "low pressurizer pressure",
    "low RCS flow",
    "high T_avg",
    "overtemperature ΔT",
    "turbine trip",
)
"""Signal names, also the trip causes shown first-out."""

TURBINE_TRIP_INDEX = TRIP_SIGNALS.index("turbine trip")


def trip_conditions(state: PlantState, cfg: PlantConfig) -> tuple[bool, ...]:
    """Whether each signal of :data:`TRIP_SIGNALS` is beyond its setpoint now."""
    pr = cfg.protection
    at_power = state.n > pr.permissive_power_fraction
    p = state.pressurizer.pressure_Pa
    rcs = state.rcs
    t_avg = rcs.average_K
    t_avg_100 = cfg.average_temperature_program_K(1.0)
    dt_100 = cfg.vessel_outlet_temperature_K() - cfg.cold_leg_temperature_K
    dt_loop = max(h - c for h, c in zip(rcs.hot_leg_K, rcs.cold_leg_K, strict=True))
    otdt = dt_100 * (
        pr.otdt_k1
        - pr.otdt_k2_per_K * (t_avg - t_avg_100)
        + pr.otdt_k3_per_Pa * (p - cfg.pressure_Pa)
    )
    low_flow = min(rcs.loop_flow_kg_s) < pr.low_flow_fraction * cfg.loop_flow_kg_s
    return (
        state.n > pr.high_flux_fraction,
        p > pr.high_pressure_Pa,
        at_power and p < pr.low_pressure_Pa,
        at_power and low_flow,
        t_avg > pr.high_average_temperature_K,
        dt_loop > otdt,
        at_power and state.secondary.turbine_tripped,
    )


def update_timers(
    timers: tuple[float, ...], conditions: tuple[bool, ...], dt_s: float
) -> tuple[float, ...]:
    """Time each signal has been continuously true (0 when false)."""
    return tuple(t + dt_s if c else 0.0 for t, c in zip(timers, conditions, strict=True))


def tripped_signal(timers: tuple[float, ...], delay_s: float) -> str | None:
    """The first signal (in :data:`TRIP_SIGNALS` order) past its delay, or None."""
    for i, t in enumerate(timers):
        delay = 0.0 if i == TURBINE_TRIP_INDEX else delay_s
        if t > 0.0 and t >= delay:
            return TRIP_SIGNALS[i]
    return None
