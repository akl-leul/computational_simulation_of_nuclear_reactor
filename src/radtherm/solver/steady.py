"""Coupled steady-state Picard solver (eq. 7 steady + eqs. 3–6, 8–11).

Owner: Mulisa T. Chali.

Picard (fixed-point) iteration over all axial slices:

    T_b⁰ = coolant march of the generated heat (inlet properties)
    repeat: state = coupled_evaluation(T_b^{k−1});  T_b^k = relax(T_b^{k−1}, state.T_b*, ω)
            residual = max |ΔT| over fuel, cladding (incl. wall) and bulk temperatures
    until residual < tol (``ConvergenceError`` after max_iter).

The solids are solved directly each step; only T_b is iterated and relaxed. The initial solid
guess is the slice bulk temperature. The reported field is that of the last evaluation; its bulk
temperatures are the march output, within the tolerance of the T_b the solids were solved with.
"""

from __future__ import annotations

import logging
import time

import numpy as np

from radtherm.config.case import RadthermCase
from radtherm.domain._arrays import FloatArray
from radtherm.domain.fields import FieldState
from radtherm.domain.mesh import Mesh
from radtherm.domain.results import ResultSummary, SteadyResult
from radtherm.physics.coolant_energy import coolant_march, enthalpy_rise_W
from radtherm.physics.heat_transfer import log_correlation_report
from radtherm.physics.properties import PropertyProvider, make_property_provider
from radtherm.solver.convergence import ConvergenceMonitor, max_abs_change, relax
from radtherm.solver.coupling import (
    CoupledContext,
    CoupledState,
    cell_heat_generation_W,
    cell_volumetric_heat_W_m3,
    coupled_evaluation,
)
from radtherm.solver.spatial_grid import build_mesh
from radtherm.utils.logging_setup import current_run_id

__all__ = ["SteadySolver", "solve_steady"]

_LOG = logging.getLogger(__name__)
#: With zero generated power the relative balance is undefined; a convected power below this
#: absolute value (round-off of the radial solves) counts as a perfect balance.
ZERO_POWER_ABS_TOL_W = 1.0e-6


class SteadySolver:
    """Stateless coupled steady-state solver.

    Args:
        provider: Coolant property provider. ``None`` builds the one the case requests (with the
            CoolProp → constant fallback and its warning).
    """

    def __init__(self, provider: PropertyProvider | None = None) -> None:
        """Store the (optional) property provider."""
        self._provider = provider

    def solve(self, case: RadthermCase, *, run_id: str | None = None) -> SteadyResult:
        """Solve the coupled steady state of ``case``.

        Raises:
            ConvergenceError: If the Picard iteration does not converge.
            PhysicsRangeError: For non-physical states (e.g. the coolant reaching saturation).
        """
        started = time.perf_counter()
        rid = run_id if run_id is not None else current_run_id()
        warnings: list[str] = []
        if self._provider is None:
            info = make_property_provider(case.materials.coolant)
            provider = info.provider
            if info.fell_back:
                warnings.append(
                    "CoolProp requested but not installed: constant coolant properties used"
                )
        else:
            provider = self._provider

        num = case.numerics
        op = case.operating
        mesh, grid = build_mesh(case)
        z_faces = mesh.z_faces_m
        q3 = cell_volumetric_heat_W_m3(case, z_faces)
        gen = cell_heat_generation_W(q3, grid.fuel_radius_m, z_faces)
        t_sat = case.saturation_temperature_K()
        ctx = CoupledContext(
            case=case,
            grid=grid,
            z_faces_m=z_faces,
            q3_cells_W_m3=q3,
            provider=provider,
            saturation_temperature_K=t_sat,
            mass_flow_kg_s=op.mass_flow_kg_s,
        )
        _LOG.info(
            "steady solve start: %d axial cells, %d+%d radial nodes, provider %s",
            mesh.n_axial,
            grid.n_fuel,
            grid.n_clad,
            provider.name,
        )

        cp_in = provider.coolant(np.full(mesh.n_axial, op.inlet_temperature_K), op.pressure_Pa)
        t_b = np.array(
            coolant_march(
                op.inlet_temperature_K,
                op.mass_flow_kg_s,
                cp_in.specific_heat_J_kgK,
                gen,
                saturation_temperature_K=t_sat,
            ).T_cells_K
        )
        t_fuel_prev = np.repeat(t_b[:, None], grid.n_fuel, axis=1)
        t_clad_prev = np.repeat(t_b[:, None], grid.n_clad, axis=1)

        monitor = ConvergenceMonitor(num.picard_tolerance_K, num.picard_max_iterations)
        while True:
            state = coupled_evaluation(ctx, t_b)
            t_b_new = relax(t_b, state.march.T_cells_K, num.under_relaxation)
            residual = max_abs_change(
                [
                    (t_fuel_prev, state.radial.T_fuel_K),
                    (t_clad_prev, state.radial.T_clad_K),
                    (t_b, t_b_new),
                ]
            )
            t_b, t_fuel_prev, t_clad_prev = t_b_new, state.radial.T_fuel_K, state.radial.T_clad_K
            if monitor.update(residual):
                break

        result = _build_result(case, mesh, ctx, state, gen, monitor, rid, warnings)
        log_correlation_report(state.hydraulics.report, _LOG)
        for line in result.summary.warnings:
            if line not in state.hydraulics.report.warnings:
                _LOG.warning("result warning: %s", line)
        _LOG.info(
            "steady solve converged in %d iterations (residual %.2e K) in %.3f s; "
            "T_out = %.3f K, energy-balance error %.2e",
            monitor.iterations,
            monitor.residuals[-1],
            time.perf_counter() - started,
            result.summary.outlet_temperature_K,
            result.summary.energy_balance_rel_error,
        )
        return result


