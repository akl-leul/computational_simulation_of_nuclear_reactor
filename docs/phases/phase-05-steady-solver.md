# Phase 05 — Coolant Energy & Coupled Steady-State Solver

**Status:** ✅ APPROVED 2026-12-07, merged and tagged `phase-05` (plan approved 2026-12-07 with default answers to Q1–Q8)
**Branch (on GO):** `phase/05-steady-solver`
**Owner (review):** Mulisa T. Chali (solver, validation, verification) · Imran N. Abajebal
(`physics/coolant_energy.py`) · Leul A. Kassahun (CLI, services, export) · Siyam S. Buzuneh (figure,
theory §5)
**Date:** 2026-12-07

---

## 1. Objective

Implement equation 7 (steady form) and the Picard coupling of all axial slices: radial solids
(Phase 03) ↔ hydraulics / h(z) (Phase 04) ↔ 1D upwind coolant march.

Exit criteria (master prompt, Phase 5):
- `SteadySolver` returns a full `SteadyResult` with:
  - fields: T_fuel(r,z), T_clad(r,z), T_b(z), T_w(z), h(z), q''(z), Re, and the ΔP terms;
  - summary metrics: max and average fuel T, max clad T, T_in and T_out, Q_gen, ṁ, Re, ΔP and the
    energy-balance error.
