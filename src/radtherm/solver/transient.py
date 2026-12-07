"""Fully implicit (backward Euler) transient solver of the coupled fuel channel.

Owner: Mulisa T. Chali.

Each step solves one sparse system for all solid nodes of every axial slice and all coolant
cells (``assembly.transient_matrix``). Coolant properties, and therefore h, are evaluated at the
previous step's bulk temperatures (lagged by one step); the power factor G, the mass flow and the
inlet temperature are evaluated at t^{n+1}. The initial condition is the converged steady state at
nominal conditions (the scenario's events act from the first step), unless an explicit initial
state is given.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

import numpy as np

from radtherm.config.case import RadthermCase
from radtherm.domain._arrays import FloatArray
from radtherm.domain.fields import FieldState
from radtherm.domain.results import ResultSummary, TransientResult
from radtherm.physics.boundary_conditions import inlet_temperature_K, mass_flow_kg_s
from radtherm.physics.heat_generation import power_factor
from radtherm.physics.heat_transfer import CorrelationReport, log_correlation_report
from radtherm.physics.hydraulics import HydraulicState, channel_hydraulics
from radtherm.physics.properties import PropertyProvider, make_property_provider
from radtherm.solver.assembly import (
    TransientCoefficients,
    solid_capacities,
    transient_matrix,
    transient_rhs,
)
from radtherm.solver.coupling import cell_heat_generation_W, cell_volumetric_heat_W_m3
from radtherm.solver.spatial_grid import build_mesh
from radtherm.solver.steady import ZERO_POWER_ABS_TOL_W, SteadySolver
from radtherm.solver.time_integrator import BackwardEulerStepper, build_time_grid
from radtherm.utils.exceptions import PhysicsRangeError
from radtherm.utils.logging_setup import current_run_id

__all__ = [
    "CancelCallback",
    "ProgressCallback",
    "TransientProgress",
    "TransientSolver",
    "solve_transient",
]

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class TransientProgress:
    """Progress information passed to the callback after every step."""

    step: int
    n_steps: int
    time_s: float
    end_time_s: float

    @property
    def fraction(self) -> float:
        """Completed fraction of the steps, in [0, 1]."""
        return self.step / self.n_steps


ProgressCallback = Callable[[TransientProgress], None]
CancelCallback = Callable[[], bool]


def _relative_error(generated: float, convected: float, stored: float) -> float:
    diff = abs(generated - convected - stored)
    if generated > 0.0:
        return diff / generated
    return 0.0 if diff <= ZERO_POWER_ABS_TOL_W else math.inf


def _convected_W(hyd_cp: FloatArray, m_dot: float, t_in: float, t_b: FloatArray) -> float:
    upstream = np.concatenate(([t_in], t_b[:-1]))
    return float(np.sum(m_dot * hyd_cp * (t_b - upstream)))


class TransientSolver:
    """Stateless backward-Euler transient solver.

    Args:
        provider: Coolant property provider; ``None`` builds the one the case requests.
    """

    def __init__(self, provider: PropertyProvider | None = None) -> None:
        """Store the (optional) property provider."""
        self._provider = provider

    def solve(
        self,
        case: RadthermCase,
        *,
        initial_state: FieldState | None = None,
        run_id: str | None = None,
        progress: ProgressCallback | None = None,
        cancel: CancelCallback | None = None,
    ) -> TransientResult:
        """Integrate ``case.scenario`` from t = 0 to ``case.numerics.end_time_s``.

        Args:
            case: The validated case (scenario, Δt, end time, output interval).
            initial_state: Optional initial temperatures (mesh of the case); default: the
                steady state at nominal conditions.
            run_id: Run ID for the summary (default: the current logging run ID).
            progress: Called after every step.
            cancel: Polled after every step; returning True stops the run and returns a
                partial result (``completed=False``).

        Raises:
            PhysicsRangeError: If the coolant reaches saturation or a state is non-physical.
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

        num, op, geo = case.numerics, case.operating, case.geometry
        mesh, grid = build_mesh(case)
        faces = mesh.z_faces_m
        dz = np.diff(faces)
        nz, nf, n = mesh.n_axial, grid.n_fuel, grid.n_nodes
        nominal = case.replace(scenario={"kind": "none"})
        q3_shape = cell_volumetric_heat_W_m3(nominal, faces)
        t_sat = case.saturation_temperature_K()
        caps = solid_capacities(grid, case.materials)
        tgrid = build_time_grid(
            num.end_time_s,
            num.time_step_s,
            event_times_s=case.scenario.event_times_s(),
            output_interval_s=num.output_interval_s,
        )
        snap_set = set(tgrid.snapshot_indices)
        steps = tgrid.steps_s

        state = np.empty((nz, n + 1))
        if initial_state is None:
            steady = SteadySolver(provider).solve(nominal, run_id=rid)
            state[:, :nf] = steady.field.T_fuel_K
            state[:, nf:n] = steady.field.T_clad_K
            state[:, n] = steady.field.T_bulk_K
        else:
            if initial_state.mesh.n_axial != nz or initial_state.mesh.n_fuel != nf:
                raise PhysicsRangeError("initial_state does not match the case mesh")
            state[:, :nf] = initial_state.T_fuel_K
            state[:, nf:n] = initial_state.T_clad_K
            state[:, n] = initial_state.T_bulk_K
        _LOG.info(
            "transient start: scenario %s, %d steps to %.3g s, %d unknowns, provider %s",
            case.scenario.kind,
            tgrid.n_steps,
            num.end_time_s,
            state.size,
            provider.name,
        )

        area = geo.flow_area_m2
        m0, tin0 = op.mass_flow_kg_s, op.inlet_temperature_K
        hyd = channel_hydraulics(case, state[:, n], faces, provider, mass_flow_kg_s=m0)
        report = hyd.report
        gen0 = float(np.sum(cell_heat_generation_W(q3_shape, grid.fuel_radius_m, faces)))
        rows = _History()
        rows.add(
            0.0,
            state,
            nf,
            n,
            m0,
            gen0,
            tin0,
            hyd.htc_W_m2K,
            _convected_W(hyd.specific_heat_J_kgK, m0, tin0, state[:, n]),
            0.0,
            0.0,
        )
        max_fuel = float(np.max(state[:, :nf]))
        max_clad = float(np.max(state[:, nf:n]))
        max_err = 0.0
        wall_hot: tuple[float, float] | None = None
        stepper = BackwardEulerStepper()
        completed = True
        step = 0

        for step in range(1, tgrid.n_steps + 1):
            t1 = float(tgrid.times_s[step])
            dt = float(steps[step - 1])
            m_dot = mass_flow_kg_s(t1, case)
            t_in = inlet_temperature_K(t1, case)
            hyd = channel_hydraulics(case, state[:, n], faces, provider, mass_flow_kg_s=m_dot)
            report = report.merge(hyd.report)
            cp = hyd.specific_heat_J_kgK
            coef = TransientCoefficients(
                h_W_m2K=hyd.htc_W_m2K,
                coolant_capacity_J_mK=hyd.density_kg_m3 * area * cp,
                flow_capacity_W_K=m_dot * cp,
                dz_m=dz,
                dt_s=dt,
            )
            q3 = q3_shape * power_factor(t1, case.scenario)
            rhs = transient_rhs(grid, case.materials, coef, q3, t_in, state)
            new = stepper.solve(
                coef.key(), partial(transient_matrix, grid, case.materials, coef), rhs
            ).reshape(nz, n + 1)

            t_b = new[:, n]
            if np.any(t_b >= t_sat):
                raise PhysicsRangeError(
                    f"coolant bulk temperature reaches saturation ({t_sat:.2f} K) at "
                    f"t = {t1:.4g} s: boiling is outside the single-phase model"
                )
            gen = float(np.sum(cell_heat_generation_W(q3, grid.fuel_radius_m, faces)))
            conv = _convected_W(cp, m_dot, t_in, t_b)
            stored = (
                float(
                    np.sum(dz * (((new[:, :n] - state[:, :n]) * caps).sum(axis=1)))
                    + np.sum(dz * coef.coolant_capacity_J_mK * (t_b - state[:, n]))
                )
                / dt
            )
            err = _relative_error(gen, conv, stored)
            max_err = max(max_err, err)
            max_fuel = max(max_fuel, float(np.max(new[:, :nf])))
            max_clad = max(max_clad, float(np.max(new[:, nf:n])))
            wall = float(np.max(new[:, n - 1]))
            if wall >= t_sat:
                wall_hot = (t1, wall) if wall_hot is None else (wall_hot[0], max(wall_hot[1], wall))
            state = new

            stop = cancel is not None and cancel()
            if step in snap_set or stop:
                rows.add(t1, state, nf, n, m_dot, gen, t_in, hyd.htc_W_m2K, conv, stored, err)
            if progress is not None:
                progress(TransientProgress(step, tgrid.n_steps, t1, num.end_time_s))
            if stop:
                completed = step == tgrid.n_steps
                _LOG.warning("transient cancelled at t = %.4g s (step %d)", t1, step)
                break

        if wall_hot is not None:
            warnings.append(
                f"cladding wall temperature ≥ T_sat = {t_sat:.2f} K from t = {wall_hot[0]:.4g} s "
                f"(max {wall_hot[1]:.2f} K): subcooled boiling possible, which the single-phase "
                "model does not represent"
            )
        final_hyd = channel_hydraulics(
            case,
            state[:, n],
            faces,
            provider,
            mass_flow_kg_s=rows.mass_flow[-1],
        )
        report = report.merge(final_hyd.report)
        warnings = [*warnings, *report.warnings]
        summary = _summary(
            rid,
            state,
            nf,
            n,
            grid.fuel_volumes_m2,
            dz,
            rows,
            final_hyd,
            report,
            max_fuel,
            max_clad,
            max_err,
            warnings,
        )
        result = TransientResult(
            case=case,
            mesh=mesh,
            times_s=np.array(rows.time, dtype=np.float64),
            T_fuel_K=np.array(rows.fuel),
            T_clad_K=np.array(rows.clad),
            T_bulk_K=np.array(rows.bulk),
            T_wall_K=np.array(rows.wall),
            mass_flow_kg_s=np.array(rows.mass_flow, dtype=np.float64),
            power_W=np.array(rows.power, dtype=np.float64),
            energy_balance_rel_error=np.array(rows.error, dtype=np.float64),
            summary=summary,
            inlet_temperature_K=np.array(rows.inlet, dtype=np.float64),
            heat_transfer_coefficient_W_m2K=np.array(rows.htc),
            convected_power_W=np.array(rows.convected, dtype=np.float64),
            stored_power_W=np.array(rows.stored, dtype=np.float64),
            completed=completed,
            n_steps=step,
            n_factorizations=stepper.factorizations,
        )
        log_correlation_report(report, _LOG)
        for line in summary.warnings:
            if line not in report.warnings:
                _LOG.warning("result warning: %s", line)
        _LOG.info(
            "transient finished: %d steps, %d factorizations, %.2f s; max energy-balance "
            "error %.2e%s",
            step,
            stepper.factorizations,
            time.perf_counter() - started,
            max_err,
            "" if completed else " (cancelled)",
        )
        return result


