"""Stress harness: random parameters through the service layer (Phase 13).

Draws display-unit values for the GUI's parameter specs with Hypothesis, validates them with
``services.parameters.validate`` exactly as the GUI does, runs every valid case (steady, plus a
short transient when a scenario was drawn) and, every few valid draws, exports CSV / JSON / Excel.

Outcomes are *recorded*, never raised, so a time-boxed run keeps going:

- a draw that fails validation is a handled ``ConfigError`` (counted, not a failure);
- a ``RadthermError`` from a run or export is handled (counted by type, listed);
- any other exception is an **unhandled** failure (traceback and values kept);
- a check that does not hold on a completed run is a **check** failure.

Used by ``tests/stress/test_stress_short.py`` and ``scripts/stress_run.py``.
"""

from __future__ import annotations

import math
import tempfile
import time
import traceback
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

from radtherm.services.export_service import ExportService
from radtherm.services.parameters import SCENARIO_KINDS, case_values, validate
from radtherm.services.presets import PresetService
from radtherm.services.simulation_service import SimulationService
from radtherm.services.types import RadthermCase, RadthermError, SteadyResult, TransientResult

ENERGY_BALANCE_TOL = 1e-8
EXPORT_EVERY = 5
TRANSIENT_END_S = (5.0, 20.0)

# -- parameter ranges (display units), documented in the Phase 13 plan ------------------------
RANGES: dict[str, tuple[float, float]] = {
    "fuel_radius_mm": (3.0, 5.5),
    "gap_um": (20.0, 150.0),
    "clad_mm": (0.4, 0.9),
    "water_gap_mm": (1.5, 6.0),
    "length_m": (1.0, 4.5),
    "roughness_um": (0.5, 10.0),
    "k_fuel": (2.0, 6.0),
    "k_clad": (10.0, 25.0),
    "h_gap": (2_000.0, 20_000.0),
    "pressure_mpa": (7.0, 16.0),
    "t_in_c": (250.0, 320.0),
    "mdot": (0.05, 0.6),
    "qlin_kw_m": (5.0, 45.0),
    "k_loss": (0.0, 2.0),
    "relax": (0.5, 1.0),
    "dt_s": (0.1, 1.0),
    "step_time_s": (1.0, 4.0),
    "factor": (0.5, 1.3),
}
SHAPES = ("sine", "uniform", "chopped_cosine")
MESH = {"n_fuel": (5, 40), "n_clad": (3, 10), "n_axial": (10, 120), "grids": (0, 8)}


def _f(name: str) -> st.SearchStrategy[float]:
    lo, hi = RANGES[name]
    return st.floats(lo, hi, allow_nan=False, allow_infinity=False)


