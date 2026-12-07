"""Coupling between radial solid solves, channel hydraulics and the axial coolant march.

Owner: Mulisa T. Chali.

One coupled evaluation for given cell bulk temperatures T_b (one Picard step, before
relaxation):

    hydraulics(T_b) → h, c_p, ...  →  radial solves of all slices with (q''', h, T_b)
    →  wall heat Q_i = 2π r_co h_i (T_w,i − T_b,i) Δz_i  →  upwind coolant march → T_b*

Axial conduction in the solids is neglected (1.5D model): slices couple only through the coolant.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from radtherm.config.case import RadthermCase
from radtherm.domain._arrays import FloatArray
from radtherm.physics.coolant_energy import CoolantMarch, coolant_march
from radtherm.physics.heat_generation import (
    axial_shape_cell_average,
    power_factor,
    reference_volumetric_heat_rate_W_m3,
)
from radtherm.physics.hydraulics import HydraulicState, channel_hydraulics
from radtherm.physics.properties import PropertyProvider
from radtherm.solver.radial import RadialSolution, solve_radial_steady
from radtherm.solver.spatial_grid import RadialGrid

__all__ = [
    "CoupledContext",
    "CoupledState",
    "cell_heat_generation_W",
    "cell_volumetric_heat_W_m3",
    "coupled_evaluation",
]


def cell_volumetric_heat_W_m3(
    case: RadthermCase, z_faces_m: ArrayLike, t_s: float = 0.0
) -> FloatArray:
    """Exact cell-averaged q''' = q'''₀ F̄_i G(t) for each axial cell (W/m³), eqs. 1–2."""
    q3_ref = reference_volumetric_heat_rate_W_m3(
        case.operating.linear_heat_rate_avg_W_m, case.geometry.fuel_radius_m
    )
    shape = axial_shape_cell_average(
        z_faces_m, case.geometry.heated_length_m, case.operating.axial_profile
    )
    return np.asarray(q3_ref * power_factor(t_s, case.scenario) * shape, dtype=np.float64)


def cell_heat_generation_W(
    q3_cells_W_m3: ArrayLike, fuel_radius_m: float, z_faces_m: ArrayLike
) -> FloatArray:
    """Heat generated in each axial cell, π R_f² q'''_i Δz_i (W)."""
    dz = np.diff(np.asarray(z_faces_m, dtype=np.float64))
    return np.asarray(
        math.pi * fuel_radius_m**2 * np.asarray(q3_cells_W_m3, dtype=np.float64) * dz,
        dtype=np.float64,
    )


@dataclass(frozen=True, eq=False)
class CoupledContext:
    """Fixed inputs of the coupled steady problem.

    Attributes:
        case: The validated case.
        grid: Radial grid.
        z_faces_m: Axial faces (N_z + 1,).
        q3_cells_W_m3: Cell-averaged volumetric heat rate (N_z,).
        provider: Coolant property provider.
        saturation_temperature_K: T_sat at the system pressure.
        mass_flow_kg_s: Mass flow used.
    """

    case: RadthermCase
    grid: RadialGrid
    z_faces_m: FloatArray
    q3_cells_W_m3: FloatArray
    provider: PropertyProvider
    saturation_temperature_K: float
    mass_flow_kg_s: float

    @property
    def dz_m(self) -> FloatArray:
        """Axial cell lengths (N_z,)."""
        return np.diff(self.z_faces_m)


@dataclass(frozen=True, eq=False)
class CoupledState:
    """Everything computed in one coupled evaluation.

    Attributes:
        T_bulk_in_K: The bulk temperatures the evaluation was based on (N_z,).
        hydraulics: Per-cell hydraulic state at ``T_bulk_in_K``.
        radial: Radial solution of all slices.
        cell_heat_W: Wall-to-coolant heat per cell (N_z,), W.
        march: The coolant march driven by ``cell_heat_W``.
    """

    T_bulk_in_K: FloatArray
    hydraulics: HydraulicState
    radial: RadialSolution
    cell_heat_W: FloatArray
    march: CoolantMarch


def coupled_evaluation(ctx: CoupledContext, T_bulk_K: ArrayLike) -> CoupledState:
    """Evaluate hydraulics, radial solves and the coolant march for given T_b (one Picard step).

    Raises:
        PhysicsRangeError: For non-physical states (including coolant reaching saturation).
    """
    t_b = np.asarray(T_bulk_K, dtype=np.float64)
    hyd = channel_hydraulics(
        ctx.case, t_b, ctx.z_faces_m, ctx.provider, mass_flow_kg_s=ctx.mass_flow_kg_s
    )
    rad = solve_radial_steady(ctx.grid, ctx.case.materials, ctx.q3_cells_W_m3, hyd.htc_W_m2K, t_b)
    perimeter = 2.0 * math.pi * ctx.grid.clad_outer_radius_m
    heat = perimeter * rad.wall_heat_flux_W_m2 * ctx.dz_m
    march = coolant_march(
        ctx.case.operating.inlet_temperature_K,
        ctx.mass_flow_kg_s,
        hyd.specific_heat_J_kgK,
        heat,
        saturation_temperature_K=ctx.saturation_temperature_K,
    )
    return CoupledState(T_bulk_in_K=t_b, hydraulics=hyd, radial=rad, cell_heat_W=heat, march=march)
