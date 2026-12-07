# Phase 02 — Heat Generation

**Status:** ✅ APPROVED 2026-12-07 — merged to `main`, tag `phase-02` (plan approved 2026-12-07 with default answers to Q1–Q4)
**Branch (on GO):** `phase/02-heat-generation`
**Owner (review):** Geleta S. Jarso (physics) · Mulisa T. Chali (tests / numerics)
**Date:** 2026-12-07

---

## 1. Objective

Implement equations 1–2: the volumetric heat source q'''(z,t) = q'''₀ · F(z) · G(t). This covers
the three axial shapes F(z) (sine, uniform, chopped cosine), the time factor G(t) for every
scenario, and conversions between q'_avg, q'''₀ and total power. Cell-averaged F over axial
cells is computed **exactly** (analytic integral), so the discrete total power equals q'_avg·L to
round-off. Phase 05's energy balance (V4) depends on this.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/physics/heat_generation.py` | **implement** (currently a stub) |
| `tests/unit/physics/test_heat_generation.py` | create |
| `.github/workflows/ci.yml` | add the ≥ 90 % `physics/`+`solver/` coverage gate (promised in Phase 00, D7) |
| `CLAUDE.md`, `CONTRIBUTING.md` | add the coverage-gate command to the TEST step |
| `docs/theory.md` | add the heat-generation section (equations, normalisation, assumptions) |
| `CHANGELOG.md`, `docs/PROGRESS.md` | update |

No new modules. `physics/heat_generation.py` imports `config` (allowed by ADR-0001) and NumPy only.

---

## 3. Equations and design

### 3.1 Axial shape F(z), 0 ≤ z ≤ L, unit average: (1/L)∫₀ᴸ F dz = 1

| Shape | F(z) | Peak F_max |
|---|---|---|
| `uniform` | 1 | 1 |
| `sine` (default, eq. 2) | (π/2) sin(πz/L) | π/2 ≈ 1.5708 |
| `chopped_cosine` | C · cos(π(z − L/2)/L_e), with L_e = L + 2λ and C = πL / (2 L_e sin(πL/(2L_e))) | C |

- λ = `extrapolation_length_m` is added at **each end** (Phase 01 field definition), so L_e = L + 2λ.
- Check: λ = 0 gives L_e = L and C = π/2, so the chopped cosine reduces exactly to the sine shape
  (tested). As λ → ∞, F → 1 (uniform).
- Reference peaks: λ = 0.1 m gives F_max = 1.49435; λ = 0.3 m gives 1.38327.

**Cell averages (for the finite-volume solver).** F̄ᵢ = (1/Δzᵢ)∫ F dz over [z_{i−½}, z_{i+½}], from
the closed-form antiderivative:
- sine: (L/(2Δz)) [cos(πz_a/L) − cos(πz_b/L)]
- chopped cosine: (C L_e/(π Δz)) [sin(π(z_b − L/2)/L_e) − sin(π(z_a − L/2)/L_e)]

so Σ F̄ᵢ Δzᵢ = L exactly (to round-off) on **any** grid, uniform or not. Using point values at
cell centres instead would give an O(Δz²) power error (≈ 3 × 10⁻⁴ relative at N_z = 50 for the
sine), which would show up in V4. Rejected.

### 3.2 Volumetric source and conversions (eq. 1)

q'(z) = π R_f² q'''(z), because heat is generated only in the pellet. With unit-average F:

- q'''₀ = q'_avg / (π R_f²) → reference: **3.37715 × 10⁸ W/m³**
- Q(t) = q'_avg · L · G(t) → reference: **65 148 W** at G = 1
- q'''(z,t) = q'''₀ F(z) G(t); peak q''' = q'''₀ F_max G

Radially uniform q''' in the pellet (no flux depression). Assumption documented in `theory.md`.

### 3.3 Time factor G(t) (all scenarios; vectorised over t)

| Scenario | G(t) |
|---|---|
| `none`, `mass_flow_step`, `inlet_temperature_step` | 1 |
| `power_step` (t_s, f) | 1 for t < t_s; f for t ≥ t_s (right-continuous) |
| `power_ramp` (t₁, t₂, f) | 1 for t ≤ t₁; 1 + (f − 1)(t − t₁)/(t₂ − t₁) for t₁ < t < t₂; f for t ≥ t₂ |

With backward Euler (Phase 06), step n → n+1 uses G(t_{n+1}). So a power step at t_s is
first seen by the step that ends at t ≥ t_s. Negative times raise `PhysicsRangeError`.

### 3.4 Public API (`radtherm.physics.heat_generation`)

```python
axial_shape(z_m, length_m, profile: AxialProfile) -> NDArray          # F(z), eq. 2
axial_shape_cell_average(z_faces_m, length_m, profile) -> NDArray     # F̄ per cell (exact)
axial_peaking_factor(length_m, profile) -> float                      # F_max
power_factor(t_s, scenario: Scenario) -> NDArray | float              # G(t), eq. 1
reference_volumetric_heat_rate_W_m3(q_lin_avg_W_m, fuel_radius_m) -> float  # q'''₀
linear_heat_rate_avg_W_m(q3_ref_W_m3, fuel_radius_m) -> float        # inverse
total_power_W(q_lin_avg_W_m, length_m, g=1.0) -> float
volumetric_heat_rate_W_m3(z_m, t_s, case: RadthermCase) -> NDArray    # q'''(z,t), eq. 1
```

