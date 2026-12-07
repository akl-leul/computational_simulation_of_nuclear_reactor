"""Shared helpers for radial-conduction tests (reference geometry and illustrative h)."""

import math

from radtherm.config import Materials, RadthermCase, load_preset
from radtherm.solver.radial import RadialSolution, solve_radial_steady
from radtherm.solver.spatial_grid import RadialGrid, build_radial_grid, make_radial_grid
from radtherm.validation.analytical import AnalyticalSlice, analytical_slice

H_ILLUSTRATIVE = 34472.2  # Dittus-Boelter estimate at reference conditions (Phase 03 plan §4)
T_BULK = 565.15
Q_LIN = 17.8e3


def reference_case() -> RadthermCase:
    return load_preset("pwr_reference")


def q3_reference(case: RadthermCase) -> float:
    return Q_LIN / (math.pi * case.geometry.fuel_radius_m**2)


def grid_for(
    case: RadthermCase, n_fuel: int | None = None, n_clad: int | None = None
) -> RadialGrid:
    if n_fuel is None and n_clad is None:
        return build_radial_grid(case.geometry, case.numerics)
    g = case.geometry
    return make_radial_grid(
        g.fuel_radius_m,
        g.clad_inner_radius_m,
        g.clad_outer_radius_m,
        n_fuel or case.numerics.n_radial_fuel,
        n_clad or case.numerics.n_radial_clad,
    )


def analytic(
    case: RadthermCase,
    q3: float,
    h: float = H_ILLUSTRATIVE,
    t_b: float = T_BULK,
    materials: Materials | None = None,
) -> AnalyticalSlice:
    m = materials or case.materials
    g = case.geometry
    return analytical_slice(
        q3_W_m3=q3,
        h_W_m2K=h,
        T_bulk_K=t_b,
        fuel_radius_m=g.fuel_radius_m,
        clad_inner_radius_m=g.clad_inner_radius_m,
        clad_outer_radius_m=g.clad_outer_radius_m,
        k_fuel_W_mK=m.fuel.conductivity_W_mK,
        k_clad_W_mK=m.cladding.conductivity_W_mK,
        h_gap_W_m2K=m.gap.conductance_W_m2K,
    )


def solve(
    case: RadthermCase,
    grid: RadialGrid,
    q3: float,
    h: float = H_ILLUSTRATIVE,
    t_b: float = T_BULK,
    materials: Materials | None = None,
) -> RadialSolution:
    return solve_radial_steady(grid, materials or case.materials, q3, h, t_b)


def with_gap(case: RadthermCase, h_gap: float) -> Materials:
    data = case.materials.model_dump(round_trip=True)
    data["gap"]["conductance_W_m2K"] = h_gap
    return Materials.from_mapping(data)
