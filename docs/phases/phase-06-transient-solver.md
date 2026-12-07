# Phase 06 — Transient Solver

**Status:** ✅ APPROVED 2026-12-07, merged and tagged `phase-06` (plan approved 2026-12-07 with default answers to Q1–Q7)
**Branch (on GO):** `phase/06-transient-solver`
**Owner (review):** Mulisa T. Chali (solver, verification) · Imran N. Abajebal
(`physics/boundary_conditions.py`) · Leul A. Kassahun (service, CLI, export, progress/cancel API)
· Siyam S. Buzuneh (figures, theory §6)
**Date:** 2026-12-07

---

## 1. Objective

Add fully implicit (backward Euler) time integration of the whole channel: fuel, gap, cladding
and coolant (eqs. 3, 4, 5, 7).

Exit criteria (master prompt, Phase 6):
- `TransientSolver` (backward Euler) handles all four scenarios.
- The initial condition is the converged steady state.
- A progress callback and a cancellation hook are provided (the GUI needs them later).
- V5, V7 and V8 pass.
- The runtime target is met: a 100 s transient at Δt = 0.1 s runs in < 30 s.
- Time-history plots (centreline T, max clad T, T_out) are saved to the artifacts.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/physics/boundary_conditions.py` **(new)** | Time-dependent boundary conditions per scenario: `mass_flow_kg_s(t, case)`, `inlet_temperature_K(t, case)` (right-continuous steps, like G(t)) |
| `src/radtherm/solver/assembly.py` | `assemble_coupled_transient(...)`: one sparse backward-Euler system for all slices (solids + coolant) |
| `src/radtherm/solver/time_integrator.py` | `TimeGrid` (step times; events and the end time land on step boundaries), `BackwardEulerStepper` (reuses the LU factorization while the matrix does not change) |
| `src/radtherm/solver/transient.py` | `TransientSolver` / `solve_transient`: steady initial condition, time loop, lagged properties, snapshots, per-step energy balance, progress and cancel hooks |
| `src/radtherm/domain/results.py` | New `TransientResult` fields (Q5) |
| `src/radtherm/validation/conservation.py` | `transient_energy_balance(result)` (V5), recomputed independently from stored snapshots |
| `src/radtherm/io/export.py`, `services/simulation_service.py`, `cli.py` | Transient CSV/JSON export, `run_transient`, `radtherm run --mode transient` (Q6) |
| `scripts/phase06_transient_histories.py` | Artifacts (§5) |
| Tests | `tests/unit/physics/test_boundary_conditions.py`, `tests/unit/solver/test_time_integrator.py`, `test_transient_assembly.py`, `test_transient.py`, `tests/unit/io/test_export_transient.py`, `tests/integration/test_cli_transient.py`, `tests/verification/test_v5_transient_energy.py`, `test_v7_time_order.py`, `test_v8_transient_to_steady.py` |
| `docs/theory.md` §6, `CHANGELOG.md`, `docs/PROGRESS.md` | update |

---

## 3. Equations and design (SI)

### 3.1 Discrete equations (backward Euler, Δt = t^{n+1} − t^n)

Unknowns per axial slice i, in order: N_f fuel nodes, then N_c cladding nodes, then the coolant
cell T_b,i. That gives N_z (N_f + N_c + 1) unknowns: 1 950 at the default mesh.

- **Solids** (vertex-centred FV of eqs. 3 and 5, as in Phase 03, with lumped node capacities):

      ρc V_j (T_j^{n+1} − T_j^n)/Δt + Σ G (T_j^{n+1} − T_nb^{n+1})
          + [outer node] G_conv,i (T_co^{n+1} − T_b,i^{n+1}) = q'''_i(t^{n+1}) V_j [fuel nodes]

  V_j is the control volume per unit length. The gap is a pure conductance with no capacity.
- **Coolant** (eq. 7, the same upwind donor-cell FV as Phase 05):

      ρ A c_p Δz_i (T_b,i^{n+1} − T_b,i^n)/Δt + ṁ c_p (T_b,i^{n+1} − T_b,i−1^{n+1})
          = G_conv,i Δz_i (T_co,i^{n+1} − T_b,i^{n+1}),     T_b,0 ≡ T_in(t^{n+1})

  Here G_conv,i = 2π r_co h_i and ρAu = ṁ. At steady state this reduces **exactly** to the Phase 05
  equations, so the steady solution is a fixed point of the time stepping (the basis of V8).
- **Matrix:** one sparse, block-banded, non-symmetric matrix (the coolant upwind link), solved with
  `scipy.sparse.linalg.splu`. The LU is reused while ṁ, h, the properties and Δt are unchanged,
  which is the usual case with constant properties. Otherwise the matrix is refactorized.
- **Lagging (master prompt §3):**
  - Properties (ρ, c_p, k, μ → h) are evaluated at T_b^n.
  - Boundary values (ṁ, T_in, G) are evaluated at t^{n+1}.

### 3.2 Scenarios (time functions, right-continuous at the event time like G(t))

| Scenario | G(t) | ṁ(t) | T_in(t) |
|---|---|---|---|
| none | 1 | ṁ₀ | T_in,0 |
| power_step (t_s, f) | 1 → f at t_s | ṁ₀ | T_in,0 |
| power_ramp (t₁, t₂, f) | linear from 1 to f | ṁ₀ | T_in,0 |
| mass_flow_step (t_s, f) | 1 | ṁ₀ → f ṁ₀ | T_in,0 |
| inlet_temperature_step (t_s, T) | 1 | ṁ₀ | T_in,0 → T |

**Initial condition (Q1):** the converged steady state at nominal conditions, i.e. the state
before any event (`SteadySolver` on the case with `scenario = none`). An event at t = 0 therefore
acts from the first step.

### 3.3 Time grid (Q2)

- The grid is uniform in Δt, but scenario event times (and the ramp start/end) and `end_time_s`
  are inserted as step boundaries. A step that ends at an event shrinks to land on it.
- Steps shorter than 10⁻⁹ s are merged into their neighbour.
- Snapshots are stored at t = 0, at every multiple of `output_interval_s` (taken at the first step
  boundary on or after it), and at the end.
- Running maxima (fuel, clad, wall, T_out) are tracked at **every step**, not only at snapshots.

### 3.4 Energy balance (V5, eq. 12)

Per step: Q_gen(t^{n+1}) = ṁ c_p (T_out − T_in) + dU/dt, with

    dU/dt = Σ_nodes ρc V Δz (T^{n+1} − T^n)/Δt + Σ_cells ρ A c_p Δz (T_b^{n+1} − T_b^n)/Δt

Summing all the discrete equations makes the conduction and convection links cancel, so this
balance is **exact up to round-off** (not just < 1 %). The relative error is computed at every step
(denominator Q_gen; the steady zero-power rule applies). The result stores the per-snapshot value
and the maximum over all steps. `validation.conservation.transient_energy_balance` recomputes it
independently from snapshots stored every step.

### 3.5 Saturation and safety rails

- T_b ≥ T_sat at any step → `PhysicsRangeError` naming the time (the single-phase model is no
  longer valid).
- T_w ≥ T_sat → one result warning with the first time and the maximum (the reference case already
  does this at steady state, see Phase 05).
- ṁ(t) stays ≥ the configured minimum (enforced by the config, `min_flow_factor`).

### 3.6 Progress and cancellation (Q3)

```python
TransientSolver(provider=None).solve(
    case, *, initial_state=None, run_id=None,
    progress: Callable[[TransientProgress], None] | None = None,   # step, n_steps, time_s, fraction
    cancel: Callable[[], bool] | None = None,                       # polled once per step
) -> TransientResult
```

- `progress` is called after every step. It is cheap, and the GUI will throttle it.
- If `cancel()` returns True, the solver stops at the end of the current step and returns a
  **partial** `TransientResult` with `completed=False`, holding the snapshots so far plus the
  current state. The alternative would be a new exception class (Q3).
- `initial_state: FieldState | None` overrides the steady initial condition. V8 uses it, and so can
  restarts.

### 3.7 Expected scales (reference case)

The fuel thermal time constant is about ρc πR_f² · R'_th ≈ 164 J/(m·K) × 0.033 K·m/W ≈ 5.4 s.
The coolant transit time is L/u ≈ 0.78 s. With Δt = 0.1 s backward Euler is stable for any Δt and
damps both; it is first order in time.

Cost: 1 000 steps × (hydraulics ≈ 0.4 ms + assembly + one LU solve on 1 950 unknowns ≈ 1–2 ms)
gives an estimated 2–5 s. The target is < 30 s.

---

## 4. Test plan

| Test | Proves | Threshold |
|---|---|---|
| **V5** `test_v5_energy_balance_every_step` (all four scenarios) | Per-step balance, both from the solver and recomputed from snapshots | < 1 % (expect ≤ 1e-10) |
| **V7** `test_v7_time_order` | Power step at t = 0 (and a mass-flow step): T_centre_max and T_out at t = 5 s for Δt = 0.4/0.2/0.1/0.05 s; order from the ratios of successive differences | 0.9–1.1 |
| **V8** `test_v8_constant_power_to_steady` | `none` scenario from a uniform T_in initial state, 100 s → steady solution; and from the steady IC it stays put | < 0.1 K / < 1e-8 K |
| `test_transient_assembly_*` | Row sums: a zero source with uniform T gives a uniform T; the matrix reduces to the steady operator as Δt → ∞; shapes | < 1e-12 |
| `test_time_grid` | Events and the end land on boundaries; no tiny steps; snapshot times; Δt ≥ end → one step | exact |
| `test_boundary_conditions` | ṁ(t), T_in(t), G(t) per scenario, right-continuous | exact |
| `test_scenario_directions` | Power step ↑ → T rises monotonically toward the new steady state; flow step ↓ → T_out ↑; inlet step ↑ → T_out ↑ after about one transit time | qualitative + final state within 0.1 K of the steady state at the new conditions |
| `test_lu_reuse` | Constant properties and flow: factorized once; a flow step refactorizes | counts |
| `test_progress_and_cancel` | Callback count = steps, fraction → 1; cancel after k steps → `completed=False`, partial snapshots consistent | as stated |
| `test_saturation_during_transient` | A large power step drives T_b ≥ T_sat → `PhysicsRangeError` with the time | raises |
| `test_nonlinear_provider_transient` | The T-dependent test provider runs (properties lagged) and the V5 balance holds with the lagged coefficients | < 1e-8 |
| `test_transient_runtime` | 100 s at Δt = 0.1 s, default mesh | < 30 s |
| `test_export_transient`, `test_cli_transient` | History CSV + JSON summary; `--mode transient` exit 0; a bad case exits 1 | as stated |

Coverage: physics and solver ≥ 90 % (gate), ≥ 80 % overall.

---

## 5. Artifacts

`scripts/phase06_transient_histories.py` → `artifacts/phase-06/`:
- one figure per scenario, `history_<scenario>.png`, using the presets / small scenario variants of
  the reference case: max centreline T, max clad T and T_out against time;
- `time_order.md`: the V7 table;
- `transient_summary.md`: the runtime, the maximum energy-balance error per scenario and the final
  vs steady-state values.

---

## 6. Risks / open questions

- **Q1 — Initial condition.** I propose the steady state at nominal conditions (scenario ignored),
  with events at t = 0 acting from the first step. The alternative is a steady state at t = 0⁺,
  which would make a step at t = 0 invisible.
- **Q2 — Event alignment.** I propose to insert event times into the step grid, so steps land
  exactly on events (a few shorter steps). The alternative is a strict uniform Δt, where an event
  takes effect at the first step after it (up to one Δt late).
- **Q3 — Cancellation semantics.** I propose to return a partial result (`completed=False`) so the
  GUI can show what was computed. The alternative is a new `CancelledError(RadthermError)`. That
  would extend the error hierarchy that CLAUDE.md fixes, so it needs your OK.
- **Q4 — LU reuse.** I propose `splu` with a cached factorization (refactorized when Δt, ṁ, h or a
  property changes). The plain `spsolve` named in the spec is slower but also fine for the target.
  This is only a performance choice; the results are identical.
- **Q5 — New `TransientResult` fields:**
  - `inlet_temperature_K (N_t,)`;
  - `heat_transfer_coefficient_W_m2K (N_t, N_z)`;
  - `convected_power_W (N_t,)` and `stored_power_W (N_t,)`;
  - `completed: bool`;
  - `max_energy_balance_rel_error`;
  - `warnings`.
  `ResultSummary` for transients holds:
  - the maxima over **all steps** (fuel, clad);
  - Q_gen, ṁ and Re at the **final** time;
  - T_in and T_out at the final time;
  - the maximum energy-balance error over all steps.
  OK?
- **Q6 — CLI and export in this phase.** The Phase 6 exit criteria do not require them, but the
  Phase 05 CLI says "transient arrives in Phase 06". I propose to add them:
  - `transient_history.csv` (t, G, ṁ, T_in, T_out, max fuel/clad/wall T, energy error);
  - `transient_axial_<k>.csv` snapshots (optional `--snapshots`);
  - `transient_summary.json`.
  Without `--snapshots` there is no large field dump.
- **Q7 — Coolant heat capacity.** The ρ A c_p storage term uses the lagged ρ, c_p. With constant
  properties it is exact.
- **Risk — runtime on slow CI runners.** I expect 2–5 s locally against a 30 s limit. The runtime
  test asserts the spec's 30 s.
- **Risk — V7 with steps.** A discontinuous forcing at t = 0 keeps BE first order. I use smooth
  quantities (T at t = 5 s) and aligned events, so the observed order should be clean. If the
  order lies outside 0.9–1.1, I report it rather than adjust the threshold.
