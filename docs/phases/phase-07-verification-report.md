# Phase 07 — Verification Suite & Auto Report

**Status:** ✅ APPROVED 2026-12-07, merged and tagged `phase-07` (plan approved 2026-12-07 with default answers to Q1–Q7)
**Branch (on GO):** `phase/07-verification-report`
**Owner (review):** Mulisa T. Chali (verification suite, V6, sensitivity helper, report) ·
Siyam S. Buzuneh (figures, report layout) · Geleta S. Jarso (V1/V2/V9 physics checks) ·
Imran N. Abajebal (V3/V10 checks, ṁ and T_in sweeps) · Leul A. Kassahun (script, architecture
guard)
**Date:** 2026-12-07

---

## 1. Objective

Collect the numerical verification of Phases 03–06 into one reproducible suite, add the missing
check (V6, mesh refinement), and generate `docs/verification_report.md` automatically with tables
and figures.

Exit criteria (master prompt, Phase 7):
- All of V1–V10 are automated in `tests/verification/`.
- `scripts/generate_verification_report.py` produces `docs/verification_report.md` with tables and
  figures: mesh and time-step convergence plots, and analytical overlays.
- A sensitivity study helper varies ṁ, q', h_gap and T_in and plots the response of the peak fuel
  temperature and the peak clad temperature.