def _build_result(
    case: RadthermCase,
    mesh: Mesh,
    ctx: CoupledContext,
    state: CoupledState,
    gen_W: FloatArray,
    monitor: ConvergenceMonitor,
    run_id: str,
    warnings: list[str],
) -> SteadyResult:
    hyd, rad, march = state.hydraulics, state.radial, state.march
    dz = ctx.dz_m
    t_sat = ctx.saturation_temperature_K

    warnings = [*warnings, *hyd.report.warnings]
    wall_max = float(np.max(rad.T_wall_K))
    if wall_max >= t_sat:
        warnings.append(
            f"cladding wall temperature reaches {wall_max:.2f} K ≥ T_sat = {t_sat:.2f} K: "
            "subcooled boiling possible, which the single-phase model does not represent"
        )

    q_gen = float(np.sum(gen_W))
    rise = enthalpy_rise_W(ctx.mass_flow_kg_s, hyd.specific_heat_J_kgK, march.T_faces_K)
    if q_gen > 0.0:
        energy_error = abs(q_gen - rise) / q_gen
    else:
        energy_error = 0.0 if abs(rise) <= ZERO_POWER_ABS_TOL_W else float("inf")

    vol = ctx.grid.fuel_volumes_m2[None, :] * dz[:, None]
    avg_fuel = float(np.sum(rad.T_fuel_K * vol) / np.sum(vol))
    re = hyd.reynolds
    summary = ResultSummary(
        run_id=run_id,
        max_fuel_temperature_K=float(np.max(rad.T_fuel_K)),
        avg_fuel_temperature_K=avg_fuel,
        max_clad_temperature_K=float(np.max(rad.T_clad_K)),
        inlet_temperature_K=float(march.T_faces_K[0]),
        outlet_temperature_K=march.T_outlet_K,
        power_W=q_gen,
        mass_flow_kg_s=ctx.mass_flow_kg_s,
        reynolds_inlet=float(re[0]),
        reynolds_outlet=float(re[-1]),
        reynolds_avg=float(np.sum(re * dz) / np.sum(dz)),
        pressure_drop_total_Pa=hyd.pressure_drop.total_Pa,
        energy_balance_rel_error=energy_error,
        correlations=(*hyd.report.correlations, f"coolant properties: {hyd.provider_name}"),
        warnings=tuple(dict.fromkeys(warnings)),
    )
    field = FieldState(
        mesh=mesh,
        time_s=0.0,
        T_fuel_K=rad.T_fuel_K,
        T_clad_K=rad.T_clad_K,
        T_bulk_K=march.T_cells_K,
        T_wall_K=rad.T_wall_K,
    )
    return SteadyResult(
        case=case,
        mesh=mesh,
        field=field,
        heat_transfer_coefficient_W_m2K=hyd.htc_W_m2K,
        heat_flux_W_m2=rad.wall_heat_flux_W_m2,
        velocity_m_s=hyd.velocity_m_s,
        reynolds=re,
        pressure_Pa=hyd.pressure_faces_Pa,
        pressure_drop=hyd.pressure_drop,
        convergence=monitor.history(converged=True),
        summary=summary,
        T_bulk_faces_K=march.T_faces_K,
        linear_heat_rate_W_m=state.cell_heat_W / dz,
        nusselt=hyd.nusselt,
        prandtl=hyd.prandtl,
        friction_factor=hyd.friction_factor,
        regimes=tuple(str(r) for r in hyd.regimes),
        saturation_temperature_K=t_sat,
        property_provider=hyd.provider_name,
    )


def solve_steady(
    case: RadthermCase,
    provider: PropertyProvider | None = None,
    *,
    run_id: str | None = None,
) -> SteadyResult:
    """Functional form of :meth:`SteadySolver.solve`."""
    return SteadySolver(provider).solve(case, run_id=run_id)
