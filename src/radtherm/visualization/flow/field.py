"""Per-snapshot 1D flow data for the animation and the HUD (computed values only).

A :class:`FlowField` holds one :class:`FlowSnapshot` per stored time: one for a steady result,
one per snapshot for a transient result. Every array comes from the solver:

- steady: the stored per-cell arrays (u, Re, h, q″, regimes) and face pressures;
- transient: the snapshot temperatures, plus u, Re, h, regimes and face pressures from
  :func:`radtherm.physics.hydraulics.channel_hydraulics` on the snapshot's T_b and ṁ. This is the
  call the transient solver makes, with the same property provider. q″ = h (T_w − T_b).

The travel time τ(z) = ∫₀ᶻ dζ/u(ζ) is exact for the cell-wise constant u, so particles marched
in τ reproduce the computed transit time at any frame rate.

Owner: Siyam S. Buzuneh · Imran N. Abajebal (u, Re, p).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np
from numpy.typing import NDArray

from radtherm.config import RadthermCase
from radtherm.domain.results import SteadyResult
from radtherm.physics.hydraulics import channel_hydraulics
from radtherm.physics.properties import PropertyProvider, make_property_provider
from radtherm.visualization.snapshots import Result

__all__ = ["FlowField", "FlowSnapshot"]

FloatArray = NDArray[np.float64]


@dataclass(frozen=True, eq=False)
class FlowSnapshot:
    """Coolant and wall data at one time (SI units; per cell unless noted).

    Attributes:
        time_s: Snapshot time (0 for steady).
        mass_flow_kg_s: ṁ.
        velocity_m_s: u per cell.
        reynolds: Re per cell.
        regimes: Regime name per cell.
        htc_W_m2K: h per cell.
        heat_flux_W_m2: q″ per cell.
        T_wall_K: Wall temperature per cell.
        T_clad_max_K: Largest clad radial-node temperature per cell.
        T_fuel_centre_K: Fuel centreline temperature per cell.
        bulk_z_m, T_bulk_nodes_K: T_b nodes (faces for steady; [z₀, centres, L] for transient).
        pressure_faces_Pa: Pressure at each face (N_z + 1).
        travel_time_faces_s: τ at each face for the mean particle (N_z + 1), τ(0) = 0.
    """

    time_s: float
    mass_flow_kg_s: float
    velocity_m_s: FloatArray
    reynolds: FloatArray
    regimes: tuple[str, ...]
    htc_W_m2K: FloatArray
    heat_flux_W_m2: FloatArray
    T_wall_K: FloatArray
    T_clad_max_K: FloatArray
    T_fuel_centre_K: FloatArray
    bulk_z_m: FloatArray
    T_bulk_nodes_K: FloatArray
    pressure_faces_Pa: FloatArray
    travel_time_faces_s: FloatArray

    @property
    def transit_time_s(self) -> float:
        """τ(L): inlet-to-outlet time of the mean particle (s)."""
        return float(self.travel_time_faces_s[-1])

    @cached_property
    def power_law(self) -> NDArray[np.bool_]:
        """Per cell: True where the 1/7 power-law profile applies (not laminar)."""
        return np.array([regime != "laminar" for regime in self.regimes], dtype=bool)

    @cached_property
    def turbulent(self) -> NDArray[np.bool_]:
        """Per cell: True where the regime is turbulent (cosmetic jitter allowed)."""
        return np.array([regime == "turbulent" for regime in self.regimes], dtype=bool)


def _travel_time(z_faces: FloatArray, velocity: FloatArray) -> FloatArray:
    return np.concatenate(([0.0], np.cumsum(np.diff(z_faces) / velocity)))


class FlowField:
    """Flow snapshots of a steady or transient result.

    Args:
        result: Solver result.
    """

    def __init__(self, result: Result) -> None:
        self.result = result
        self.case: RadthermCase = result.case
        self.z_faces_m: FloatArray = np.asarray(result.mesh.z_faces_m, dtype=np.float64)
        self.z_cells_m: FloatArray = np.asarray(result.mesh.z_m, dtype=np.float64)
        self.length_m = float(self.z_faces_m[-1] - self.z_faces_m[0])
        if isinstance(result, SteadyResult):
            self.snapshots: tuple[FlowSnapshot, ...] = (self._steady(result),)
        else:
            self.snapshots = tuple(self._transient(i) for i in range(result.times_s.size))
        self.times_s: FloatArray = np.array([s.time_s for s in self.snapshots])
        self.nominal_mass_flow_kg_s = float(self.case.operating.mass_flow_kg_s)

    @property
    def is_transient(self) -> bool:
        """True for a transient result."""
        return len(self.snapshots) > 1 or not isinstance(self.result, SteadyResult)

    @property
    def end_time_s(self) -> float:
        """Last snapshot time (0 for steady)."""
        return float(self.times_s[-1])

    def index_at(self, time_s: float) -> int:
        """Index of the snapshot nearest ``time_s`` (times outside the run are clamped)."""
        return int(np.argmin(np.abs(self.times_s - time_s)))

    def at(self, time_s: float) -> FlowSnapshot:
        """Snapshot nearest ``time_s``."""
        return self.snapshots[self.index_at(time_s)]

    def cell_index(self, z_m: NDArray[np.float64]) -> NDArray[np.intp]:
        """Axial cell of each z (faces belong to the cell above; z = L to the last cell)."""
        idx = np.searchsorted(self.z_faces_m, z_m, side="right") - 1
        return np.clip(idx, 0, self.z_cells_m.size - 1)

    # -- builders ------------------------------------------------------------------------------
    def _steady(self, res: SteadyResult) -> FlowSnapshot:
        u = np.asarray(res.velocity_m_s, dtype=np.float64)
        return FlowSnapshot(
            time_s=0.0,
            mass_flow_kg_s=float(res.case.operating.mass_flow_kg_s),
            velocity_m_s=u,
            reynolds=np.asarray(res.reynolds, dtype=np.float64),
            regimes=tuple(str(r) for r in res.regimes),
            htc_W_m2K=np.asarray(res.heat_transfer_coefficient_W_m2K, dtype=np.float64),
            heat_flux_W_m2=np.asarray(res.heat_flux_W_m2, dtype=np.float64),
            T_wall_K=np.asarray(res.field.T_wall_K, dtype=np.float64),
            T_clad_max_K=np.max(res.field.T_clad_K, axis=1),
            T_fuel_centre_K=np.asarray(res.field.T_fuel_K[:, 0], dtype=np.float64),
            bulk_z_m=self.z_faces_m,
            T_bulk_nodes_K=np.asarray(res.T_bulk_faces_K, dtype=np.float64),
            pressure_faces_Pa=np.asarray(res.pressure_Pa, dtype=np.float64),
            travel_time_faces_s=_travel_time(self.z_faces_m, u),
        )

    def _transient(self, i: int) -> FlowSnapshot:
        res = self.result
        assert not isinstance(res, SteadyResult)
        provider = self._provider
        t_bulk = np.asarray(res.T_bulk_K[i], dtype=np.float64)
        m_dot = float(res.mass_flow_kg_s[i])
        hyd = channel_hydraulics(res.case, t_bulk, self.z_faces_m, provider, mass_flow_kg_s=m_dot)
        htc = np.asarray(res.heat_transfer_coefficient_W_m2K[i], dtype=np.float64)
        t_wall = np.asarray(res.T_wall_K[i], dtype=np.float64)
        u = np.asarray(hyd.velocity_m_s, dtype=np.float64)
        bulk_z = np.concatenate(([self.z_faces_m[0]], self.z_cells_m, [self.z_faces_m[-1]]))
        bulk = np.concatenate(([res.inlet_temperature_K[i]], t_bulk, [t_bulk[-1]]))
        return FlowSnapshot(
            time_s=float(res.times_s[i]),
            mass_flow_kg_s=m_dot,
            velocity_m_s=u,
            reynolds=np.asarray(hyd.reynolds, dtype=np.float64),
            regimes=tuple(str(r) for r in hyd.regimes),
            htc_W_m2K=htc,
            heat_flux_W_m2=htc * (t_wall - t_bulk),
            T_wall_K=t_wall,
            T_clad_max_K=np.max(res.T_clad_K[i], axis=1),
            T_fuel_centre_K=np.asarray(res.T_fuel_K[i][:, 0], dtype=np.float64),
            bulk_z_m=bulk_z,
            T_bulk_nodes_K=bulk,
            pressure_faces_Pa=np.asarray(hyd.pressure_faces_Pa, dtype=np.float64),
            travel_time_faces_s=_travel_time(self.z_faces_m, u),
        )

    @cached_property
    def _provider(self) -> PropertyProvider:
        return make_property_provider(self.case.materials.coolant).provider
