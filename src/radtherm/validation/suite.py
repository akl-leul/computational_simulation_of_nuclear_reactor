"""Numerical verification suite V1–V10 (master prompt §4) as structured records.

Every check returns :class:`CheckResult` records with the measured value, the master-prompt
threshold and the verdict. The tests in ``tests/unit/validation/test_suite.py`` assert the same
records that ``scripts/generate_verification_report.py`` prints, so the report never shows a
number that was not checked. Refinement studies (V6, V7) are :class:`RefinementStudy` objects
with observed orders ``p = ln(e_i/e_{i+1}) / ln(h_i/h_{i+1})``.

This is numerical verification against analytical solutions and limiting cases. It is not
experimental validation.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from radtherm.config import RadthermCase, load_preset
from radtherm.config.loader import parse_case
from radtherm.domain.fields import FieldState
from radtherm.domain.results import SteadyResult
from radtherm.physics.fluid_dynamics import RE_LAMINAR_MAX, mass_flow_kg_s
from radtherm.physics.pressure_drop import COLEBROOK_RE_MIN, darcy_friction_factor
from radtherm.physics.properties import ConstantProperties
from radtherm.solver.coupling import cell_volumetric_heat_W_m3
from radtherm.solver.radial import solve_radial_steady
from radtherm.solver.spatial_grid import make_radial_grid
from radtherm.solver.steady import solve_steady
from radtherm.solver.transient import solve_transient
from radtherm.validation.analytical import coolant_temperature_sine_K, fuel_parabola_K
from radtherm.validation.conservation import steady_energy_balance, transient_energy_balance

__all__ = [
    "CheckResult",
    "ProfileOverlay",
    "RefinementStudy",
    "SuiteSettings",
    "TimeSeries",
    "VerificationSuiteResult",
    "check_v1_v2_radial",
    "check_v3_coolant",
    "check_v4_energy_balance",
    "check_v5_transient_energy",
    "check_v6_mesh_refinement",
    "check_v7_time_refinement",
    "check_v8_transient_to_steady",
    "check_v9_limits",
    "check_v10_hydraulics",
    "run_verification_suite",
    "with_values",
]

FloatArray = NDArray[np.float64]

REFERENCE_PRESET = "pwr_reference"

# master prompt §4 pass criteria
PROFILE_REL_TOL = 5.0e-3  # V1, V2, V3: 0.5 %
STEADY_BALANCE_REL_TOL = 1.0e-3  # V4: 0.1 %
TRANSIENT_BALANCE_REL_TOL = 1.0e-2  # V5: 1 % at every step
TRANSIENT_TO_STEADY_TOL_K = 0.1  # V8
FIXED_POINT_END_S = 10.0  # V8b: length of the steady-IC drift run
CONDUCTION_ORDER = 2.0  # V6
UPWIND_ORDER = 1.0  # V6
BACKWARD_EULER_ORDER = 1.0  # V7
ORDER_HALF_BAND = 0.1  # observed order accepted within ± 0.1 of the formal order
EXACT_SCHEME_TOL = 1.0e-10  # "exact to round-off" relative error (fuel parabola, V6)

# V9 / V10 thresholds (limiting cases and identities; not in the master prompt table)
UNIFORM_TEMPERATURE_TOL_K = 1.0e-6  # V9a: q''' = 0 → T = T_in
LIMIT_CONDUCTANCE_W_M2K = 1.0e12  # "→ ∞" stand-in for h and h_gap (V9b, V9c)
LIMIT_DROP_TOL_K = 1.0e-5  # V9b film ΔT, V9c gap ΔT at the stand-in conductance
IDENTITY_REL_TOL = 1.0e-12  # V10a ṁ = ρAu, V10d ΔP terms sum
FRICTION_JUMP_REL_TOL = 1.0e-9  # V10b f_D continuity at the regime switches
SWITCH_PROBE_REL = 1.0e-12  # V10b: evaluate f just below the switch, Re·(1 − 1e-12)
TRANSITION_PROBE_RE = 3000.0  # V10c: Re inside the 2 300–4 000 transition band
FRICTION_CURVE_RE = (1.0e3, 1.0e5)  # V10 figure range
FRICTION_CURVE_POINTS = 400

# V5 / V7 / V8 scenarios (same as tests/verification)
V5_SCENARIOS: tuple[dict[str, object], ...] = (
    {"kind": "power_step", "time_s": 1.0, "power_factor": 1.15},
    {"kind": "power_ramp", "start_time_s": 1.0, "end_time_s": 8.0, "final_power_factor": 0.6},
    {"kind": "mass_flow_step", "time_s": 1.0, "flow_factor": 0.8},
    {"kind": "inlet_temperature_step", "time_s": 1.0, "new_inlet_temperature_K": 570.15},
)
V7_SCENARIOS: tuple[dict[str, object], ...] = (
    {"kind": "power_step", "time_s": 0.0, "power_factor": 1.2},
    {"kind": "mass_flow_step", "time_s": 0.0, "flow_factor": 0.8},
)


@dataclass(frozen=True)
class CheckResult:
    """One verification record.

    Attributes:
        check_id: "V1", "V9b", ... (master prompt §4 numbering).
        title: What is compared.
        criterion: Pass criterion in words, e.g. "max rel. error < 0.5 %".
        value: Measured quantity (same unit as ``threshold``).
        threshold: Upper bound; the check passes if ``value < threshold``.
        passed: Verdict.
        detail: Mesh, case or note.
    """

    check_id: str
    title: str
    criterion: str
    value: float
    threshold: float
    passed: bool
    detail: str = ""

    @classmethod
    def below(
        cls,
        check_id: str,
        title: str,
        criterion: str,
        value: float,
        threshold: float,
        detail: str = "",
    ) -> CheckResult:
        """Record that passes when ``value < threshold`` (NaN fails)."""
        v = float(value)
        return cls(check_id, title, criterion, v, threshold, bool(v < threshold), detail)


@dataclass(frozen=True)
class RefinementStudy:
    """Mesh or time-step refinement study (V6, V7).

    ``errors[i]`` belongs to ``error_steps[i]``. With an exact reference these are the step
    sizes; with successive differences ``|f_i − f_{i+1}|`` they are the coarser step of each pair.

    Attributes:
        name: Short identifier (file and table key).
        quantity: What is measured, e.g. "clad ΔT".
        step_label: Step-size symbol and unit, e.g. "Δr (m)".
        step_sizes: Step sizes h of the runs (coarse → fine).
        values: Measured quantity per run.
        errors: Error measure per entry of ``error_steps``.
        error_steps: Step sizes the errors belong to.
        reference: "analytical" or "successive differences".
        expected_order: Formal order of the scheme, or None (exact scheme / info only).
        order_band: Accepted (low, high) for every observed order, or None (reported only).
        exact_tol: If set, the study passes when every error is below it (exact schemes).
        require_monotone: If True, the errors must decrease strictly.
        note: Free text for the report.
    """

    name: str
    quantity: str
    step_label: str
    step_sizes: FloatArray
    values: FloatArray
    errors: FloatArray
    error_steps: FloatArray
    reference: str
    expected_order: float | None = None
    order_band: tuple[float, float] | None = None
    exact_tol: float | None = None
    require_monotone: bool = False
    note: str = ""

    @property
    def orders(self) -> FloatArray:
        """Observed orders between consecutive error entries (NaN where undefined)."""
        e = self.errors
        h = self.error_steps
        out = np.full(max(e.size - 1, 0), np.nan)
        for i in range(out.size):
            if e[i] > 0.0 and e[i + 1] > 0.0:
                out[i] = math.log(e[i] / e[i + 1]) / math.log(h[i] / h[i + 1])
        return out

    @property
    def extrapolated_value(self) -> float | None:
        """Richardson extrapolation from the three finest runs.

        Only for successive-difference studies of a quantity with a formal order (None otherwise).
        """
        if self.reference != SUCCESSIVE or self.expected_order is None or self.values.size < 3:
            return None
        p = self.orders[-1] if self.orders.size else math.nan
        f2, f3 = float(self.values[-2]), float(self.values[-1])
        ratio = float(self.step_sizes[-2] / self.step_sizes[-1])
        if not math.isfinite(p) or p <= 0.0:
            return None
        return float(f3 + (f3 - f2) / (ratio**p - 1.0))

    @property
    def passed(self) -> bool:
        """Verdict: exact tolerance, order band and/or monotone decrease, as configured."""
        ok = True
        if self.exact_tol is not None:
            ok &= bool(np.all(self.errors < self.exact_tol))
        if self.order_band is not None:
            lo, hi = self.order_band
            ok &= bool(np.all((self.orders > lo) & (self.orders < hi)))
        if self.require_monotone:
            ok &= bool(np.all(np.diff(self.errors) < 0.0))
        return ok


ANALYTICAL = "analytical"
SUCCESSIVE = "successive differences"


def _study(
    name: str,
    quantity: str,
    step_label: str,
    steps: Sequence[float],
    values: Sequence[float],
    *,
    exact: Sequence[float] | None = None,
    relative_to: float | None = None,
    **kwargs: object,
) -> RefinementStudy:
    """Build a study from runs; errors vs ``exact`` or from successive differences."""
    h = np.asarray(steps, dtype=np.float64)
    v = np.asarray(values, dtype=np.float64)
    if exact is not None:
        err = np.abs(v - np.asarray(exact, dtype=np.float64))
        err_h, ref = h, ANALYTICAL
    else:
        err = np.abs(np.diff(v))
        err_h, ref = h[:-1], SUCCESSIVE
    if relative_to is not None:
        err = err / relative_to
    return RefinementStudy(
        name=name,
        quantity=quantity,
        step_label=step_label,
        step_sizes=h,
        values=v,
        errors=err,
        error_steps=err_h,
        reference=ref,
        **kwargs,  # type: ignore[arg-type]
    )


@dataclass(frozen=True)
class ProfileOverlay:
    """Numerical vs analytical profile for an overlay figure (``analytical`` may be None).

    ``analytical`` is sampled at ``analytical_x`` (a dense grid for a smooth curve);
    ``analytical_at_x`` is the exact value at the numerical points ``x`` (for the error panel).
    """

    name: str
    x: FloatArray
    numerical: FloatArray
    analytical: FloatArray | None
    x_label: str
    y_label: str
    title: str
    analytical_x: FloatArray | None = None
    analytical_at_x: FloatArray | None = None


@dataclass(frozen=True)
class TimeSeries:
    """A history for a figure (V8 decay)."""

    name: str
    time_s: FloatArray
    values: FloatArray
    y_label: str
    title: str


@dataclass(frozen=True)
class SuiteSettings:
    """Grids and run lengths. ``SuiteSettings.quick()`` is the fast variant for tests."""

    clad_nodes: tuple[int, ...] = (4, 8, 16, 32)
    fuel_nodes: tuple[int, ...] = (3, 10, 30, 60)
    coolant_cells: tuple[int, ...] = (25, 50, 100, 200)
    coupled_cells: tuple[int, ...] = (25, 50, 100, 200)
    coupled_fuel_nodes: tuple[int, ...] = (10, 20, 40, 80)
    time_steps_s: tuple[float, ...] = (0.2, 0.1, 0.05, 0.025)
    pre_asymptotic_steps_s: tuple[float, ...] = (0.4, 0.2, 0.1)
    time_order_end_s: float = 5.0
    v5_end_s: float = 20.0
    v8_end_s: float = 100.0

    @classmethod
    def quick(cls) -> SuiteSettings:
        """Coarser coupled studies and shorter V5 (same thresholds)."""
        return cls(
            coupled_cells=(10, 20, 40, 80),
            coupled_fuel_nodes=(5, 10, 20, 40),
            pre_asymptotic_steps_s=(),
            v5_end_s=10.0,
        )


@dataclass(frozen=True)
class VerificationSuiteResult:
    """Everything the report needs: records, studies and figure data."""

    checks: tuple[CheckResult, ...]
    studies: tuple[RefinementStudy, ...]
    overlays: tuple[ProfileOverlay, ...]
    series: tuple[TimeSeries, ...] = field(default=())

    @property
    def passed(self) -> bool:
        """True if every check and every asserted study passed."""
        return all(c.passed for c in self.checks) and all(s.passed for s in self.studies)

    @property
    def check_ids(self) -> tuple[str, ...]:
        """Top-level IDs present (V1 … V10)."""
        ids = {c.check_id.rstrip("abcdefgh") for c in self.checks}
        return tuple(sorted(ids, key=lambda s: int(s[1:])))


def with_values(case: RadthermCase, **dotted: object) -> RadthermCase:
    """Re-validated copy of ``case`` with dotted-path overrides, e.g. ``numerics.n_axial=20``.

    Raises:
        ConfigError: If the modified case is invalid.
    """
    data = case.model_dump(mode="json", round_trip=True, exclude_none=True)
    for path, value in dotted.items():
        *parents, leaf = path.split(".")
        node = data
        for key in parents:
            node = node.setdefault(key, {})
        node[leaf] = value
    return parse_case(data)


def _reference() -> RadthermCase:
    return load_preset(REFERENCE_PRESET)


def _peak_slice(res: SteadyResult) -> int:
    return int(np.argmax(res.field.T_fuel_K[:, 0]))


# --------------------------------------------------------------------------------------- V1, V2
def check_v1_v2_radial(
    res: SteadyResult,
) -> tuple[list[CheckResult], list[ProfileOverlay]]:
    """V1 fuel parabola and V2 cladding log profile at the peak slice of a steady result."""
    case = res.case
    g, m = case.geometry, case.materials
    k = _peak_slice(res)
    q3 = float(cell_volumetric_heat_W_m3(case, res.mesh.z_faces_m)[k])
    q_lin = float(res.linear_heat_rate_W_m[k])
    t_f = res.field.T_fuel_K[k]
    t_c = res.field.T_clad_K[k]
    r_f, r_c = res.mesh.r_fuel_m, res.mesh.r_clad_m

    exact_f = fuel_parabola_K(r_f, float(t_f[-1]), q3, g.fuel_radius_m, m.fuel.conductivity_W_mK)
    rise_f = float(exact_f[0] - t_f[-1])
    v1 = float(np.max(np.abs(t_f - exact_f))) / rise_f

    k_c = m.cladding.conductivity_W_mK
    exact_c = t_c[0] - q_lin * np.log(r_c / g.clad_inner_radius_m) / (2.0 * math.pi * k_c)
    drop_c = q_lin * math.log(g.clad_outer_radius_m / g.clad_inner_radius_m) / (2.0 * math.pi * k_c)
    v2 = float(np.max(np.abs(t_c - exact_c))) / drop_c

    gap_exact = q_lin / (2.0 * math.pi * g.fuel_radius_m * m.gap.conductance_W_m2K)
    gap_err = abs(float(t_f[-1] - t_c[0]) - gap_exact) / gap_exact

    mesh = (
        f"N_f = {res.mesh.n_fuel}, N_c = {res.mesh.n_clad}, peak slice z = {res.mesh.z_m[k]:.3f} m"
    )
    checks = [
        CheckResult.below(
            "V1",
            "Fuel radial profile vs analytical parabola",
            "max rel. error < 0.5 % of the fuel ΔT",
            v1,
            PROFILE_REL_TOL,
            mesh,
        ),
        CheckResult.below(
            "V2",
            "Cladding profile vs analytical log profile",
            "max rel. error < 0.5 % of the clad ΔT",
            v2,
            PROFILE_REL_TOL,
            mesh,
        ),
        CheckResult.below(
            "V2b",
            "Gap ΔT vs q'/(2π R_f h_gap)",
            "rel. error < 0.5 %",
            gap_err,
            PROFILE_REL_TOL,
            mesh,
        ),
    ]
    r_dense_f = np.linspace(0.0, g.fuel_radius_m, 200)
    r_dense_c = np.linspace(g.clad_inner_radius_m, g.clad_outer_radius_m, 50)
    overlays = [
        ProfileOverlay(
            "v1_fuel_profile",
            r_f,
            t_f,
            fuel_parabola_K(
                r_dense_f, float(t_f[-1]), q3, g.fuel_radius_m, m.fuel.conductivity_W_mK
            ),
            "r (m)",
            "T (K)",
            "V1 — fuel temperature at the peak slice",
            r_dense_f,
            exact_f,
        ),
        ProfileOverlay(
            "v2_clad_profile",
            r_c,
            t_c,
            t_c[0] - q_lin * np.log(r_dense_c / g.clad_inner_radius_m) / (2.0 * math.pi * k_c),
            "r (m)",
            "T (K)",
            "V2 — cladding temperature at the peak slice",
            r_dense_c,
            exact_c,
        ),
    ]
    return checks, overlays


# -------------------------------------------------------------------------------------------- V3
def _sine_bulk(case: RadthermCase, z: FloatArray) -> FloatArray:
    op = case.operating
    return coolant_temperature_sine_K(
        z,
        op.inlet_temperature_K,
        op.linear_heat_rate_avg_W_m,
        case.geometry.heated_length_m,
        op.mass_flow_kg_s,
        case.materials.coolant.specific_heat_J_kgK,
    )


def check_v3_coolant(res: SteadyResult) -> tuple[list[CheckResult], list[ProfileOverlay]]:
    """V3: coolant faces (primary) and cells vs the analytical sine-profile solution."""
    case = res.case
    faces = _sine_bulk(case, res.mesh.z_faces_m)
    rise = float(faces[-1] - faces[0])
    face_err = float(np.max(np.abs(res.T_bulk_faces_K - faces))) / rise
    cells = _sine_bulk(case, res.mesh.z_m)
    cell_err = float(np.max(np.abs(res.field.T_bulk_K - cells) / cells))
    detail = f"N_z = {res.mesh.n_axial}, sine profile"
    checks = [
        CheckResult.below(
            "V3",
            "Coolant T_b at cell faces vs analytical sine solution",
            "max error < 0.5 % of the coolant rise",
            face_err,
            PROFILE_REL_TOL,
            detail,
        ),
        CheckResult.below(
            "V3b",
            "Coolant T_b at cell centres (upwind value) vs analytical",
            "max rel. error < 0.5 % (in K)",
            cell_err,
            PROFILE_REL_TOL,
            detail + "; first-order donor-cell offset, see V6",
        ),
    ]
    z_dense = np.linspace(0.0, case.geometry.heated_length_m, 200)
    overlay = ProfileOverlay(
        "v3_coolant_profile",
        res.mesh.z_faces_m,
        res.T_bulk_faces_K,
        _sine_bulk(case, z_dense),
        "z (m)",
        "T_b (K)",
        "V3 — coolant bulk temperature (faces) vs analytical",
        z_dense,
        faces,
    )
    return checks, [overlay]


# -------------------------------------------------------------------------------------------- V4
def check_v4_energy_balance(res: SteadyResult) -> list[CheckResult]:
    """V4: |Q_gen − ṁ c_p (T_out − T_in)| / Q_gen for a steady result."""
    bal = steady_energy_balance(res)
    return [
        CheckResult.below(
            "V4",
            "Steady global energy balance",
            "|Q_gen − ṁc_p(T_out − T_in)| / Q_gen < 0.1 %",
            bal.relative_error,
            STEADY_BALANCE_REL_TOL,
            f"Q_gen = {bal.generated_W:.1f} W",
        )
    ]


# -------------------------------------------------------------------------------------------- V5
def check_v5_transient_energy(case: RadthermCase, end_time_s: float) -> list[CheckResult]:
    """V5: per-step balance incl. dU/dt, four scenarios, solver and independent recomputation."""
    out = []
    for i, scenario in enumerate(V5_SCENARIOS):
        res = solve_transient(
            with_values(case, scenario=scenario, **{"numerics.end_time_s": end_time_s})
        )
        solver = float(np.max(res.energy_balance_rel_error))
        independent = float(np.max(transient_energy_balance(res)))
        out.append(
            CheckResult.below(
                f"V5{'abcd'[i]}",
                f"Transient energy balance incl. dU/dt — {scenario['kind']}",
                "max over all steps < 1 % (solver | independent recomputation)",
                max(solver, independent),
                TRANSIENT_BALANCE_REL_TOL,
                f"{res.n_steps} steps; solver {solver:.2e}, independent {independent:.2e}",
            )
        )
    return out


# -------------------------------------------------------------------------------------------- V6
def _clad_drop_rel_error(case: RadthermCase, n_clad: int, q3: float, h: float, t_b: float) -> float:
    g, m = case.geometry, case.materials
    grid = make_radial_grid(
        g.fuel_radius_m, g.clad_inner_radius_m, g.clad_outer_radius_m, 3, n_clad
    )
    sol = solve_radial_steady(grid, m, q3, h, t_b)
    q_lin = math.pi * g.fuel_radius_m**2 * q3
    exact = (
        q_lin
        * math.log(g.clad_outer_radius_m / g.clad_inner_radius_m)
        / (2.0 * math.pi * m.cladding.conductivity_W_mK)
    )
    return abs(float(sol.T_clad_K[0, 0] - sol.T_clad_K[0, -1]) - exact) / exact


def check_v6_mesh_refinement(
    res: SteadyResult, settings: SuiteSettings
) -> tuple[list[CheckResult], list[RefinementStudy]]:
    """V6: radial (clad order 2, fuel exact), axial coolant (order 1), coupled fuel T vs N_z."""
    case = res.case
    g, m = case.geometry, case.materials
    k = _peak_slice(res)
    q3 = float(cell_volumetric_heat_W_m3(case, res.mesh.z_faces_m)[k])
    h = float(res.heat_transfer_coefficient_W_m2K[k])
    t_b = float(res.field.T_bulk_K[k])
    clad_thickness = g.clad_outer_radius_m - g.clad_inner_radius_m

    # clad radial vs analytical ΔT (errors already relative)
    clad_h = [clad_thickness / (n - 1) for n in settings.clad_nodes]
    clad_err = [_clad_drop_rel_error(case, n, q3, h, t_b) for n in settings.clad_nodes]
    clad = _study(
        "v6_clad_radial",
        "clad ΔT, rel. error",
        "Δr (m)",
        clad_h,
        clad_err,
        exact=[0.0] * len(clad_err),
        expected_order=CONDUCTION_ORDER,
        order_band=(CONDUCTION_ORDER - ORDER_HALF_BAND, CONDUCTION_ORDER + ORDER_HALF_BAND),
        note="single slice at the peak-slice q''', h and T_b of the reference result",
    )

    # fuel radial: exact to round-off (plan Q1)
    fuel_h, fuel_err = [], []
    for n in settings.fuel_nodes:
        grid = make_radial_grid(
            g.fuel_radius_m,
            g.clad_inner_radius_m,
            g.clad_outer_radius_m,
            n,
            case.numerics.n_radial_clad,
        )
        sol = solve_radial_steady(grid, m, q3, h, t_b)
        t_s = float(sol.T_fuel_K[0, -1])
        exact = fuel_parabola_K(grid.r_fuel_m, t_s, q3, g.fuel_radius_m, m.fuel.conductivity_W_mK)
        fuel_h.append(g.fuel_radius_m / (n - 1))
        fuel_err.append(float(np.max(np.abs(sol.T_fuel_K[0] - exact))) / float(exact[0] - t_s))
    fuel = _study(
        "v6_fuel_radial",
        "fuel profile, max rel. error",
        "Δr (m)",
        fuel_h,
        fuel_err,
        exact=[0.0] * len(fuel_err),
        exact_tol=EXACT_SCHEME_TOL,
        note="exact for uniform q''' and constant k (quadratic solution); no order measurable",
    )

    # coolant axial vs analytical sine (cell values, upwind)
    cool_h, cool_err = [], []
    for n in settings.coolant_cells:
        c = with_values(
            case,
            **{"numerics.n_axial": n, "numerics.n_radial_fuel": 5, "numerics.n_radial_clad": 3},
        )
        r = solve_steady(c)
        cool_h.append(g.heated_length_m / n)
        cool_err.append(float(np.max(np.abs(r.field.T_bulk_K - _sine_bulk(c, r.mesh.z_m)))))
    coolant = _study(
        "v6_coolant_axial",
        "T_b at cell centres, max error (K)",
        "Δz (m)",
        cool_h,
        cool_err,
        exact=[0.0] * len(cool_err),
        expected_order=UPWIND_ORDER,
        order_band=(UPWIND_ORDER - ORDER_HALF_BAND, UPWIND_ORDER + ORDER_HALF_BAND),
        note="donor-cell value at the cell centre vs analytical sine solution",
    )

    # coupled steady vs N_z (successive differences; plan Q2). The asserted quantity is the
    # volume-averaged fuel T, a smooth integral functional. The peak fuel T is a maximum over
    # cells: it depends on where the cell faces fall relative to the peak (e.g. N_z = 25 and 50
    # share the outlet face 0.52 L of the peak cell and give identical values), so it is
    # reported only.
    zc_h, zc_avg, zc_peak = [], [], []
    for n in settings.coupled_cells:
        r = solve_steady(with_values(case, **{"numerics.n_axial": n}))
        zc_h.append(g.heated_length_m / n)
        zc_avg.append(r.summary.avg_fuel_temperature_K)
        zc_peak.append(r.summary.max_fuel_temperature_K)
    coupled_z = _study(
        "v6_coupled_axial",
        "coupled: average fuel T vs N_z (K)",
        "Δz (m)",
        zc_h,
        zc_avg,
        expected_order=UPWIND_ORDER,
        require_monotone=True,
        note="no analytical solution; successive differences and Richardson estimate",
    )
    coupled_peak = _study(
        "v6_coupled_axial_peak",
        "coupled: peak fuel T vs N_z (K)",
        "Δz (m)",
        zc_h,
        zc_peak,
        note="reported only: a maximum over cells, sensitive to where the cell faces fall",
    )

    # coupled peak fuel T vs N_f (reported only: radial error is round-off)
    fc_h, fc_v = [], []
    for n in settings.coupled_fuel_nodes:
        r = solve_steady(with_values(case, **{"numerics.n_radial_fuel": n}))
        fc_h.append(g.fuel_radius_m / (n - 1))
        fc_v.append(r.summary.max_fuel_temperature_K)
    coupled_f = _study(
        "v6_coupled_radial",
        "coupled: peak fuel T vs N_f (K)",
        "Δr (m)",
        fc_h,
        fc_v,
        note="reported only: the fuel scheme is exact, differences are round-off",
    )

    checks = [
        CheckResult.below(
            "V6a",
            "Clad radial order (vs analytical ΔT)",
            "|p − 2| < 0.1 for every grid pair",
            float(np.max(np.abs(clad.orders - CONDUCTION_ORDER))),
            ORDER_HALF_BAND,
            "orders " + ", ".join(f"{p:.3f}" for p in clad.orders),
        ),
        CheckResult.below(
            "V6b",
            "Fuel radial profile on all grids (exact scheme)",
            "max rel. error < 1e-10",
            float(np.max(fuel.errors)),
            EXACT_SCHEME_TOL,
            "N_f = " + ", ".join(str(n) for n in settings.fuel_nodes),
        ),
        CheckResult.below(
            "V6c",
            "Coolant axial order (upwind, vs analytical)",
            "|p − 1| < 0.1 for every grid pair",
            float(np.max(np.abs(coolant.orders - UPWIND_ORDER))),
            ORDER_HALF_BAND,
            "orders " + ", ".join(f"{p:.3f}" for p in coolant.orders),
        ),
        CheckResult(
            "V6d",
            "Coupled average fuel T converges with N_z",
            "successive differences decrease",
            float(coupled_z.errors[-1]),
            float(coupled_z.errors[0]),
            coupled_z.passed,
            "differences (K) " + ", ".join(f"{d:.3g}" for d in coupled_z.errors),
        ),
    ]
    return checks, [clad, fuel, coolant, coupled_z, coupled_peak, coupled_f]


# -------------------------------------------------------------------------------------------- V7
def _time_values(
    case: RadthermCase, scenario: dict[str, object], dt: float, end: float
) -> tuple[float, float]:
    r = solve_transient(
        with_values(
            case, scenario=scenario, **{"numerics.time_step_s": dt, "numerics.end_time_s": end}
        )
    )
    return float(np.max(r.T_fuel_K[-1, :, 0])), float(r.T_bulk_K[-1, -1])


def check_v7_time_refinement(
    case: RadthermCase, settings: SuiteSettings
) -> tuple[list[CheckResult], list[RefinementStudy]]:
    """V7: backward-Euler order from successive differences of T at the end time."""
    checks: list[CheckResult] = []
    studies: list[RefinementStudy] = []
    band = (BACKWARD_EULER_ORDER - ORDER_HALF_BAND, BACKWARD_EULER_ORDER + ORDER_HALF_BAND)
    end = settings.time_order_end_s
    for i, scenario in enumerate(V7_SCENARIOS):
        kind = str(scenario["kind"])
        runs = [_time_values(case, scenario, dt, end) for dt in settings.time_steps_s]
        for col, label in enumerate(("peak centreline T", "outlet T")):
            s = _study(
                f"v7_{kind}_{'centre' if col == 0 else 'outlet'}",
                f"{kind}: {label} at t = {end:g} s (K)",
                "Δt (s)",
                settings.time_steps_s,
                [r[col] for r in runs],
                expected_order=BACKWARD_EULER_ORDER,
                order_band=band,
            )
            studies.append(s)
        pair = studies[-2:]
        worst = max(float(np.max(np.abs(s.orders - BACKWARD_EULER_ORDER))) for s in pair)
        checks.append(
            CheckResult.below(
                f"V7{'ab'[i]}",
                f"Time-step order (backward Euler) — {kind}",
                "|p − 1| < 0.1 for every Δt pair",
                worst,
                ORDER_HALF_BAND,
                "Δt = "
                + "/".join(f"{d:g}" for d in settings.time_steps_s)
                + " s; orders "
                + "; ".join(", ".join(f"{p:.3f}" for p in s.orders) for s in pair),
            )
        )
        if settings.pre_asymptotic_steps_s and i == 0:
            pre = [_time_values(case, scenario, dt, end) for dt in settings.pre_asymptotic_steps_s]
            studies.append(
                _study(
                    f"v7_{kind}_pre_asymptotic",
                    f"{kind}: peak centreline T, coarse Δt (info)",
                    "Δt (s)",
                    settings.pre_asymptotic_steps_s,
                    [r[0] for r in pre],
                    expected_order=BACKWARD_EULER_ORDER,
                    note="pre-asymptotic: Δt is about half the coolant transit time; reported only",
                )
            )
    return checks, studies


# -------------------------------------------------------------------------------------------- V8
def check_v8_transient_to_steady(
    case: RadthermCase, end_time_s: float
) -> tuple[list[CheckResult], list[TimeSeries]]:
    """V8: constant power from a uniform T_in state → steady; the steady state is a fixed point."""
    c = with_values(case, **{"numerics.end_time_s": end_time_s})
    steady = solve_steady(c)
    m = steady.mesh
    t_in = c.operating.inlet_temperature_K
    uniform = FieldState(
        mesh=m,
        time_s=0.0,
        T_fuel_K=np.full((m.n_axial, m.n_fuel), t_in),
        T_clad_K=np.full((m.n_axial, m.n_clad), t_in),
        T_bulk_K=np.full(m.n_axial, t_in),
        T_wall_K=np.full(m.n_axial, t_in),
    )
    res = solve_transient(c, initial_state=uniform)
    dev = np.max(
        np.stack(
            [
                np.max(np.abs(res.T_fuel_K - steady.field.T_fuel_K), axis=(1, 2)),
                np.max(np.abs(res.T_clad_K - steady.field.T_clad_K), axis=(1, 2)),
                np.max(np.abs(res.T_bulk_K - steady.field.T_bulk_K), axis=1),
            ]
        ),
        axis=0,
    )
    fixed = solve_transient(
        with_values(case, **{"numerics.end_time_s": min(end_time_s, FIXED_POINT_END_S)})
    )
    drift = max(
        float(np.max(np.abs(fixed.T_fuel_K - fixed.T_fuel_K[0]))),
        float(np.max(np.abs(fixed.T_bulk_K - fixed.T_bulk_K[0]))),
    )
    checks = [
        CheckResult.below(
            "V8",
            "Constant-power transient from uniform T_in converges to steady",
            f"max |T − T_steady| at t = {end_time_s:g} s < 0.1 K",
            float(dev[-1]),
            TRANSIENT_TO_STEADY_TOL_K,
            f"{res.n_steps} steps of {c.numerics.time_step_s:g} s",
        ),
        CheckResult.below(
            "V8b",
            "Steady initial condition is a fixed point of the transient",
            "max drift < 0.1 K",
            drift,
            TRANSIENT_TO_STEADY_TOL_K,
            f"{fixed.n_steps} steps",
        ),
    ]
    series = TimeSeries(
        "v8_transient_to_steady",
        res.times_s,
        dev,
        "max |T − T_steady| (K)",
        "V8 — approach to the steady state from a uniform T_in start",
    )
    return checks, [series]


# -------------------------------------------------------------------------------------------- V9
def check_v9_limits(res: SteadyResult) -> list[CheckResult]:
    """V9: q''' = 0 → T = T_in (coupled); h → ∞ → T_w → T_b; h_gap → ∞ → no gap ΔT (slice)."""
    case = res.case
    zero = solve_steady(with_values(case, **{"operating.linear_heat_rate_avg_W_m": 0.0}))
    t_in = case.operating.inlet_temperature_K
    f = zero.field
    uniform = max(
        float(np.max(np.abs(a - t_in))) for a in (f.T_fuel_K, f.T_clad_K, f.T_bulk_K, f.T_wall_K)
    )
    g, m = case.geometry, case.materials
    k = _peak_slice(res)
    q3 = float(cell_volumetric_heat_W_m3(case, res.mesh.z_faces_m)[k])
    t_b = float(res.field.T_bulk_K[k])
    grid = make_radial_grid(
        g.fuel_radius_m,
        g.clad_inner_radius_m,
        g.clad_outer_radius_m,
        case.numerics.n_radial_fuel,
        case.numerics.n_radial_clad,
    )
    film = solve_radial_steady(grid, m, q3, LIMIT_CONDUCTANCE_W_M2K, t_b)
    stiff_gap = m.replace(gap=m.gap.replace(conductance_W_m2K=LIMIT_CONDUCTANCE_W_M2K))
    gap = solve_radial_steady(
        grid, stiff_gap, q3, float(res.heat_transfer_coefficient_W_m2K[k]), t_b
    )
    return [
        CheckResult.below(
            "V9a",
            "q''' = 0 → uniform T = T_in (coupled steady)",
            "max |T − T_in| < 1e-6 K",
            uniform,
            UNIFORM_TEMPERATURE_TOL_K,
        ),
        CheckResult.below(
            "V9b",
            "h → ∞ → T_w → T_b (peak slice, h = 1e12 W/(m²·K))",
            "T_w − T_b < 1e-5 K",
            float(film.T_clad_K[0, -1]) - t_b,
            LIMIT_DROP_TOL_K,
        ),
        CheckResult.below(
            "V9c",
            "h_gap → ∞ → no gap ΔT (peak slice, h_gap = 1e12 W/(m²·K))",
            "T_fs − T_ci < 1e-5 K",
            float(gap.T_fuel_K[0, -1] - gap.T_clad_K[0, 0]),
            LIMIT_DROP_TOL_K,
        ),
    ]


