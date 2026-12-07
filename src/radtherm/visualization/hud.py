"""Ride-the-Flow HUD values at a particle's position (master prompt §4B.4). Pure; no rendering.

Every value is the solver's, interpolated linearly in z between the solver's own nodes:

- per-cell quantities (T_w, T_clad,max, T_fuel,centreline, q″, h, Re) at the cell centres;
- T_b at its nodes (faces for steady; [z₀, centres, L] for transient);
- pressure at the faces.

Outside the outermost centres the end values are held. The accumulated pressure drop is
ΔP(z) = p(0) − p(z). The Qt overlay (Phase 12) reuses :class:`HudState`.

Owner: Siyam S. Buzuneh · Imran N. Abajebal (h, Re, p) · Geleta S. Jarso (fuel and clad values).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from radtherm.visualization.flow.field import FlowField, FlowSnapshot
from radtherm.visualization.style import TemperatureUnit

__all__ = ["HudState", "hud_lines", "hud_state"]


@dataclass(frozen=True)
class HudState:
    """HUD values (SI; temperatures in K).

    Attributes:
        z_m: Height (m). z_fraction: z / L.
        time_in_channel_s: Time since the particle entered at the inlet (s).
        time_s: Simulation time of the snapshot used (s).
        T_bulk_K, T_wall_K, T_clad_max_K, T_fuel_centre_K: Local temperatures.
        heat_flux_W_m2: q″. htc_W_m2K: h. reynolds: Re. velocity_m_s: u(z) (cell value).
        pressure_Pa: p(z). accumulated_dp_Pa: p(0) − p(z).
        regime: Flow regime of the cell.
    """

    z_m: float
    z_fraction: float
    time_in_channel_s: float
    time_s: float
    T_bulk_K: float
    T_wall_K: float
    T_clad_max_K: float
    T_fuel_centre_K: float
    heat_flux_W_m2: float
    htc_W_m2K: float
    reynolds: float
    velocity_m_s: float
    pressure_Pa: float
    accumulated_dp_Pa: float
    regime: str


def hud_state(
    flow: FlowField, snapshot: FlowSnapshot, z_m: float, time_in_channel_s: float
) -> HudState:
    """HUD values at height ``z_m`` for ``snapshot``.

    Raises:
        ValueError: If ``z_m`` is outside [0, L].
    """
    if not 0.0 <= z_m <= flow.length_m:
        raise ValueError(f"z = {z_m:g} m is outside the heated length [0, {flow.length_m}]")
    zc = flow.z_cells_m

    def cell(values: np.ndarray) -> float:
        return float(np.interp(z_m, zc, values))

    p = snapshot.pressure_faces_Pa
    p_here = float(np.interp(z_m, flow.z_faces_m, p))
    i = int(flow.cell_index(np.array([z_m]))[0])
    return HudState(
        z_m=float(z_m),
        z_fraction=float(z_m / flow.length_m),
        time_in_channel_s=float(time_in_channel_s),
        time_s=snapshot.time_s,
        T_bulk_K=float(np.interp(z_m, snapshot.bulk_z_m, snapshot.T_bulk_nodes_K)),
        T_wall_K=cell(snapshot.T_wall_K),
        T_clad_max_K=cell(snapshot.T_clad_max_K),
        T_fuel_centre_K=cell(snapshot.T_fuel_centre_K),
        heat_flux_W_m2=cell(snapshot.heat_flux_W_m2),
        htc_W_m2K=cell(snapshot.htc_W_m2K),
        reynolds=cell(snapshot.reynolds),
        velocity_m_s=float(snapshot.velocity_m_s[i]),
        pressure_Pa=p_here,
        accumulated_dp_Pa=float(p[0] - p_here),
        regime=snapshot.regimes[i],
    )


def hud_lines(state: HudState, unit: TemperatureUnit = TemperatureUnit.CELSIUS) -> list[str]:
    """Display lines of the HUD (temperatures in ``unit``)."""
    sym = unit.value

    def t(kelvin: float) -> str:
        return f"{float(unit.convert(kelvin)):.1f} {sym}"

    return [
        f"z = {state.z_m:.3f} m ({100.0 * state.z_fraction:.1f} % of L)",
        f"time in channel = {state.time_in_channel_s:.3f} s",
        f"T_b = {t(state.T_bulk_K)}   T_w = {t(state.T_wall_K)}",
        f"T_clad,max = {t(state.T_clad_max_K)}   T_fuel,CL = {t(state.T_fuel_centre_K)}",
        f"q'' = {state.heat_flux_W_m2 / 1e3:.1f} kW/m²   h = {state.htc_W_m2K / 1e3:.2f} kW/m²K",
        f"Re = {state.reynolds:,.0f} ({state.regime})   u = {state.velocity_m_s:.2f} m/s",
        f"p = {state.pressure_Pa / 1e6:.4f} MPa   "
        f"ΔP so far = {state.accumulated_dp_Pa / 1e3:.2f} kPa",
    ]
