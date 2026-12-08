"""Reactor coolant system: pump flow (eq. P7–P8) and the primary thermal nodes (eq. P5–P6, P10).

**Nodes** (well-mixed, constant mass, constant c_p): fuel, core moderator, upper plenum,
downcomer (with the lower plenum), and per loop hot leg → SG inlet node → SG outlet node → cold
leg (with the crossover leg and the pump). The heated core flow is W_c = (1 − b) W, the bypass
W_b = b W goes from the downcomer straight to the upper plenum. Each SG node gives
Q = UA_node (T_node − T_s) to its secondary (two nodes per SG approximate the log-mean ΔT of
eq. P10). Transport delays are represented by the nodes' residence times τ = M/W (first-order
mixing instead of plug flow; a documented simplification).

One backward-Euler step with the flows, the power and the secondary temperatures held over the
step is a linear system of 4 + 4 N_loops equations, solved directly. Summing its rows gives
Σ C_i ΔT_i / Δt = P − Σ Q_SG exactly: the step conserves energy (PV10).

**Pumps:** τ dW/dt = W_n s² − W|W|/W_n per loop, i.e. head ∝ s² against friction ∝ W² with the
inertia lumped into τ. A stopped pump (s = 0) coasts down as W = W_0/(1 + t/τ) (eq. P8, PV6).
The flow of a stopped loop never falls below a natural-circulation floor (simplified: a fixed
fraction of nominal flow, no reverse flow).

Owner: Imran N. Abajebal.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from radtherm.plant.config import PlantConfig
from radtherm.utils.exceptions import PlantRangeError

__all__ = [
    "PrimaryParameters",
    "PrimaryTemperatures",
    "coastdown_flow",
    "pump_flow_step",
    "sg_node_coupling",
    "solve_primary",
]

FloatArray = NDArray[np.float64]

N_SHARED = 4
"""Fuel, moderator, upper plenum, downcomer."""
N_PER_LOOP = 4
"""Hot leg, SG inlet node, SG outlet node, cold leg."""
SG_NODES = 2


def sg_node_coupling(hot_K: float, cold_K: float, steam_K: float) -> tuple[float, float]:
    """Steady two-node SG: (T of the inlet node, x = UA_node / (W c_p)).

    From W c_p (T_h − T_1) = UA (T_1 − T_s) and W c_p (T_1 − T_c) = UA (T_c − T_s):
    T_1 = T_s + √((T_h − T_s)(T_c − T_s)) and x = (T_1 − T_c)/(T_c − T_s).

    Raises:
        PlantRangeError: Unless T_h > T_c > T_s.
    """
    if not hot_K > cold_K > steam_K:
        raise PlantRangeError("the SG needs T_hot > T_cold > T_steam")
    t1 = steam_K + math.sqrt((hot_K - steam_K) * (cold_K - steam_K))
    return t1, (t1 - cold_K) / (cold_K - steam_K)


@dataclass(frozen=True)
class PrimaryParameters:
    """Heat capacities (J/K), conductances (W/K) and flow constants of the RCS."""

    loops: int
    specific_heat_J_kgK: float
    fuel_J_K: float
    moderator_J_K: float
    upper_plenum_J_K: float
    downcomer_J_K: float
    hot_leg_J_K: float
    sg_node_J_K: float
    cold_leg_J_K: float
    fuel_conductance_W_K: float
    sg_node_ua_W_K: float
    bypass_fraction: float
    nominal_loop_flow_kg_s: float
    coastdown_time_constant_s: float
    natural_circulation_kg_s: float
    node_masses_kg: tuple[float, ...]
    """Coolant mass of every node in solve order (0 for the fuel): for the surge volume."""

    @classmethod
    def from_config(cls, cfg: PlantConfig, sg_node_ua_W_K: float) -> PrimaryParameters:
        """Parameters from the plant configuration and the calibrated UA per SG node."""
        cp = cfg.coolant.specific_heat_J_kgK
        r = cfg.rcs
        m_mod = cfg.core.coolant_volume_m3 * cfg.coolant.density_kg_m3
        m_sg = r.sg_primary_mass_kg / SG_NODES
        loop = (r.hot_leg_mass_kg, m_sg, m_sg, r.cold_leg_mass_kg)
        return cls(
            loops=cfg.loops,
            specific_heat_J_kgK=cp,
            fuel_J_K=cfg.fuel_heat_capacity_J_K,
            moderator_J_K=m_mod * cp,
            upper_plenum_J_K=r.upper_plenum_mass_kg * cp,
            downcomer_J_K=r.downcomer_mass_kg * cp,
            hot_leg_J_K=r.hot_leg_mass_kg * cp,
            sg_node_J_K=m_sg * cp,
            cold_leg_J_K=r.cold_leg_mass_kg * cp,
            fuel_conductance_W_K=1.0 / cfg.fuel_to_moderator_resistance_K_W,
            sg_node_ua_W_K=sg_node_ua_W_K,
            bypass_fraction=cfg.core.bypass_fraction,
            nominal_loop_flow_kg_s=cfg.loop_flow_kg_s,
            coastdown_time_constant_s=cfg.pumps.coastdown_time_constant_s,
            natural_circulation_kg_s=cfg.pumps.natural_circulation_fraction * cfg.loop_flow_kg_s,
            node_masses_kg=(0.0, m_mod, r.upper_plenum_mass_kg, r.downcomer_mass_kg)
            + loop * cfg.loops,
        )

    @property
    def capacities_J_K(self) -> FloatArray:
        """C_i of every node in solve order."""
        loop = [self.hot_leg_J_K, self.sg_node_J_K, self.sg_node_J_K, self.cold_leg_J_K]
        shared = [self.fuel_J_K, self.moderator_J_K, self.upper_plenum_J_K, self.downcomer_J_K]
        return np.asarray(shared + loop * self.loops, dtype=np.float64)


@dataclass(frozen=True)
class PrimaryTemperatures:
    """Node temperatures (K); per-loop tuples have one entry per loop."""

    fuel_K: float
    moderator_K: float
    upper_plenum_K: float
    downcomer_K: float
    hot_leg_K: tuple[float, ...]
    sg_inlet_K: tuple[float, ...]
    sg_outlet_K: tuple[float, ...]
    cold_leg_K: tuple[float, ...]

    def vector(self) -> FloatArray:
        """All temperatures in solve order."""
        out = [self.fuel_K, self.moderator_K, self.upper_plenum_K, self.downcomer_K]
        for k in range(len(self.hot_leg_K)):
            out += [self.hot_leg_K[k], self.sg_inlet_K[k], self.sg_outlet_K[k], self.cold_leg_K[k]]
        return np.asarray(out, dtype=np.float64)

    @classmethod
    def from_vector(cls, t: FloatArray, loops: int) -> PrimaryTemperatures:
        """Inverse of :meth:`vector`."""
        loop = t[N_SHARED:].reshape(loops, N_PER_LOOP)
        return cls(
            float(t[0]),
            float(t[1]),
            float(t[2]),
            float(t[3]),
            tuple(float(v) for v in loop[:, 0]),
            tuple(float(v) for v in loop[:, 1]),
            tuple(float(v) for v in loop[:, 2]),
            tuple(float(v) for v in loop[:, 3]),
        )


def solve_primary(
    p: PrimaryParameters,
    temps: PrimaryTemperatures,
    power_W: float,
    loop_flows_kg_s: tuple[float, ...],
    steam_K: tuple[float, ...],
    dt_s: float,
) -> tuple[PrimaryTemperatures, tuple[float, ...]]:
    """One backward-Euler step of all primary nodes.

    Returns:
        (new temperatures, heat to each SG secondary over the step, W).

    Raises:
        PlantRangeError: If a loop flow is not positive.
    """
    if min(loop_flows_kg_s) <= 0.0:
        raise PlantRangeError("loop flow must be > 0 (zero flow is outside the model)")
    cp = p.specific_heat_J_kgK
    w_total = float(sum(loop_flows_kg_s))
    wc = (1.0 - p.bypass_fraction) * w_total * cp
    wb = p.bypass_fraction * w_total * cp
    g = p.fuel_conductance_W_K
    ua = p.sg_node_ua_W_K
    cap = p.capacities_J_K / dt_s
    t0 = temps.vector()
    a = np.diag(cap)
    b = cap * t0
    # fuel: C_f dT_f/dt = P − g (T_f − T_m)
    a[0, 0] += g
    a[0, 1] -= g
    b[0] += power_W
    # moderator: C_m dT_m/dt = g (T_f − T_m) − 2 W_c c_p (T_m − T_dc)
    a[1, 1] += g + 2.0 * wc
    a[1, 0] -= g
    a[1, 3] -= 2.0 * wc
    # upper plenum: in W_c (2 T_m − T_dc) + W_b T_dc, out W T_up
    a[2, 2] += wc + wb
    a[2, 1] -= 2.0 * wc
    a[2, 3] += wc - wb
    # downcomer: in Σ W_k T_cl,k, out W T_dc
    a[3, 3] += wc + wb
    for k, w_k in enumerate(loop_flows_kg_s):
        wk = w_k * cp
        hl, s1, s2, cl = (N_SHARED + N_PER_LOOP * k + j for j in range(N_PER_LOOP))
        a[hl, hl] += wk
        a[hl, 2] -= wk
        a[s1, s1] += wk + ua
        a[s1, hl] -= wk
        b[s1] += ua * steam_K[k]
        a[s2, s2] += wk + ua
        a[s2, s1] -= wk
        b[s2] += ua * steam_K[k]
        a[cl, cl] += wk
        a[cl, s2] -= wk
        a[3, cl] -= wk
    t = np.asarray(np.linalg.solve(a, b), dtype=np.float64)
    new = PrimaryTemperatures.from_vector(t, p.loops)
    q_sg = tuple(
        ua * (new.sg_inlet_K[k] - steam_K[k]) + ua * (new.sg_outlet_K[k] - steam_K[k])
        for k in range(p.loops)
    )
    return new, q_sg


def pump_flow_step(
    flow_kg_s: float,
    speed: float,
    running: bool,
    p: PrimaryParameters,
    dt_s: float,
) -> float:
    """Backward Euler of τ dW/dt = W_n s² − W²/W_n (W ≥ 0), solved exactly (quadratic).

    A stopped pump has no head (s = 0 in the head term); the flow then coasts down and is held
    at the natural-circulation floor.
    """
    wn = p.nominal_loop_flow_kg_s
    tau = p.coastdown_time_constant_s
    head = wn * speed * speed if running else 0.0
    qa = dt_s / wn
    qc = tau * flow_kg_s + dt_s * head
    w = (-tau + math.sqrt(tau * tau + 4.0 * qa * qc)) / (2.0 * qa)
    return max(w, p.natural_circulation_kg_s)


def coastdown_flow(t_s: float | FloatArray, w0_kg_s: float, tau_s: float) -> float | FloatArray:
    """Analytic coastdown W(t) = W_0/(1 + t/τ) from nominal flow (eq. P8, PV6 reference)."""
    out = w0_kg_s / (1.0 + np.asarray(t_s, dtype=np.float64) / tau_s)
    return float(out) if np.ndim(out) == 0 else out