# ------------------------------------------------------------------------------------------- V10
def check_v10_hydraulics(res: SteadyResult) -> tuple[list[CheckResult], list[ProfileOverlay]]:
    """V10: ṁ = ρAu; f_D continuous at 2 300 and 4 000; transition warning; ΔP terms sum."""
    case = res.case
    g = case.geometry
    props = ConstantProperties(case.materials.coolant).coolant(
        res.field.T_bulk_K, case.operating.pressure_Pa
    )
    mdot = mass_flow_kg_s(res.velocity_m_s, props.density_kg_m3, g.flow_area_m2)
    v10a = float(np.max(np.abs(mdot - res.summary.mass_flow_kg_s))) / res.summary.mass_flow_kg_s

    eps = g.relative_roughness
    jump = 0.0
    for re_switch in (RE_LAMINAR_MAX, COLEBROOK_RE_MIN):
        f, _ = darcy_friction_factor(
            np.array([re_switch * (1.0 - SWITCH_PROBE_REL), re_switch]), eps
        )
        jump = max(jump, abs(float(f[1] - f[0])) / float(f[1]))
    _, rep = darcy_friction_factor(TRANSITION_PROBE_RE, eps)
    warned = any("transitional" in w for w in rep.warnings)

    dp = res.pressure_drop
    v10d = abs(dp.total_Pa - (dp.friction_Pa + dp.local_Pa + dp.elevation_Pa)) / dp.total_Pa
    checks = [
        CheckResult.below(
            "V10a",
            "ṁ = ρ A u consistency (reference result, every cell)",
            "max rel. difference < 1e-12",
            v10a,
            IDENTITY_REL_TOL,
        ),
        CheckResult.below(
            "V10b",
            "f_D continuous at Re = 2 300 and 4 000",
            "rel. jump < 1e-9",
            jump,
            FRICTION_JUMP_REL_TOL,
        ),
        CheckResult(
            "V10c",
            "Warning in the transition band (Re = 3 000)",
            "a 'transitional' warning is issued",
            1.0 if warned else 0.0,
            1.0,
            warned,
            "value 1 = warning issued",
        ),
        CheckResult.below(
            "V10d",
            "ΔP terms (friction + local + elevation) sum to the total",
            "rel. difference < 1e-12",
            v10d,
            IDENTITY_REL_TOL,
            f"ΔP = {dp.total_Pa:.1f} Pa",
        ),
    ]
    re_curve = np.geomspace(*FRICTION_CURVE_RE, FRICTION_CURVE_POINTS)
    f_curve, _ = darcy_friction_factor(re_curve, eps)
    overlay = ProfileOverlay(
        "v10_friction_factor",
        re_curve,
        f_curve,
        None,
        "Re",
        "Darcy f",
        "V10 — Darcy friction factor across the regime switches",
    )
    return checks, [overlay]


