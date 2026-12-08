"""Plant state → visual values: the one place where the 3D world reads the plant.

:func:`visual_state` is pure, so "what the 3D view shows equals the state" is tested exactly,
without a GPU. The 3D world only applies a :class:`VisualState`. Nothing here computes physics:
values come straight from :class:`~radtherm.plant.state.PlantState`, except the illustrative
radial power shape (the plant model is lumped) and fixed visual scale factors.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState
from radtherm.plant3d.assetlib import LEG_RADIUS_M
from radtherm.plant3d.layout import radial_power_shape

__all__ = [
    "COLOUR_STOPS",
    "LEG_COLOUR_RANGE_K",
    "VisualState",
    "glow_scale",
    "interpolate",
    "temperature_rgb",
    "visual_state",
]

RGB = tuple[float, float, float]

LEG_COLOUR_RANGE_K = (540.0, 620.0)
"""Temperatures at the blue and red ends of the pipe colour map (K)."""
COLOUR_STOPS: tuple[RGB, ...] = (
    (0.13, 0.30, 0.85),
    (0.20, 0.70, 0.90),
    (0.95, 0.90, 0.30),
    (0.95, 0.50, 0.10),
    (0.85, 0.10, 0.10),
)
"""Blue → cyan → yellow → orange → red, evenly spaced over :data:`LEG_COLOUR_RANGE_K`."""
VISUAL_COOLANT_DENSITY = 720.0
"""Fixed density (kg/m³) for the particle speed v = W / (ρ A): a visual scale, not physics."""
RCP_REV_S = 20.0
"""Pump shaft at full speed (rev/s, about 1 200 rpm)."""
TURBINE_REV_S = 25.0
"""Turbine-generator at rated speed (rev/s, 1 500 rpm, a 4-pole 50 Hz set)."""
GLOW_MAX = 2.0
"""Clamp of the assembly glow (relative power × core power)."""
FLAG_SWITCH = 0.5
"""Interpolation weight at which on/off flags switch to the newer snapshot."""


GLOW_TINT = (0.9, 0.45, 0.1)
"""How much each colour channel brightens per unit of glow (a warm, orange-white glow)."""


def glow_scale(glow: float) -> tuple[float, float, float, float]:
    """Colour scale of an assembly with ``glow`` (relative power × core power), RGBA."""
    g = min(max(glow, 0.0), GLOW_MAX)
    return (1.0 + GLOW_TINT[0] * g, 1.0 + GLOW_TINT[1] * g, 1.0 + GLOW_TINT[2] * g, 1.0)


def temperature_rgb(temp_K: float, lo_K: float, hi_K: float) -> RGB:
    """Colour of ``temp_K`` on :data:`COLOUR_STOPS` between ``lo_K`` and ``hi_K`` (clamped)."""
    t = min(max((temp_K - lo_K) / (hi_K - lo_K), 0.0), 1.0)
    x = t * (len(COLOUR_STOPS) - 1)
    k = min(int(x), len(COLOUR_STOPS) - 2)
    f = x - k
    a, b = COLOUR_STOPS[k], COLOUR_STOPS[k + 1]
    return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2]))


@dataclass(frozen=True)
class VisualState:
    """Everything the 3D world shows, per frame.

    Attributes:
        time_s: Plant time of the snapshot.
        leg_temperature_K: Per loop, (hot leg, crossover leg = SG outlet, cold leg, steam line =
            SG saturation) temperatures.
        leg_rgb: Per loop, the colours of those legs.
        particle_speed_m_s: Per loop, coolant particle speed v = W / (ρ_vis A_leg) per leg
            (hot, crossover, cold) and the steam line (steam flow share / ρ_steam_vis A).
        pump_rev_s: Per loop, the pump shaft rate (rev/s) = pump speed × RCP_REV_S.
        turbine_rev_s: Turbine-generator shaft rate (rev/s).
        rod_insertion: Per bank (config order), insertion 0 out … 1 in.
        assembly_glow: Per assembly (layout order), radial shape × thermal power fraction.
        power_fraction: Thermal power / full power (fission + decay).
        pressurizer_level: Pressurizer level fraction.
        sg_level: Per loop, SG narrow-range level fraction.
        plume: Heat rejected by the condenser / its full-power value (0 … ≈1).
        beacon: An alarm flashes (unacknowledged) or the reactor is tripped.
        tripped: Reactor tripped.
    """

    time_s: float
    leg_temperature_K: tuple[tuple[float, float, float, float], ...]
    leg_rgb: tuple[tuple[RGB, RGB, RGB, RGB], ...]
    particle_speed_m_s: tuple[tuple[float, float, float, float], ...]
    pump_rev_s: tuple[float, ...]
    turbine_rev_s: float
    rod_insertion: tuple[float, ...]
    assembly_glow: tuple[float, ...]
    power_fraction: float
    pressurizer_level: float
    sg_level: tuple[float, ...]
    plume: float
    beacon: bool
    tripped: bool


STEAM_VISUAL_DENSITY = 36.0
"""Steam density for the steam-line particle speed (kg/m³, about 6.9 MPa saturated)."""


def _area(leg: str) -> float:
    return math.pi * LEG_RADIUS_M[leg] ** 2


def visual_state(
    state: PlantState, cfg: PlantConfig, condenser_full_W: float | None = None
) -> VisualState:
    """Map a plant snapshot to visual values.

    Args:
        state: The snapshot.
        cfg: Its plant configuration.
        condenser_full_W: Condenser heat at full power (default: thermal − electric output at
            full power from the turbine efficiency).
    """
    rcs, sec = state.rcs, state.secondary
    lo, hi = LEG_COLOUR_RANGE_K
    loops = len(rcs.hot_leg_K)
    steam_K = sec.steam_temperature_K
    temps = tuple(
        (
            rcs.hot_leg_K[k],
            rcs.sg_outlet_K[k],
            rcs.cold_leg_K[k],
            steam_K[k],
        )
        for k in range(loops)
    )
    rgb = tuple(
        (
            temperature_rgb(t[0], lo, hi),
            temperature_rgb(t[1], lo, hi),
            temperature_rgb(t[2], lo, hi),
            temperature_rgb(t[3], lo, hi),
        )
        for t in temps
    )
    speeds = []
    for k in range(loops):
        w = rcs.loop_flow_kg_s[k]
        steam = sec.turbine_flow_kg_s[k] + sec.dump_flow_kg_s[k]
        speeds.append(
            (
                w / (VISUAL_COOLANT_DENSITY * _area("hot_leg")),
                w / (VISUAL_COOLANT_DENSITY * _area("crossover_leg")),
                w / (VISUAL_COOLANT_DENSITY * _area("cold_leg")),
                steam / (STEAM_VISUAL_DENSITY * _area("steam_line")),
            )
        )
    power = state.power_fraction
    glow = tuple(min(max(s * power, 0.0), GLOW_MAX) for s in radial_power_shape())
    if condenser_full_W is None:
        condenser_full_W = cfg.core.thermal_power_W * (1.0 - cfg.turbine.efficiency)
    beacon = state.tripped or any(a.flashing for a in state.alarms)
    return VisualState(
        time_s=state.time_s,
        leg_temperature_K=temps,
        leg_rgb=rgb,
        particle_speed_m_s=tuple(speeds),
        pump_rev_s=tuple(s * RCP_REV_S for s in rcs.pump_speed),
        turbine_rev_s=sec.turbine_speed * TURBINE_REV_S,
        rod_insertion=state.rod_insertion,
        assembly_glow=glow,
        power_fraction=power,
        pressurizer_level=state.pressurizer.level_fraction,
        sg_level=sec.level_fraction,
        plume=max(sec.condenser_W, 0.0) / condenser_full_W,
        beacon=beacon,
        tripped=state.tripped,
    )


def _lerp(a: float, b: float, t: float) -> float:
    return (1.0 - t) * a + t * b  # exact at both ends


def _lerp_tuple(a: tuple[float, ...], b: tuple[float, ...], t: float) -> tuple[float, ...]:
    return tuple(_lerp(x, y, t) for x, y in zip(a, b, strict=True))


def interpolate(a: VisualState, b: VisualState, t: float) -> VisualState:
    """Blend two snapshots (t = 0 → a, 1 → b) so the 3D view moves smoothly between steps.

    Flags (beacon, trip) switch at t ≥ 0.5; numbers blend linearly.
    """
    t = min(max(t, 0.0), 1.0)
    late = b if t >= FLAG_SWITCH else a
    return VisualState(
        time_s=_lerp(a.time_s, b.time_s, t),
        leg_temperature_K=tuple(
            _lerp_tuple(x, y, t)  # type: ignore[misc]
            for x, y in zip(a.leg_temperature_K, b.leg_temperature_K, strict=True)
        ),
        leg_rgb=tuple(
            tuple(_lerp_tuple(cx, cy, t) for cx, cy in zip(x, y, strict=True))  # type: ignore[misc]
            for x, y in zip(a.leg_rgb, b.leg_rgb, strict=True)
        ),
        particle_speed_m_s=tuple(
            _lerp_tuple(x, y, t)  # type: ignore[misc]
            for x, y in zip(a.particle_speed_m_s, b.particle_speed_m_s, strict=True)
        ),
        pump_rev_s=_lerp_tuple(a.pump_rev_s, b.pump_rev_s, t),
        turbine_rev_s=_lerp(a.turbine_rev_s, b.turbine_rev_s, t),
        rod_insertion=_lerp_tuple(a.rod_insertion, b.rod_insertion, t),
        assembly_glow=_lerp_tuple(a.assembly_glow, b.assembly_glow, t),
        power_fraction=_lerp(a.power_fraction, b.power_fraction, t),
        pressurizer_level=_lerp(a.pressurizer_level, b.pressurizer_level, t),
        sg_level=_lerp_tuple(a.sg_level, b.sg_level, t),
        plume=_lerp(a.plume, b.plume, t),
        beacon=late.beacon,
        tripped=late.tripped,
    )


def wall_display_text(vis: VisualState) -> str:
    """The control room's large wall display: the plant's headline values.

    Power and levels are fractions shown as %; one line per value.
    """
    sg = "  ".join(f"{100.0 * lv:.0f}" for lv in vis.sg_level)
    lines = [
        f"REACTOR POWER   {100.0 * vis.power_fraction:6.1f} %",
        f"PZR LEVEL       {100.0 * vis.pressurizer_level:6.1f} %",
        f"SG LEVELS (%)   {sg}",
        "REACTOR TRIPPED" if vis.tripped else "REACTOR AT POWER",
    ]
    return "\n".join(lines)
