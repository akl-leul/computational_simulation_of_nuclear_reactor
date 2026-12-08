"""Annunciator: alarm windows with priority, first-out, acknowledge and reset (PLAN §4.5).

An alarm whose condition comes true **latches** and is *unacknowledged* (flashing). Acknowledge
makes it steady. When the condition clears it stays latched ("cleared") until **reset**, which
is accepted only while the condition is clear. The first trip alarm of a trip is marked
first-out (kept in :class:`PlantState`).

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from radtherm.plant.config import PlantConfig
from radtherm.plant.protection import TRIP_SIGNALS
from radtherm.plant.state import AlarmWindow, PlantState

__all__ = [
    "ALARMS",
    "ALARM_TEXT",
    "AlarmDef",
    "acknowledge",
    "alarm_conditions",
    "initial_alarms",
    "reset",
    "update_alarms",
]

PRIORITY_TRIP = 1
PRIORITY_WARNING = 2
PRIORITY_ADVISORY = 3


@dataclass(frozen=True)
class AlarmDef:
    """One annunciator window."""

    id: str
    text: str
    priority: int
    trip: bool = False


_TRIP_DEFS = tuple(
    AlarmDef(f"TRIP {name.upper()}", f"Reactor trip: {name}", PRIORITY_TRIP, trip=True)
    for name in TRIP_SIGNALS
)
ALARMS: tuple[AlarmDef, ...] = (
    *_TRIP_DEFS,
    AlarmDef("REACTOR TRIPPED", "Reactor tripped", PRIORITY_TRIP),
    AlarmDef("TURBINE TRIPPED", "Turbine tripped", PRIORITY_TRIP),
    AlarmDef("PZR PRESSURE HIGH", "Pressurizer pressure high", PRIORITY_WARNING),
    AlarmDef("PZR PRESSURE LOW", "Pressurizer pressure low", PRIORITY_WARNING),
    AlarmDef("PZR LEVEL HIGH", "Pressurizer level high", PRIORITY_WARNING),
    AlarmDef("PZR LEVEL LOW", "Pressurizer level low", PRIORITY_WARNING),
    AlarmDef("SG LEVEL DEVIATION", "Steam generator level deviation", PRIORITY_WARNING),
    AlarmDef("RCP STOPPED", "Reactor coolant pump stopped", PRIORITY_WARNING),
    AlarmDef("T_AVG DEVIATION", "T_avg deviates from the program", PRIORITY_ADVISORY),
    AlarmDef("STEAM DUMP OPEN", "Steam dump open", PRIORITY_ADVISORY),
    AlarmDef("HOT ROD FROZEN", "Hot rod outside the single-phase model", PRIORITY_ADVISORY),
)
_IDS = tuple(a.id for a in ALARMS)
ALARM_TEXT: dict[str, str] = {a.id: a.text for a in ALARMS}
"""Window id → its text."""


def initial_alarms(conditions: tuple[bool, ...]) -> tuple[AlarmWindow, ...]:
    """Windows at start-up: standing conditions lit and already acknowledged."""
    return tuple(
        AlarmWindow(a.id, active=c, latched=c, acked=True)
        for a, c in zip(ALARMS, conditions, strict=True)
    )


def alarm_conditions(
    state: PlantState, cfg: PlantConfig, trip_conditions: tuple[bool, ...], t_ref_K: float
) -> tuple[bool, ...]:
    """Condition of every window in :data:`ALARMS` order."""
    an = cfg.annunciator
    p = state.pressurizer.pressure_Pa
    lvl = state.pressurizer.level_fraction
    sg_nom = cfg.steam_generators.nominal_level_fraction
    sg_dev = max(abs(x - sg_nom) for x in state.secondary.level_fraction)
    hot = state.hot_rod
    return (
        *trip_conditions,
        state.tripped,
        state.secondary.turbine_tripped,
        p > cfg.pressure_Pa + an.pressure_deviation_Pa,
        p < cfg.pressure_Pa - an.pressure_deviation_Pa,
        lvl > an.pressurizer_level_high,
        lvl < an.pressurizer_level_low,
        sg_dev > an.sg_level_deviation,
        not all(state.rcs.pump_running),
        abs(state.rcs.average_K - t_ref_K) > an.average_temperature_deviation_K,
        sum(state.secondary.dump_flow_kg_s) > 0.0,
        hot is not None and hot.frozen,
    )


_TRIP_IDS = frozenset(a.id for a in ALARMS if a.trip)


def update_alarms(
    alarms: tuple[AlarmWindow, ...], conditions: tuple[bool, ...]
) -> tuple[tuple[AlarmWindow, ...], tuple[str, ...]]:
    """New window states and the ids that just came in.

    The first trip window to come in while no trip window is marked first-out gets the mark.
    """
    has_first = any(a.first_out for a in alarms)
    out = []
    new = []
    for a, c in zip(alarms, conditions, strict=True):
        if c and not a.active and (not a.latched or a.acked):
            new.append(a.id)
            first = a.first_out or (a.id in _TRIP_IDS and not has_first)
            has_first = has_first or first
            out.append(AlarmWindow(a.id, active=True, latched=True, acked=False, first_out=first))
        else:
            out.append(replace(a, active=c))
    return tuple(out), tuple(new)


def _select(alarm_id: str | None) -> tuple[str, ...]:
    if alarm_id is None:
        return _IDS
    if alarm_id not in _IDS:
        raise KeyError(alarm_id)
    return (alarm_id,)


def acknowledge(
    alarms: tuple[AlarmWindow, ...], alarm_id: str | None = None
) -> tuple[AlarmWindow, ...]:
    """Acknowledge one window (or all).

    Raises:
        KeyError: For an unknown window id.
    """
    ids = _select(alarm_id)
    return tuple(replace(a, acked=True) if a.id in ids and a.latched else a for a in alarms)


def reset(alarms: tuple[AlarmWindow, ...], alarm_id: str | None = None) -> tuple[AlarmWindow, ...]:
    """Reset latched, cleared windows (one or all); active ones stay lit.

    Raises:
        KeyError: For an unknown window id.
    """
    ids = _select(alarm_id)
    return tuple(
        AlarmWindow(a.id) if a.id in ids and a.latched and not a.active else a for a in alarms
    )