@st.composite
def parameter_values(draw: st.DrawFn, base: RadthermCase) -> dict[str, Any]:
    """Display values for every spec key, drawn around the reference case."""
    values: dict[str, Any] = dict(case_values(base))
    r_f = draw(_f("fuel_radius_mm"))
    r_ci = r_f + draw(_f("gap_um")) / 1e3
    r_co = r_ci + draw(_f("clad_mm"))
    values |= {
        "geometry.fuel_radius_m": r_f,
        "geometry.clad_inner_radius_m": r_ci,
        "geometry.clad_outer_radius_m": r_co,
        "geometry.rod_pitch_m": 2 * r_co + draw(_f("water_gap_mm")),
        "geometry.heated_length_m": draw(_f("length_m")),
        "geometry.wall_roughness_m": draw(_f("roughness_um")),
        "materials.fuel.conductivity_W_mK": draw(_f("k_fuel")),
        "materials.cladding.conductivity_W_mK": draw(_f("k_clad")),
        "materials.gap.conductance_W_m2K": draw(_f("h_gap")),
        "operating.pressure_Pa": draw(_f("pressure_mpa")),
        "operating.inlet_temperature_K": draw(_f("t_in_c")),
        "operating.mass_flow_kg_s": draw(_f("mdot")),
        "operating.linear_heat_rate_avg_W_m": draw(_f("qlin_kw_m")),
        "operating.axial_profile.shape": draw(
            st.sampled_from(["sine", "uniform", "chopped_cosine"])
        ),
        "operating.local_losses.inlet_loss_coefficient": draw(_f("k_loss")),
        "operating.local_losses.outlet_loss_coefficient": draw(_f("k_loss")),
        "operating.local_losses.spacer_grid_loss_coefficient": draw(_f("k_loss")),
        "operating.local_losses.spacer_grid_count": draw(st.integers(*MESH["grids"])),
        "numerics.n_radial_fuel": draw(st.integers(*MESH["n_fuel"])),
        "numerics.n_radial_clad": draw(st.integers(*MESH["n_clad"])),
        "numerics.n_axial": draw(st.integers(*MESH["n_axial"])),
        "numerics.under_relaxation": draw(_f("relax")),
    }
    kind = draw(st.sampled_from(SCENARIO_KINDS))
    values["scenario.kind"] = kind
    if kind != "none":
        end = draw(st.floats(*TRANSIENT_END_S))
        values["numerics.end_time_s"] = end
        values["numerics.time_step_s"] = draw(_f("dt_s"))
        step = draw(_f("step_time_s"))
        factor = draw(_f("factor"))
        if kind == "power_step":
            values |= {
                "power_step:scenario.time_s": step,
                "power_step:scenario.power_factor": factor,
            }
        elif kind == "power_ramp":
            values |= {
                "power_ramp:scenario.start_time_s": step,
                "power_ramp:scenario.end_time_s": step + draw(st.floats(0.5, 4.0)),
                "power_ramp:scenario.final_power_factor": factor,
            }
        elif kind == "mass_flow_step":
            values |= {
                "mass_flow_step:scenario.time_s": step,
                "mass_flow_step:scenario.flow_factor": factor,
            }
        else:
            values |= {
                "inlet_temperature_step:scenario.time_s": step,
                "inlet_temperature_step:scenario.new_inlet_temperature_K": draw(_f("t_in_c")),
            }
    return values


@dataclass
class Failure:
    """An unhandled exception or a failed check, with what is needed to reproduce it."""

    what: str
    detail: str
    values: dict[str, Any]


@dataclass
class StressStats:
    """Counters of one stress session."""

    draws: int = 0
    invalid: int = 0
    steady_runs: int = 0
    transient_runs: int = 0
    exports: int = 0
    handled: Counter[str] = field(default_factory=Counter)
    handled_examples: list[Failure] = field(default_factory=list)
    unhandled: list[Failure] = field(default_factory=list)
    check_failures: list[Failure] = field(default_factory=list)
    slowest_s: float = 0.0
    slowest_values: dict[str, Any] = field(default_factory=dict)
    advisories: int = 0

    @property
    def ok(self) -> bool:
        """No unhandled exception and every check held."""
        return not self.unhandled and not self.check_failures


def _check_steady(result: SteadyResult) -> list[str]:
    problems = []
    for name in ("T_fuel_K", "T_clad_K", "T_bulk_K", "T_wall_K"):
        if not np.all(np.isfinite(getattr(result.field, name))):
            problems.append(f"{name} not finite")
    s = result.summary
    if not s.outlet_temperature_K > s.inlet_temperature_K:
        problems.append(f"T_out {s.outlet_temperature_K} <= T_in {s.inlet_temperature_K}")
    if not abs(s.energy_balance_rel_error) <= ENERGY_BALANCE_TOL:
        problems.append(f"energy-balance error {s.energy_balance_rel_error:.3e}")
    if not result.convergence.converged:
        problems.append("returned without convergence")
    return problems


def _check_transient(result: TransientResult) -> list[str]:
    problems = []
    for name in ("T_fuel_K", "T_clad_K", "T_bulk_K", "T_wall_K"):
        if not np.all(np.isfinite(getattr(result, name))):
            problems.append(f"{name} not finite")
    if not result.completed:
        problems.append("transient did not complete")
    return problems