@dataclass
class _History:
    """Snapshot rows collected during a run."""

    time: list[float] = field(default_factory=list)
    fuel: list[FloatArray] = field(default_factory=list)
    clad: list[FloatArray] = field(default_factory=list)
    bulk: list[FloatArray] = field(default_factory=list)
    wall: list[FloatArray] = field(default_factory=list)
    mass_flow: list[float] = field(default_factory=list)
    power: list[float] = field(default_factory=list)
    inlet: list[float] = field(default_factory=list)
    htc: list[FloatArray] = field(default_factory=list)
    convected: list[float] = field(default_factory=list)
    stored: list[float] = field(default_factory=list)
    error: list[float] = field(default_factory=list)

    def add(
        self,
        t: float,
        state: FloatArray,
        nf: int,
        n: int,
        m_dot: float,
        gen: float,
        t_in: float,
        htc: FloatArray,
        conv: float,
        stored: float,
        err: float,
    ) -> None:
        """Append one snapshot (copies the arrays)."""
        self.time.append(t)
        self.fuel.append(state[:, :nf].copy())
        self.clad.append(state[:, nf:n].copy())
        self.bulk.append(state[:, n].copy())
        self.wall.append(state[:, n - 1].copy())
        self.mass_flow.append(m_dot)
        self.power.append(gen)
        self.inlet.append(t_in)
        self.htc.append(np.array(htc, dtype=np.float64))
        self.convected.append(conv)
        self.stored.append(stored)
        self.error.append(err)


