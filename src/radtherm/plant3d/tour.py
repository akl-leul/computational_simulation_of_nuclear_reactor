"""Guided tour of the plant (M9; pure: no Panda3D, no Qt).

A tour is a list of stops. Each stop names a zone, optionally a part to frame, a travel time
from the previous stop, a dwell time, and a caption template. The template is filled from
:func:`caption_values`, which reads the live :class:`PlantState`, so the captions always
describe what the model is doing right now. :class:`TourTimeline` maps tour time to the stop,
phase and fraction; the view turns that into camera poses, and the MP4 export renders
``frame_count(fps)`` frames.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from radtherm.plant.state import PlantState
from radtherm.plant3d.navigation import Pose, Transition
from radtherm.utils.units import kelvin_to_celsius

MW = 1e6
MPA = 1e6
TONNE = 1e3


@dataclass(frozen=True)
class TourStop:
    """One stop: zone, part to frame (``None``: the zone's own view), times (s), caption."""

    zone: str
    key: str | None
    travel_s: float
    dwell_s: float
    caption: str

    def __post_init__(self) -> None:
        if self.travel_s < 0.0 or self.dwell_s <= 0.0:
            raise ValueError("a tour stop needs travel ≥ 0 s and dwell > 0 s")


def caption_values(state: PlantState) -> dict[str, float | str]:
    """Named live values for the caption templates (display units: MW, MPa, °C, %, t/s)."""
    sec, rcs, pzr = state.secondary, state.rcs, state.pressurizer
    return {
        "power_pct": 100.0 * state.power_fraction,
        "thermal_MW": state.thermal_power_W / MW,
        "electric_MW": sec.electric_W / MW,
        "loops": len(rcs.hot_leg_K),
        "flow_t_s": rcs.total_flow_kg_s / TONNE,
        "pressure_MPa": pzr.pressure_Pa / MPA,
        "pzr_level_pct": 100.0 * pzr.level_fraction,
        "t_in_C": kelvin_to_celsius(state.core_inlet_K),
        "t_out_C": kelvin_to_celsius(rcs.upper_plenum_K),
        "fuel_C": kelvin_to_celsius(state.fuel_K),
        "rho_pcm": state.reactivity_pcm,
        "steam_MPa": sum(sec.steam_pressure_Pa) / len(sec.steam_pressure_Pa) / MPA,
        "sg_level_pct": 100.0 * sum(sec.level_fraction) / len(sec.level_fraction),
        "turbine_pct": 100.0 * sec.turbine_speed,
        "condenser_MW": sec.condenser_W / MW,
        "status": f"tripped ({state.trip_cause})" if state.tripped else "at power",
    }


def caption(stop: TourStop, state: PlantState) -> str:
    """The stop's caption for this snapshot."""
    return stop.caption.format(**caption_values(state))


DEFAULT_TOUR: tuple[TourStop, ...] = (
    TourStop(
        "site",
        None,
        0.0,
        6.0,
        "A generic pressurized-water reactor, {status}: {thermal_MW:.0f} MW of heat give "
        "{electric_MW:.0f} MW of electricity ({power_pct:.0f} % power).",
    ),
    TourStop(
        "containment",
        None,
        3.0,
        6.0,
        "Inside the containment, {loops} loops pump {flow_t_s:.1f} tonnes of water per second "
        "at {pressure_MPa:.1f} MPa, so it stays liquid.",
    ),
    TourStop(
        "vessel",
        "vessel",
        3.0,
        6.0,
        "Water enters the core at {t_in_C:.0f} °C and leaves the vessel at {t_out_C:.0f} °C.",
    ),
    TourStop(
        "assembly",
        None,
        3.0,
        6.0,
        "Control rods set the reactivity, now {rho_pcm:+.0f} pcm; the fuel averages "
        "{fuel_C:.0f} °C.",
    ),
    TourStop(
        "containment",
        "pressurizer",
        3.0,
        5.0,
        "The pressurizer holds {pressure_MPa:.2f} MPa with heaters and spray; its level is "
        "{pzr_level_pct:.0f} %.",
    ),
    TourStop(
        "containment",
        "sg1",
        3.0,
        5.0,
        "Steam generators boil the secondary water at {steam_MPa:.1f} MPa; their mean level is "
        "{sg_level_pct:.0f} %.",
    ),
    TourStop(
        "turbine_hall",
        "turbine",
        3.0,
        6.0,
        "The turbine runs at {turbine_pct:.0f} % speed; the condenser rejects "
        "{condenser_MW:.0f} MW to the cooling towers.",
    ),
)
"""The bundled tour (about a minute and a quarter)."""

Phase = Literal["travel", "dwell"]


@dataclass(frozen=True)
class TourPoint:
    """Where the tour is: stop index, phase and fraction of that phase (0 … 1)."""

    index: int
    phase: Phase
    fraction: float


class TourTimeline:
    """Tour time ↔ stops. The first stop's travel is skipped (the tour starts there)."""

    def __init__(self, stops: tuple[TourStop, ...] = DEFAULT_TOUR) -> None:
        if not stops:
            raise ValueError("a tour needs at least one stop")
        self.stops = stops
        self._spans: list[tuple[float, float, float]] = []  # (start, travel, dwell)
        t = 0.0
        for i, s in enumerate(stops):
            travel = 0.0 if i == 0 else s.travel_s
            self._spans.append((t, travel, s.dwell_s))
            t += travel + s.dwell_s
        self.duration_s = t

    def at(self, t_s: float) -> TourPoint:
        """The tour point at time ``t_s`` (clamped to the tour)."""
        t = min(max(t_s, 0.0), self.duration_s)
        for i, (start, travel, dwell) in enumerate(self._spans):
            if t < start + travel:
                return TourPoint(i, "travel", (t - start) / travel)
            if t < start + travel + dwell or i == len(self._spans) - 1:
                return TourPoint(i, "dwell", min((t - start - travel) / dwell, 1.0))
        raise AssertionError("unreachable")  # pragma: no cover

    def start_of(self, index: int) -> float:
        """Tour time at which stop ``index`` begins its travel."""
        return self._spans[index][0]

    def frame_count(self, fps: float) -> int:
        """Frames of a video of the whole tour (duration × fps, rounded)."""
        if fps <= 0.0:
            raise ValueError("fps must be positive")
        return round(self.duration_s * fps)

    def frame_times(self, fps: float) -> list[float]:
        """Tour time of every video frame."""
        return [i / fps for i in range(self.frame_count(fps))]


def ease(fraction: float) -> float:
    """Smooth start and stop (cosine ease) for camera travel."""
    return 0.5 - 0.5 * math.cos(math.pi * min(max(fraction, 0.0), 1.0))


DWELL_ORBIT_DEG = 12.0
"""The camera circles its target by this much during a stop, so the picture is never still."""


def drift(pose: Pose, fraction: float) -> Pose:
    """``pose`` turned about the vertical through its target by ``fraction`` × DWELL_ORBIT_DEG."""
    a = math.radians(DWELL_ORBIT_DEG * ease(fraction))
    tx, ty, _ = pose.target
    dx, dy = pose.pos[0] - tx, pose.pos[1] - ty
    c, s = math.cos(a), math.sin(a)
    return Pose((tx + c * dx - s * dy, ty + s * dx + c * dy, pose.pos[2]), pose.target)


def tour_pose(timeline: TourTimeline, poses: list[Pose], t_s: float) -> tuple[int, Pose]:
    """Stop index and camera pose at tour time ``t_s``.

    Args:
        timeline: The tour.
        poses: The camera pose of each stop (the view resolves zones and parts to poses).
        t_s: Tour time (s).

    Raises:
        ValueError: If there is not one pose per stop.
    """
    if len(poses) != len(timeline.stops):
        raise ValueError("one camera pose per tour stop is needed")
    p = timeline.at(t_s)
    i = p.index
    if p.phase == "travel":
        move = Transition(drift(poses[i - 1], 1.0), poses[i], 1.0)
        return i, move.at(p.fraction)
    return i, drift(poses[i], p.fraction)