class StressRunner:
    """Runs draws through the services and records the outcomes in :attr:`stats`."""

    def __init__(self, out_dir: Path | None = None) -> None:
        self.base = PresetService().load("pwr_reference")
        self.service = SimulationService()
        self.exports = ExportService()
        self.out_dir = out_dir or Path(tempfile.mkdtemp(prefix="radtherm-stress-"))
        self.stats = StressStats()
        self._valid = 0

    def _guard(self, values: dict[str, Any], what: str, action: Any) -> Any:
        try:
            return action()
        except RadthermError as exc:
            self.stats.handled[type(exc).__name__] += 1
            if len(self.stats.handled_examples) < 20:
                self.stats.handled_examples.append(Failure(what, str(exc), values))
        except Exception:  # an unhandled failure is exactly what we are looking for
            self.stats.unhandled.append(Failure(what, traceback.format_exc(), values))
        return None

    def run_one(self, values: dict[str, Any]) -> None:
        """Validate, run and (sometimes) export one draw."""
        self.stats.draws += 1
        outcome = self._guard(values, "validate", lambda: validate(values, self.base))
        if outcome is None:
            return
        if not outcome.ok:
            self.stats.invalid += 1
            return
        self.stats.advisories += bool(outcome.advisories)
        case = outcome.case
        self._valid += 1
        start = time.perf_counter()
        steady = self._guard(values, "steady", lambda: self.service.run(case, "steady"))
        if steady is not None:
            self.stats.steady_runs += 1
            for problem in _check_steady(steady):
                self.stats.check_failures.append(Failure("steady check", problem, values))
        transient = None
        if case.scenario.kind != "none":
            transient = self._guard(
                values, "transient", lambda: self.service.run(case, "transient")
            )
            if transient is not None:
                self.stats.transient_runs += 1
                for problem in _check_transient(transient):
                    self.stats.check_failures.append(Failure("transient check", problem, values))
        elapsed = time.perf_counter() - start
        if elapsed > self.stats.slowest_s:
            self.stats.slowest_s, self.stats.slowest_values = elapsed, values
        result = transient if transient is not None else steady
        if result is not None and self._valid % EXPORT_EVERY == 0:
            folder = self.out_dir / f"draw{self.stats.draws}"
            done = self._guard(
                values,
                "export",
                lambda: (
                    self.exports.csv(result, folder),
                    self.exports.json(result, folder / "s.json"),
                    self.exports.excel(result, folder / "r.xlsx"),
                ),
            )
            self.stats.exports += done is not None

    def run_batch(self, n_examples: int, seed: int) -> None:
        """``n_examples`` Hypothesis draws with ``seed`` (no shrinking: outcomes are recorded)."""

        @settings(
            max_examples=n_examples,
            deadline=None,
            database=None,
            phases=[Phase.generate],
            suppress_health_check=list(HealthCheck),
        )
        @given(parameter_values(self.base))
        def batch(values: dict[str, Any]) -> None:
            self.run_one(values)

        from hypothesis import seed as with_seed

        with_seed(seed)(batch)()


def summary_lines(stats: StressStats, *, seed: int, wall_s: float) -> list[str]:
    """Markdown report lines."""
    valid = stats.draws - stats.invalid
    lines = [
        f"- Seed: {seed}; wall time {wall_s / 60:.1f} min",
        f"- Draws: {stats.draws}; valid: {valid}; rejected by validation (handled ConfigError): "
        f"{stats.invalid}",
        f"- Valid draws with input-range advisories: {stats.advisories}",
        f"- Steady runs: {stats.steady_runs}; transient runs: {stats.transient_runs}; "
        f"export sets (CSV + JSON + Excel): {stats.exports}",
        f"- Handled RadthermErrors from runs / exports: {dict(stats.handled) or 'none'}",
        f"- **Unhandled exceptions: {len(stats.unhandled)}**",
        f"- **Check failures: {len(stats.check_failures)}**",
        f"- Slowest valid draw: {stats.slowest_s:.2f} s",
    ]
    for title, items in (
        ("Unhandled", stats.unhandled),
        ("Check failures", stats.check_failures),
        ("Handled errors (first 20)", stats.handled_examples),
    ):
        if items:
            lines.append(f"\n### {title}\n")
            for item in items[:20]:
                lines.append(f"- {item.what}: {item.detail.strip().splitlines()[-1]}")
    if not math.isfinite(stats.slowest_s):
        lines.append("- (no valid draw)")
    return lines