def _summary(
    run_id: str,
    state: FloatArray,
    nf: int,
    n: int,
    fuel_volumes: FloatArray,
    dz: FloatArray,
    rows: _History,
    hyd: HydraulicState,
    report: CorrelationReport,
    max_fuel: float,
    max_clad: float,
    max_err: float,
    warnings: list[str],
) -> ResultSummary:
    vol = fuel_volumes[None, :] * dz[:, None]
    re = hyd.reynolds
    return ResultSummary(
        run_id=run_id,
        max_fuel_temperature_K=max_fuel,
        avg_fuel_temperature_K=float(np.sum(state[:, :nf] * vol) / np.sum(vol)),
        max_clad_temperature_K=max_clad,
        inlet_temperature_K=rows.inlet[-1],
        outlet_temperature_K=float(state[-1, n]),
        power_W=rows.power[-1],
        mass_flow_kg_s=hyd.mass_flow_kg_s,
        reynolds_inlet=float(re[0]),
        reynolds_outlet=float(re[-1]),
        reynolds_avg=float(np.sum(re * dz) / np.sum(dz)),
        pressure_drop_total_Pa=hyd.pressure_drop.total_Pa,
        energy_balance_rel_error=max_err,
        correlations=(*report.correlations, f"coolant properties: {hyd.provider_name}"),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def solve_transient(
    case: RadthermCase,
    provider: PropertyProvider | None = None,
    **kwargs: object,
) -> TransientResult:
    """Functional form of :meth:`TransientSolver.solve` (keyword options passed through)."""
    return TransientSolver(provider).solve(case, **kwargs)  # type: ignore[arg-type]
