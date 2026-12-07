"""Result containers returned by the steady and transient solvers.

Owner: Mulisa T. Chali. Filled by the solvers in Phases 05/06; those phases may add fields
(reported in their phase report).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from radtherm.config.case import RadthermCase
from radtherm.domain._arrays import FloatArray, freeze_array, set_frozen_attr
from radtherm.domain.fields import FieldState
from radtherm.domain.mesh import Mesh

__all__ = [
    "ConvergenceHistory",
    "PressureDrop",
    "ResultSummary",
    "SteadyResult",
    "TransientResult",
]

_SUM_REL_TOL = 1.0e-12
_SUM_ABS_TOL_PA = 1.0e-9


@dataclass(frozen=True, eq=False)
class ConvergenceHistory:
    """Residual history of an iterative solve.

    Attributes:
        residuals_K: max |ΔT| after each iteration (K), shape (n_iterations,).
        converged: Whether the tolerance was reached.
    """

    residuals_K: FloatArray
    converged: bool

    def __post_init__(self) -> None:
        size = int(np.size(self.residuals_K))
        set_frozen_attr(self, "residuals_K", freeze_array("residuals_K", self.residuals_K, (size,)))

    @property
    def iterations(self) -> int:
        """Number of iterations performed."""
        return int(self.residuals_K.size)


@dataclass(frozen=True)
class PressureDrop:
    """Channel pressure drop split into its terms (equation 11), all in Pa."""

    friction_Pa: float
    local_Pa: float
    elevation_Pa: float
    total_Pa: float

    def __post_init__(self) -> None:
        parts = self.friction_Pa + self.local_Pa + self.elevation_Pa
        if not math.isclose(self.total_Pa, parts, rel_tol=_SUM_REL_TOL, abs_tol=_SUM_ABS_TOL_PA):
            raise ValueError(
                f"total_Pa ({self.total_Pa}) must equal friction + local + elevation ({parts})"
            )


@dataclass(frozen=True)
class ResultSummary:
    """Headline metrics shown on the summary page and in exports (SI units)."""

    run_id: str
    max_fuel_temperature_K: float
    avg_fuel_temperature_K: float
    max_clad_temperature_K: float
    inlet_temperature_K: float
    outlet_temperature_K: float
    power_W: float
    mass_flow_kg_s: float
    reynolds_inlet: float
    reynolds_outlet: float
    reynolds_avg: float
    pressure_drop_total_Pa: float
    energy_balance_rel_error: float
    correlations: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, eq=False)
class SteadyResult:
    """Full steady-state solution.

    Arrays are per axial cell (N_z,) except ``pressure_Pa`` and ``T_bulk_faces_K``, which are on
    the faces (N_z + 1,). Phase 05 added the fields after ``summary``.

    Attributes:
        T_bulk_faces_K: Coolant bulk temperature at the axial faces (K).
        linear_heat_rate_W_m: Wall-to-coolant heat per unit length q' per cell (W/m).
        nusselt, prandtl, friction_factor: Per-cell Nu, Pr and Darcy f.
        regimes: Flow regime name per cell.
        saturation_temperature_K: T_sat at the system pressure (K).
        property_provider: Name of the coolant property provider used.
    """

    case: RadthermCase
    mesh: Mesh
    field: FieldState
    heat_transfer_coefficient_W_m2K: FloatArray
    heat_flux_W_m2: FloatArray
    velocity_m_s: FloatArray
    reynolds: FloatArray
    pressure_Pa: FloatArray
    pressure_drop: PressureDrop
    convergence: ConvergenceHistory
    summary: ResultSummary
    T_bulk_faces_K: FloatArray
    linear_heat_rate_W_m: FloatArray
    nusselt: FloatArray
    prandtl: FloatArray
    friction_factor: FloatArray
    regimes: tuple[str, ...]
    saturation_temperature_K: float
    property_provider: str

    def __post_init__(self) -> None:
        if self.field.mesh is not self.mesh:
            raise ValueError("field.mesh must be the result's mesh")
        nz = self.mesh.n_axial
        for name in (
            "heat_transfer_coefficient_W_m2K",
            "heat_flux_W_m2",
            "velocity_m_s",
            "reynolds",
            "linear_heat_rate_W_m",
            "nusselt",
            "prandtl",
            "friction_factor",
        ):
            set_frozen_attr(self, name, freeze_array(name, getattr(self, name), (nz,)))
        for name in ("pressure_Pa", "T_bulk_faces_K"):
            set_frozen_attr(self, name, freeze_array(name, getattr(self, name), (nz + 1,)))
        if len(self.regimes) != nz:
            raise ValueError(f"regimes has {len(self.regimes)} entries, expected {nz}")
        set_frozen_attr(self, "regimes", tuple(str(r) for r in self.regimes))


@dataclass(frozen=True, eq=False)
class TransientResult:
    """Stored snapshots of a transient run.

    Attributes:
        times_s: Snapshot times (s), strictly increasing, shape (N_t,).
        T_fuel_K: (N_t, N_z, N_f). T_clad_K: (N_t, N_z, N_c).
        T_bulk_K, T_wall_K: (N_t, N_z).
        mass_flow_kg_s, power_W, energy_balance_rel_error: (N_t,).
        inlet_temperature_K, convected_power_W, stored_power_W: (N_t,) (Phase 06).
        heat_transfer_coefficient_W_m2K: (N_t, N_z) (Phase 06).
        completed: False if the run was cancelled before its end time (Phase 06).
        n_steps: Time steps actually taken. n_factorizations: LU factorizations performed.

    Row 0 is the initial condition; its energy-balance error and stored power are 0 by
    convention (no step taken yet).
    """

    case: RadthermCase
    mesh: Mesh
    times_s: FloatArray
    T_fuel_K: FloatArray
    T_clad_K: FloatArray
    T_bulk_K: FloatArray
    T_wall_K: FloatArray
    mass_flow_kg_s: FloatArray
    power_W: FloatArray
    energy_balance_rel_error: FloatArray
    summary: ResultSummary
    inlet_temperature_K: FloatArray
    heat_transfer_coefficient_W_m2K: FloatArray
    convected_power_W: FloatArray
    stored_power_W: FloatArray
    completed: bool = True
    n_steps: int = 0
    n_factorizations: int = 0

    def __post_init__(self) -> None:
        m = self.mesh
        nt = int(np.size(self.times_s))
        times = freeze_array("times_s", self.times_s, (nt,))
        if nt > 1 and not np.all(np.diff(times) > 0.0):
            raise ValueError("times_s must be strictly increasing")
        set_frozen_attr(self, "times_s", times)
        shapes = {
            "T_fuel_K": (nt, m.n_axial, m.n_fuel),
            "T_clad_K": (nt, m.n_axial, m.n_clad),
            "T_bulk_K": (nt, m.n_axial),
            "T_wall_K": (nt, m.n_axial),
            "mass_flow_kg_s": (nt,),
            "power_W": (nt,),
            "energy_balance_rel_error": (nt,),
            "inlet_temperature_K": (nt,),
            "heat_transfer_coefficient_W_m2K": (nt, m.n_axial),
            "convected_power_W": (nt,),
            "stored_power_W": (nt,),
        }
        for name, shape in shapes.items():
            set_frozen_attr(self, name, freeze_array(name, getattr(self, name), shape))

    @property
    def max_energy_balance_rel_error(self) -> float:
        """Largest per-step energy-balance error over the run (as in the summary)."""
        return self.summary.energy_balance_rel_error

    @property
    def n_times(self) -> int:
        """Number of stored snapshots N_t."""
        return int(self.times_s.size)

    def state_at(self, index: int) -> FieldState:
        """Temperature snapshot number ``index`` as a :class:`FieldState`."""
        return FieldState(
            mesh=self.mesh,
            time_s=float(self.times_s[index]),
            T_fuel_K=self.T_fuel_K[index],
            T_clad_K=self.T_clad_K[index],
            T_bulk_K=self.T_bulk_K[index],
            T_wall_K=self.T_wall_K[index],
        )