Already automated before this phase: V1, V2, V3, V4, V5, V7, V8, V9 and V10. Only V6 is partly
automated: the clad radial order and the coolant axial order exist as single tests, but there is
no V6 study or table. This phase adds no new physics and changes no solver.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/validation/suite.py` | **new**: `CheckResult`, `RefinementStudy`, `ProfileOverlay`, one function per check (V1–V10), `run_verification_suite(*, quick)` |
| `src/radtherm/validation/sensitivity.py` | implement (currently a stub): `SensitivityParameter`, `SensitivityPoint`, `SensitivitySweep`, `sensitivity_sweep`, `sensitivity_study` |
| `src/radtherm/validation/analytical.py` | add `clad_log_profile_K` (eq. for V2 as a profile, not only ΔT) if the overlay needs it |
| `src/radtherm/visualization/verification_figures.py` | **new**: matplotlib figures (Agg). Each function returns a `Figure`; nothing is shown |
| `src/radtherm/io/verification_report.py` | **new**: renders the Markdown report from the suite result (pure text, no matplotlib) |
| `scripts/generate_verification_report.py` | **new**: thin orchestrator: runs the suite and the sensitivity study, saves the figures, writes the report. Exit code 1 if any check fails |
| `docs/verification_report.md` | regenerated (replaces the placeholder) |
| `docs/figures/verification/*.png` | **new**, committed so the report renders on GitHub (see Q3) |
| `tests/verification/test_v6_mesh_refinement.py` | **new** |
| `tests/unit/validation/test_suite.py`, `test_sensitivity.py` | **new** |
| `tests/unit/io/test_verification_report.py` | **new** |
| `tests/unit/visualization/test_verification_figures.py` | **new** |
| `tests/integration/test_generate_verification_report.py` | **new**: runs the script in `--quick` mode into `tmp_path` |
| `tests/unit/test_architecture.py` | add `validation` to the guarded core packages (Q4) |
| `docs/theory.md` | §7: verification method (observed order, Richardson estimate, sensitivity coefficient) |
| `docs/PROGRESS.md`, `CHANGELOG.md` | status, report |

Layering: `validation` (computation) → `visualization` (figures) and `io` (Markdown). The script
joins them. The core still never imports matplotlib.

---

## 3. Design

### 3.1 Check records (single source of truth for tests and report)

```python
@dataclass(frozen=True)
class CheckResult:
    check_id: str  # "V1", "V9b", "V10c", ...
    title: str  # "Fuel radial profile vs analytical parabola"
    criterion: str  # "max rel. error < 0.5 %"
    value: float  # measured quantity (e.g. 3.1e-12)
    threshold: float  # 5e-3
    passed: bool
    detail: str = ""  # mesh, case, note (e.g. "default mesh 30/8/50")
```

Each `check_vN(...)` function runs the same computation as the existing test and returns one or
more `CheckResult`. New tests assert `passed` for every record. The existing V-tests stay as they
are (no test is deleted or weakened). The report table is built from the same records, so the
report can never show a number the tests did not check.

`RefinementStudy(name, quantity, step_sizes, values, errors, orders, expected_order,
order_band)`: observed order `p_i = ln(e_i/e_{i+1}) / ln(h_i/h_{i+1})`. If no exact solution
exists, errors come from successive differences: `p = ln(|f₁−f₂| / |f₂−f₃|) / ln r`. The
Richardson estimate of the error on the finest grid is `|f₂−f₃| / (r^p − 1)`.

`ProfileOverlay(name, x, numerical, analytical, x_label, y_label)` is the data for an analytical
overlay figure.

### 3.2 Checks and thresholds

| ID | What runs | Criterion (master prompt §4) |
|---|---|---|
| V1 | fuel profile, default mesh, vs `T_s + q'''R_f²/(4k_f)(1 − r²/R_f²)` | max rel. error < 0.5 % |
| V2 | clad ΔT vs `q' ln(r_co/r_ci)/(2πk_c)`; also the gap ΔT `q'/(2πR_f h_gap)` | < 0.5 % |
| V3 | coupled steady, sine profile, T_b(z) vs analytical | < 0.5 % |
| V4 | steady global energy balance, reference case | < 0.1 % |
| V5 | transient energy balance, all 4 scenarios, every step | < 1 % |
| V6 | mesh refinement (§3.3) | conduction order ≈ 2, upwind coolant order ≈ 1, in a table |
| V7 | time-step refinement, power step and flow step, Δt = 0.2…0.025 s | order in 0.9–1.1 |
| V8 | constant power, uniform start → steady (100 s); steady start is a fixed point | < 0.1 K |
| V9a/b/c | q''' = 0 → T = T_in; h → ∞ → T_w → T_b; h_gap → ∞ → no gap ΔT | as in Phases 03/05 tests |
| V10a–d | ṁ = ρAu; f_D continuous at the regime switches; transition warning; ΔP terms sum | as in Phase 04 tests |

The thresholds are the master prompt values. Where an earlier test asserts a tighter value (e.g.
V5 at 1e-8), the suite reports the measured value against the master prompt criterion, and the
tighter test stays in place.

### 3.3 V6 — mesh refinement

| Study | Grids | Reference | Expected |
|---|---|---|---|
| Clad radial | N_c = 4, 8, 16, 32 (single slice) | analytical log ΔT | order 2 (assert 1.9–2.1) |
| Fuel radial | N_f = 3, 10, 30, 60 | analytical parabola | **exact to round-off** (error < 1e-10): order not defined (Q1) |
| Coolant axial | N_z = 25, 50, 100, 200 | analytical sine T_b(z) | order 1 (assert 0.9–1.1) |
| Coupled peak fuel T vs N_z | N_z = 25, 50, 100, 200 at N_f/N_c default | successive differences + Richardson | reported; assert monotone convergence only (Q2) |
| Coupled peak fuel T vs N_f | N_f = 10, 20, 40, 80 | successive differences | reported (expected exact: radial error is round-off) |

The table in the report lists grids, errors, observed orders and, for the coupled studies, the
Richardson error estimate at the default mesh.

### 3.4 Sensitivity helper (`validation/sensitivity.py`)

```python
class SensitivityParameter(StrEnum):
    MASS_FLOW = "operating.mass_flow_kg_s"
    LINEAR_HEAT_RATE = "operating.linear_heat_rate_avg_W_m"
    GAP_CONDUCTANCE = "materials.gap.conductance_W_m2K"
    INLET_TEMPERATURE = "operating.inlet_temperature_K"
```

- `sensitivity_sweep(case, parameter, values, *, provider=None) -> SensitivitySweep`. Each value
  is applied with `FrozenModel.replace()` (re-validated), then a steady solve runs.
- `SensitivityPoint(value, peak_fuel_K, peak_clad_K, outlet_K, status, message)`. The status is
  `ok`, `invalid` (ConfigError, e.g. the outlet estimate reaches T_sat) or `out_of_range`
  (PhysicsRangeError). A sweep never crashes on one bad point: the point is recorded and drawn
  as a gap.
- `SensitivitySweep.normalised_coefficient(quantity)`: `(x/ΔT_y) ∂y/∂x` at the nominal value
  (central difference), with `ΔT_y = y − T_in`, so the coefficient is dimensionless. Example:
  +1 % q' → +S % fuel temperature rise.
- `sensitivity_study(case, *, factors=(0.7, …, 1.3), inlet_offsets_K=(−30, …, +30))`:
  - ṁ, q' and h_gap are scaled by the factors;
  - T_in is shifted by the offsets (a factor on a Kelvin value has no meaning).
- The figure is 2×2 panels (one per parameter): peak fuel T and peak clad T against the
  parameter, nominal point marked, invalid points listed in the caption.

Exact checks used as tests (constant properties):
- **h_gap:** the peak fuel T is exactly linear in 1/h_gap. The slope is `q'_peak/(2πR_f)` for the
  peak slice, because the coolant and h do not depend on h_gap. Tolerance 1e-9 relative.
- **T_in:** a shift of T_in shifts all temperatures by the same amount, because h does not change
  with constant properties. Tolerance 1e-9 K.
- **q':** the temperature rises `T − T_in` scale exactly with q'. Tolerance 1e-9 relative.
- **ṁ:** the peak fuel T decreases monotonically with ṁ (no exact closed form, because h ∝ ṁ^0.8).

### 3.5 Figures (`visualization/verification_figures.py`, saved to `docs/figures/verification/`)

| File | Content |
|---|---|
| `v1_fuel_profile.png` | numerical fuel nodes vs parabola; error panel |
| `v2_clad_profile.png` | numerical clad nodes vs log profile, gap jump marked |
| `v3_coolant_profile.png` | T_b(z) cells vs analytical sine solution; error panel |
| `v6_mesh_convergence.png` | log-log error vs Δr / Δz with slope-1 and slope-2 guides |
| `v7_time_convergence.png` | log-log error vs Δt with slope-1 guide |
| `v8_transient_to_steady.png` | max \|T − T_steady\| vs time (semilog) |
| `v10_friction_factor.png` | f_D vs Re across laminar/transition/turbulent, band shaded |
| `sensitivity.png` | 2×2 sensitivity panels |

Matplotlib uses the Agg backend, a fixed figure size and dpi, and `metadata={"Software": None}`,
so regenerating the report produces a minimal diff.

### 3.6 Report generator

`python scripts/generate_verification_report.py [--quick] [--out PATH] [--figures DIR]`
- The default writes `docs/verification_report.md` and `docs/figures/verification/`.
- `--quick` uses coarser studies and a shorter V8, for the integration test (< 20 s).
- The report contains:
  1. a header that says numerical verification, not experimental validation;
  2. the RADTHERM version and generation date;
  3. the summary table (ID, check, criterion, value, pass) with one row per `CheckResult`;
  4. the V6 and V7 refinement tables;
  5. the figures;
  6. the sensitivity tables (values and normalised coefficients) and figure;
  7. the known limitations, each linked to the PROGRESS issue.
- No timings go in the report (they change every run).
- The exit code is 1 if any check fails; the report is still written, with ❌ rows.

---

## 4. Test plan

| Test | Proves | Pass threshold |
|---|---|---|
| `test_v6_clad_radial_order` | clad conduction is 2nd order | every order in 1.9–2.1 |
| `test_v6_fuel_radial_exact` | fuel scheme is exact for uniform q''' | error < 1e-10 on all grids |
| `test_v6_coolant_axial_order` | upwind coolant is 1st order | every order in 0.9–1.1 |
| `test_v6_coupled_monotone` | coupled peak fuel T converges with N_z | successive differences shrink |
| `test_suite_all_checks_pass` (quick) | every V1–V10 record passes | `passed` is true for all |
| `test_suite_covers_all_ids` | V1…V10 all present | set equality |
| `test_check_result_threshold_logic` | pass/fail logic is right at the boundary | exact |
| `test_sensitivity_gap_linear_in_inverse_h` | exact h_gap response | rel. 1e-9 |
| `test_sensitivity_inlet_shift` | exact T_in shift | 1e-9 K |
| `test_sensitivity_power_scaling` | rises scale with q' | rel. 1e-9 |
| `test_sensitivity_mass_flow_monotone` | peak fuel T decreases with ṁ | strict |
| `test_sensitivity_invalid_point_recorded` | a point past T_sat is recorded, not raised | status `invalid` |
| `test_normalised_coefficient` | central difference on a known linear response | rel. 1e-9 |
| `test_report_render_*` | table rows, ❌ for a failed record, figure links, "numerical verification" wording, no "validated" claim | string checks |
| `test_figures_*` | each figure function returns a Figure and saves a PNG | file exists, > 0 bytes |
| `test_generate_report_quick` | the script runs end to end | exit 0, report + 8 PNGs written |
| `test_validation_is_core` (architecture) | `validation` imports no GUI/plotting | no violations |

All quality gates per CLAUDE.md. Artifacts: the committed report and figures, plus a copy of the
full-run console summary in `artifacts/phase-07/`.

---

## 5. Risks / open questions

- **Q1 — V6 fuel order.** The master prompt expects order ≈ 2 for conduction. The fuel scheme
  reproduces the parabola **exactly** (round-off, about 1e-12), because the solution is quadratic
  in r and the vertex-centred volumes integrate it exactly. No order can be measured from zero
  error. I propose to report "exact (error < 1e-10)" for the fuel, and to use the clad (order 2)
  as the conduction-order evidence. OK?
- **Q2 — Coupled mesh study.** The coupled peak fuel T has no analytical solution. I propose to
  report its successive differences, observed order and Richardson error estimate at the default
  mesh, and to assert only monotone convergence. Its order is expected near 1, because the solid
  slices see the upwind cell T_b. I will not invent a threshold for it.
- **Q3 — Committed figures.** I propose to commit the PNGs under `docs/figures/verification/`
  (about 8 files, roughly 50–100 kB each), so the report renders on GitHub and in the future user
  manual. The alternative is to git-ignore them like `artifacts/`, which leaves the report with
  broken images.
- **Q4 — Guard `validation` as core.** I propose to add `validation` to the architecture test's
  core list (no Qt, PyVista or matplotlib), because the GUI will call it through `services/` in
  Phase 12. It already satisfies the rule.
- **Q5 — Sensitivity ranges.**
  - The defaults are ±30 % for ṁ, q' and h_gap, and ±30 K for T_in.
  - Low ṁ or high T_in can reach T_sat. These points are recorded as invalid, not dropped
    silently.
  - Both the ranges and the steps are arguments.
- **Q6 — Duplicate checks.** The suite re-runs what the existing V-tests check. I propose to keep
  the existing tests unchanged (CLAUDE.md: never delete a test) and add suite-level tests. The cost
  is some test time (estimate +20–40 s). The alternative is to refactor the existing tests to call
  the suite functions. That is less code, but it touches approved tests.
- **Q7 — No CLI command this phase.** The exit criteria name a script. A `radtherm verify` command
  or a service method can come with the GUI (Phase 12). OK to leave it out?
- **Risk — report runtime.** The full run includes V7 down to Δt = 0.025 s and the V8 100 s
  transient. I estimate 30–90 s. That is acceptable for a script, and the tests use `--quick`.
- **Risk — threshold surprises.** If a V6 order or a sensitivity identity misses its band, I
  report it with the measured numbers. I will not change the threshold (Hard Rule 3).