# ------------------------------------------------------------------------------------------ suite
ProgressFn = Callable[[str], None]


def run_verification_suite(
    *,
    quick: bool = False,
    case: RadthermCase | None = None,
    progress: ProgressFn | None = None,
) -> VerificationSuiteResult:
    """Run V1–V10 on the reference case (or ``case``) and collect records, studies and figures.

    Args:
        quick: Use :meth:`SuiteSettings.quick` (same thresholds, coarser studies).
        case: Case to verify; default the ``pwr_reference`` preset with the sine profile.
        progress: Optional callback receiving the name of each check as it starts.
    """
    settings = SuiteSettings.quick() if quick else SuiteSettings()
    base = case if case is not None else _reference()
    say = progress or (lambda _msg: None)

    say("steady reference")
    res = solve_steady(base)
    checks: list[CheckResult] = []
    studies: list[RefinementStudy] = []
    overlays: list[ProfileOverlay] = []
    series: list[TimeSeries] = []

    say("V1, V2")
    c, o = check_v1_v2_radial(res)
    checks += c
    overlays += o
    say("V3")
    c, o = check_v3_coolant(res)
    checks += c
    overlays += o
    say("V4")
    checks += check_v4_energy_balance(res)
    say("V5")
    checks += check_v5_transient_energy(base, settings.v5_end_s)
    say("V6")
    c, s = check_v6_mesh_refinement(res, settings)
    checks += c
    studies += s
    say("V7")
    c, s = check_v7_time_refinement(base, settings)
    checks += c
    studies += s
    say("V8")
    c, ts = check_v8_transient_to_steady(base, settings.v8_end_s)
    checks += c
    series += ts
    say("V9")
    checks += check_v9_limits(res)
    say("V10")
    c, o = check_v10_hydraulics(res)
    checks += c
    overlays += o
    return VerificationSuiteResult(tuple(checks), tuple(studies), tuple(overlays), tuple(series))