Each docstring gives the equation number, units and validity range. z outside [0, L] (beyond a
round-off tolerance of 1e-12·L) raises `PhysicsRangeError`. Faces must be strictly increasing and
inside [0, L]. All functions are pure.

---

## 4. Test plan (`tests/unit/physics/test_heat_generation.py`)

| Test | Proves | Threshold |
|---|---|---|
| `test_unit_average[shape, λ]` | (1/L)∫F dz = 1 using `scipy.integrate.quad` (sine; uniform; chopped λ = 0.05, 0.1, 0.3, 1.0 m) | \|avg − 1\| < 1e-10 |
| `test_unit_average_property` (hypothesis: L ∈ [0.5, 5] m, λ ∈ [0, 2] m) | same, random inputs | < 1e-10 |
| `test_chopped_reduces_to_sine` | λ = 0 matches sine at 201 points | abs < 1e-12 |
| `test_symmetry` | F(z) = F(L − z) for all shapes | abs < 1e-12 |
| `test_peaking_factor` | sine = π/2; uniform = 1; chopped matches the table above and max of F on a fine grid | rel < 1e-10 |
| `test_cell_average_sum[grid]` | Σ F̄ᵢ Δzᵢ = L on uniform, random non-uniform, and 1-cell grids | rel < 1e-12 |
| `test_cell_average_matches_quad` | each F̄ᵢ equals quad over the cell | rel < 1e-10 |
| `test_cell_average_converges_to_point` | F̄ᵢ → F(zᵢ) with order 2 as Δz halves | observed order 2 ± 0.1 |
| `test_total_power_from_q3` | ∫₀ᴸ q''' π R_f² dz (quad) = q'_avg·L for the reference case | rel < 1e-10 |
| `test_total_power_discrete` | Σ q'''₀ F̄ᵢ π R_f² Δzᵢ = q'_avg·L at N_z = 50 | rel < 1e-10 |
| `test_conversions_roundtrip` (hypothesis) | q'_avg → q'''₀ → q'_avg | rel < 1e-14 |
| `test_reference_values` | q'''₀ = 3.37715 × 10⁸ W/m³, Q = 65 148 W | rel < 1e-6 |
| `test_power_factor_step` | before / at / after t_s; arrays and scalars | exact |
| `test_power_factor_ramp` | t ≤ t₁, midpoint (= (1+f)/2), t₂, after; continuity at t₁ and t₂ | abs < 1e-14 |
| `test_power_factor_other_scenarios` | none / flow step / inlet step → 1 | exact |
| `test_q3_zt` | q'''(z,t) = q'''₀F(z)G(t) for a step scenario | rel < 1e-14 |
| `test_zero_power` | q'_avg = 0 → q''' ≡ 0 (V9 prerequisite) | exact |
| `test_out_of_range` | z < 0, z > L, t < 0, unsorted faces → `PhysicsRangeError` | raises |

Coverage of `physics/` ≥ 90 % is enforced from now on with
`coverage report --include="src/radtherm/physics/*,src/radtherm/solver/*" --fail-under=90`
(run locally after pytest and in CI).

**Artifacts:** none required by the Phase 02 exit criteria (plots come in Phase 08). I will not
add plotting code here.

---

## 5. Risks / open questions

- **Q1 — Extrapolation length convention.** I use λ **per end** (L_e = L + 2λ), matching the
  Phase 01 field definition. Some texts define the chopped-cosine "extrapolated length" directly
  as L_e. Confirm per end.
- **Q2 — Ramp to zero / power after a step down.** G(t) = 0 means **no decay heat**. Decay heat is
  reactor-kinetics territory and out of scope (§2.3), so a "power ramp to 0" is an idealised
  case. I will say so in `theory.md`. In the GUI (Phase 12) the scenario label could say "fission
  power only, no decay heat". OK?