- V3 and V4 pass.
- A convergence history is recorded.
- Runtime is under 1 s at the default mesh.
- `radtherm run --mode steady` (CLI) writes CSV and JSON files.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/physics/coolant_energy.py` | Steady upwind coolant march (eq. 7): face and cell T_b from the per-cell wall heat |
| `src/radtherm/solver/spatial_grid.py` | Add `build_mesh(case) -> Mesh` (uniform axial cells plus the radial grid) |
| `src/radtherm/solver/convergence.py` | `ConvergenceMonitor` (tolerance, max_iter, residual history, `ConvergenceError` diagnostics) and `relax()` |
| `src/radtherm/solver/coupling.py` | One Picard step: hydraulics(T_b) → radial solves of all slices → wall heat → coolant march |
| `src/radtherm/solver/steady.py` | `SteadySolver` (stateless; property provider injected) and `solve_steady(case, ...)`; builds `SteadyResult` and `ResultSummary` |
| `src/radtherm/domain/results.py` | New `SteadyResult` fields (Q4) |
| `src/radtherm/validation/analytical.py` | `coolant_temperature_sine_K(z, ...)` (V3 reference) |
| `src/radtherm/validation/conservation.py` | `steady_energy_balance(result)` (V4) |
| `src/radtherm/io/export.py` | `write_steady_csv(result, out_dir)`, `write_steady_json(result, path)` (pandas / json) |
| `src/radtherm/services/simulation_service.py` | `SimulationService.run_steady(case)`: the facade that the CLI (now) and the GUI (Phase 12) call |
| `src/radtherm/cli.py` | `radtherm run --config X \| --preset NAME --mode steady --out DIR`; `--mode transient` → exit 2 until Phase 06 |
| `scripts/phase05_steady_profiles.py` | Artifacts (§5) |
| Tests | `tests/unit/physics/test_coolant_energy.py`, `tests/unit/solver/test_convergence.py`, `test_coupling.py`, `test_steady.py`, `tests/unit/io/test_export.py`, `tests/integration/test_cli_steady.py`, `tests/verification/test_v3_coolant.py`, `test_v4_energy_balance.py`, `test_v9_coupled_limits.py` |
| `docs/theory.md` §5, `CHANGELOG.md`, `docs/PROGRESS.md` | update |

---

## 3. Equations and design (SI)

### 3.1 Coolant energy (eq. 7, steady): first-order upwind finite volume

Steady and with flow in +z, eq. 7 becomes ṁ c_p dT_b/dz = h P_w (T_w − T_b) = q'_wall(z).
Integrating over cell i (faces z_i, z_{i+1}):

    ṁ c_p,i (T_{i+½} − T_{i−½}) = Q_i,   Q_i = q'_wall,i Δz_i = h_i P_w (T_w,i − T_b,i) Δz_i

- **Upwind (donor-cell):** the cell value carries the outlet face value, T_b,i = T_{i+½}, with
  T_{½} = T_in. The scheme is explicit in z, with no linear solve.
- **Q_i:** the wall heat flow of slice i, computed from the radial solution
  (G_conv (T_co − T_b) Δz). This keeps the coupling genuine and ready for transients (Q2).
- **c_p,i:** evaluated at the previous iterate's cell T_b, so it is lagged in Picard (Q3).
- **Bounds:** T_b ≥ T_sat(P) anywhere raises `PhysicsRangeError` (boiling is outside the model).
  T_w ≥ T_sat adds a result warning (Q5).
- **Accuracy:** in steady state the wall heat of a slice equals its exact cell-integrated
  generation to round-off (Phase 03 conservation). So the **face** temperatures equal the
  analytical solution to round-off. The **cell** values (= the outlet face of each cell) lag the
  cell centre by half a cell: first order in Δz. That is about 0.62 K at the power peak with
  N_z = 50, or 1.6 % of the 39.5 K coolant rise (V3 metric: Q1).

### 3.2 Picard coupling (master prompt §3)

```
T_b⁰ = march of the generated heat (exact for constant c_p)   # initial guess
repeat k = 1..max_iter:
    hyd   = channel_hydraulics(case, T_b^{k−1}, z_faces, provider)     # ρ, c_p, μ, k, h, f, ΔP
    rad   = solve_radial_steady(grid, materials, q'''_cells, hyd.h, T_b^{k−1})  # all slices, one solve
    T_b*  = coolant_march(T_in, ṁ, hyd.c_p, rad.wall_heat · Δz)
    T_b^k = T_b^{k−1} + ω (T_b* − T_b^{k−1})                                  # under-relaxation
    r_k   = max |ΔT| over fuel, clad, wall and bulk temperatures between iterations
    stop when r_k < tol (default 1e-6 K)
```

- **Exit:** after `max_iter` iterations (default 100) without convergence, raise
  `ConvergenceError(iterations, residual, tolerance)`. Its message includes the last residuals.
- **Relaxation:** ω applies only to T_b, the only iterated variable; the solids are solved
  directly (Q8).
- **Iterations needed:** constant properties converge in 2–3 iterations, because h does not depend
  on T_b and the steady wall heat does not depend on h. T-dependent properties (CoolProp, or a
  test provider) need a few more.
- **Final pass:** the result is computed from a last consistent evaluation (hydraulics and radial
  solve at the converged T_b).
- **Logging:**
  - INFO at start and end (iterations, residual, runtime);
  - DEBUG for each iteration's residual;
  - the correlation report once per run at WARNING, through `log_correlation_report`.

### 3.3 Results and summary

`SteadyResult`: the existing fields plus (Q4):
- `T_bulk_faces_K` (N_z + 1) and `linear_heat_rate_W_m` (q'_wall per cell);
- `nusselt`, `prandtl`, `friction_factor`, `regimes`;
- `saturation_temperature_K`, `property_provider` and `warnings`.

`ResultSummary`:
- max T_fuel (the centreline maximum);
- **average T_fuel** (fuel volume-weighted over all control volumes and cells);
- max T_clad (the inner surface maximum);
- T_in and T_out (the outlet face);
- Q_gen (from the exact cell integrals);
- ṁ;
- Re at the inlet, the outlet and on average;
- ΔP_total;
- the energy-balance error |Q_gen − Σ ṁ c_p,i ΔT_i| / Q_gen (with constant c_p this equals
  ṁ c_p (T_out − T_in));
- the correlations and warnings.

`run_id`: passed in, or `utils.logging_setup.current_run_id()`.

### 3.4 CLI and export

- `radtherm run --config case.toml --mode steady --out results/` (or `--preset pwr_reference`):
  1. configure logging (the run ID);
  2. load and validate the case;
  3. call `SimulationService.run_steady`;
  4. write the output files;
  5. print the summary in °C, converting at the boundary.
  Exit codes: 0 = OK; 1 = `RadthermError` (a friendly message; the traceback goes to the log);
  2 = transient mode (not implemented until Phase 06).
- Output files:
  - `steady_axial.csv`: per cell z, T_b, T_w, T_ci, T_fs, T_centre, h, q'', q', u, Re, Pr, Nu, f,
    regime, plus p at the cell's lower face. The face table goes in `steady_faces.csv`.
  - `steady_fuel.csv` and `steady_clad.csv`: long format (z, r, T).
  - `steady_summary.json`: the summary, the pressure-drop terms, the convergence history, the case
    as a dict, the RADTHERM version, the run ID and the disclaimer.
  Units are SI with unit-suffixed column names. Temperatures are in K in the files (°C only on
  screen).

### 3.5 Reference expectations (pwr_reference, constant properties)

- Q_gen = 65 148 W. T_out = T_in + Q/(ṁ c_p) = 565.15 + 39.4836 = 604.6336 K (331.48 °C).
- Uniform h = 34 472.21 W/(m²·K) and ΔP_total = 75 289.74 Pa (both from Phase 04).

---

## 4. Test plan

| Test | Proves | Threshold |
|---|---|---|
| **V3** `test_v3_coolant_sine` | Upwind face temperatures vs T_b(z) = T_in + q'_avg L (1 − cos πz/L)/(2ṁc_p), error normalized by the coolant rise (Q1) | < 0.5 % (expect ~1e-13) |
| V3b `test_v3_cell_values` (info + bound) | Cell (donor) values vs the analytical value at cell centres: rel. error in K, and in % of the rise | < 0.5 % in K; rise-normalized value reported |
| **V4** `test_v4_energy_balance` (reference + hypothesis over ṁ, q', T_in within valid ranges) | \|Q_gen − ṁc_p(T_out − T_in)\|/Q_gen | < 0.1 % (expect ~1e-14) |
| `test_coolant_axial_order` | Observed order of the cell values for N_z = 25/50/100/200 | 0.9–1.1 |
| `test_v9_coupled_limits` | q'_avg = 0 → all temperatures = T_in; h ×10⁶ (patched provider) → T_w → T_b | < 1e-9 K / < 1e-3 K |
| `test_coolant_march_*` | Uniform heat gives a linear rise; faces exact; `PhysicsRangeError` when T_b ≥ T_sat; invalid inputs | exact / raises |
| `test_convergence_monitor` | History, tolerance, `ConvergenceError` diagnostics, relax() | as stated |
| `test_steady_reference` | Shapes, T_out = 604.6336 K, ΔP = Phase 04 value, h uniform, T_centre > T_fs > T_ci > T_w > T_b, peak fuel T near mid-height | rel < 1e-9 |
| `test_steady_radial_consistency` | Each slice equals a standalone Phase 03 radial solve with the converged T_b and h | < 1e-9 K |
| `test_picard_nonlinear_provider` | A T-dependent test provider (ρ, c_p, μ, k linear in T) converges; ω = 0.5 and ω = 1 give the same answer | < 1e-6 K |
| `test_picard_coolprop_fake` | The steady solve runs end-to-end through `CoolPropProperties` with the fake module (spec: works with both providers) | converges |
| `test_nonconvergence` | max_iter = 1 → `ConvergenceError` with iterations, residual, tolerance | raises |
| `test_wall_saturation_warning` | A modified case with T_w > T_sat → a warning in the result (not an error) | present |
| `test_summary_metrics` | avg fuel T (volume-weighted, checked by hand), Re in/out/avg, energy error, correlations listed | rel < 1e-12 |
| `test_steady_runtime` | Default mesh solve time (median of 3) | < 1 s |
| `test_export_*` | CSV columns, units, row counts; JSON round-trip; unwritable dir → `ExportError` | as stated |
| `test_cli_steady` | `radtherm run --preset pwr_reference --mode steady --out tmp` → exit 0 and files exist; bad config → exit 1 with a message; transient → exit 2 | as stated |

Coverage: physics and solver ≥ 90 % (gate), ≥ 80 % overall.

---

## 5. Artifacts

`scripts/phase05_steady_profiles.py` → `artifacts/phase-05/`:
- `steady_axial_profiles.png`: T_b, T_w, T_ci, T_fs, T_centre vs z (°C), with the analytical T_b
  as a dashed line.
- `convergence_history.png`: the residual against the iteration.
- `steady_summary.md`: the summary table, V3/V4 numbers and the axial order table.

---

## 6. Risks / open questions

- **Q1 — V3 metric.** "< 0.5 %" is ambiguous. Relative to T in kelvin, any reasonable scheme
  passes (0.1 % here). Relative to the 39.5 K rise, the cell values of first-order upwind sit at
  about 1.6 % with N_z = 50. I propose:
  - primary V3 at the cell faces, where the conservative donor-cell value applies, normalized by
    the coolant rise (expected at round-off);
  - V3b reports the cell-value error both in K-relative terms (< 0.5 %, pass) and as % of the
    rise (reported, falling as O(Δz));
  - the first-order behaviour shown by the axial order test (≈ 1, as V6 expects for upwind).
  OK?
- **Q2 — Wall heat source.** I propose to march the coolant with the wall heat from the radial
  solution, h P_w (T_w − T_b) (eq. 7 as written), rather than the generated heat directly. In
  steady state they are equal to round-off; the former is the genuine coupling and carries over
  to Phase 06.
- **Q3 — c_p vs enthalpy.** Eq. 7 is written with c_p. With T-dependent properties I use the cell
  c_p at the previous iterate (a lagged, cellwise ṁ c_p ΔT). An enthalpy march would be more
  accurate for CoolProp but needs h(T, p) in the provider protocol (scope change). The energy
  balance (V4) uses the same Σ ṁ c_p,i ΔT_i, so it is consistent by construction. With constant
  properties it is exact.
- **Q4 — New `SteadyResult` fields** (§3.3). These were allowed by the Phase 01 note. `domain`
  must not import `physics` (to avoid a cycle), so the fields are plain arrays rather than a
  `HydraulicState`.
- **Q5 — Saturation checks.**
  - T_b ≥ T_sat anywhere → `PhysicsRangeError` (error).
  - T_w ≥ T_sat → WARNING in the result: "subcooled boiling possible; single-phase model".
  - The config already rejects cases whose *estimated* outlet reaches T_sat (Phase 01). This is
    the solved-field check.
- **Q6 — CLI output layout and the service.** I propose the files in §3.4 and a thin
  `services/SimulationService` now, so that the CLI and the later GUI share one entry point.
  `--preset NAME` is a convenience alternative to `--config`.
- **Q7 — The runtime test** asserts < 1 s on CI runners (expected ≈ 10–20 ms). It could flake on a
  heavily loaded runner. The threshold is the spec's, so I will not relax it.
- **Q8 — Relaxation and residual.** ω applies to T_b only. The residual is max |ΔT| over all
  temperature fields (fuel, clad, wall, bulk), as the spec states ("max|ΔT| < tol").
- **Axial conduction in the solids is neglected (1.5D)**, as in Phase 03. It will be stated in
  theory §5 and the results disclaimer.