- **Q3 — Radial flux depression ignored.** q''' is uniform across the pellet (the V1 analytical
  solution assumes this). Fine for the educational scope; documented as an assumption.
- **Q4 — Step discontinuity in time.** A right-continuous step plus backward Euler means the
  step-response error is first order in Δt. That's expected for V7 (order ≈ 1).
- **Risk:** none blocking. This is pure analytic code with exact references.

## Report — Phase 02 — Heat Generation — READY FOR REVIEW

Delivered:
- Branch `phase/02-heat-generation` (6 commits on top of `main` = `origin/main` @ `c1858f4`).
- `src/radtherm/physics/heat_generation.py` (equations 1–2):
  - `axial_shape`: F(z) for sine, uniform and chopped cosine (λ per end, L_e = L + 2λ), unit average.
  - `axial_shape_cell_average`: exact finite-volume cell averages from the closed-form integral.
  - `axial_peaking_factor`.
  - `power_factor`: G(t) for all 5 scenarios, scalar or array input.
  - `reference_volumetric_heat_rate_W_m3` / `linear_heat_rate_avg_W_m` (q'''₀ ↔ q'_avg),
    `total_power_W`, `volumetric_heat_rate_W_m3` (q'''(z,t) for a case).
  - Range checks raise `PhysicsRangeError`.
- `tests/unit/physics/test_heat_generation.py` (82 tests).
- CI and the TEST commands now enforce the ≥ 90 % `physics/` + `solver/` coverage gate.
- `docs/theory.md` §2: heat-generation model, normalization, discretization and assumptions
  (no decay heat, no radial flux depression, no gamma heating).

Tests:            230/230 passed (82 new), coverage 99.7 % overall; physics + solver 100 %
                  (heat_generation.py 100 % statements and branches); core gate ✅
Lint / types:     ruff ✅  mypy --strict ✅

Numerical checks:

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| Unit average of F (quad), all shapes incl. λ = 0.05–1.0 m + 50 random (L, λ) | 1 | 1 | ≤ 2.2e-16 (threshold 1e-10) | ✅ |
| Σ F̄ᵢΔzᵢ = L (uniform 50 cells, random 38 cells, 1 cell) | L | L | ≤ 2.2e-16 rel (threshold 1e-12) | ✅ |
| Cell average vs quad, per cell | quad | matches | < 1e-10 rel | ✅ |
| F̄ → F(z_c) convergence order (sine, N = 20/40/80) | 2 | 1.996, 1.999 | ±0.1 | ✅ |
| Chopped cosine λ = 0 vs sine | equal | equal | < 1e-12 | ✅ |
| Peaking factors: sine / λ = 0.1 / λ = 0.3 | π/2 / 1.494355 / 1.383273 | same (and max of F on 10⁵ points) | < 1e-10 rel | ✅ |
| ∫ q''' πR_f² dz (quad), reference | 65 148 W | 65 148 W | 0.0 rel (threshold 1e-10) | ✅ |
| Discrete Σ q'''₀ F̄ᵢ πR_f² Δzᵢ, N_z = 50, all shapes | 65 148 W | 65 148 W | ≤ 1e-10 rel | ✅ |
| q'''₀, reference | 3.377149 × 10⁸ W/m³ | 3.37714909 × 10⁸ | < 1e-6 rel | ✅ |
| G(t) step / ramp at, before and after events | exact values | exact | < 1e-14 | ✅ |
| (info) centre-sampling power error, N_z = 50 (rejected approach) | — | 1.65 × 10⁻⁴ rel | — | info |

Artifacts:        none (no plots in Phase 02; profile plots come in Phase 08)

Known issues:
- None in the delivered code.
- **Repository incident during this phase (outside this session):** a commit "first commit"
  (`c1858f4`, README.md only) was made on `phase/02-heat-generation`. The branch was then renamed
  to `main` (`git branch -M main`, which replaced the old local `main`), and `origin`
  (GitHub) was added and pushed. My Phase 02 commits therefore landed on `main` locally.
  **Repair (local only, nothing pushed, no remote history changed):** recreated
  `phase/02-heat-generation` at the Phase 02 work and reset local `main` to `origin/main`
  (`c1858f4`). The pushed `c1858f4` contains everything up to the Phase 01 merge, the Phase 02
  plan, and the README change. Tags `phase-00` and `phase-01` exist only locally; they are not
  on GitHub.
- The pushed README.md (`c1858f4`) has a UTF-16 line appended (PowerShell 5.1 `>>`), so git and
  GitHub treat it as binary. It is fixed on this branch. GitHub keeps the broken version until
  this phase is merged and pushed.
- Still open from Phase 01: preset values and sources need Geleta/Imran's verification.
- CI: a GitHub remote now exists, and the push of `c1858f4` should have triggered `ci.yml` (Phase 01
  version, without the new gate). I cannot see Actions results here (no `gh` CLI). The new gate
  step is only checked as valid YAML. The same command passes locally.

Deviations from plan:
- Extra commit `fix(docs): repair README.md corrupted by a UTF-16 append` (outside the plan,
  needed because of the incident above).
- The plan estimated the centre-sampling power error at "≈ 3 × 10⁻⁴". The measured value is
  1.65 × 10⁻⁴. The design conclusion is unchanged.
- The core coverage gate command was also added to `README.md` (besides `CLAUDE.md` and
  `CONTRIBUTING.md`).

Reviewers:
- Geleta S. Jarso: `physics/heat_generation.py` (shape formulas, normalization, λ convention),
  `docs/theory.md` §2.
- Mulisa T. Chali: `tests/unit/physics/test_heat_generation.py` (thresholds, convergence test).
- Leul A. Kassahun: `ci.yml` coverage gate.

Next phase:       Phase 03 — Steady Radial Conduction (Fuel + Gap + Cladding)
