# Phase 03 — Steady Radial Conduction (Fuel + Gap + Cladding)

**Status:** EXECUTE (plan approved 2026-12-07 with default answers to Q1–Q5)
**Branch (on GO):** `phase/03-radial-conduction`
**Owner (review):** Geleta S. Jarso (physics) · Mulisa T. Chali (solver, verification) ·
Siyam S. Buzuneh (artifact figure)
**Date:** 2026-12-07

---

## 1. Objective

Solve equations 3–5 at steady state for axial slices, given the local volumetric heat rate
q''', bulk coolant temperature T_b and convective coefficient h. Use a conservative
finite-volume discretization in cylindrical coordinates, assembled as a sparse system. The solver
is **vectorized over slices** (block-diagonal system, one sparse solve), so Phase 05 can solve all
N_z slices in one call. Verify V1, V2, the gap ΔT, the V9 limiting cases and mesh convergence.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/solver/spatial_grid.py` | implement `RadialGrid` (nodes, faces, control volumes) + `build_radial_grid(geometry, numerics)` |
| `src/radtherm/physics/fuel_conduction.py` | implement fuel face conductances and node source volumes (eq. 3) |
| `src/radtherm/physics/cladding_conduction.py` | implement cladding face conductances (eq. 5) |
| `src/radtherm/physics/gap_heat_transfer.py` | implement gap conductance per unit length, gap heat flow and ΔT (eq. 4) |
| `src/radtherm/solver/assembly.py` | implement sparse (CSR) assembly of the block-diagonal radial system |
| `src/radtherm/solver/radial.py` **(new, see Q3)** | `solve_radial_steady(...) -> RadialSolution` |
| `src/radtherm/validation/analytical.py` | analytical slice solution (fuel parabola, clad log, gap, film) |
| `scripts/phase03_radial_profile.py` **(new)** | writes the figure and mesh-convergence table to `artifacts/phase-03/` |
| `tests/unit/solver/test_spatial_grid.py`, `test_radial.py`, `tests/unit/physics/test_gap.py`, `tests/verification/test_v1_v2_radial.py`, `test_v9_radial_limits.py` | tests (§5) |
| `docs/theory.md` §3 | radial conduction: equations, discretization, assumptions |
| `CHANGELOG.md`, `docs/PROGRESS.md` | update |

Layering: physics → config; solver → physics, config, domain; validation → config; the script
may use matplotlib (scripts are outside `src/`).

---

## 3. Equations and discretization

### 3.1 Continuous model per slice (steady, per unit axial length)

- Fuel (eq. 3): (1/r) d/dr (k_f r dT/dr) + q''' = 0, with dT/dr = 0 at r = 0.
- Gap (eq. 4): q' = 2π R_f h_gap (T_fs − T_ci). No heat capacity.
- Cladding (eq. 5): (1/r) d/dr (k_c r dT/dr) = 0.
- Outer wall (Robin, eq. 6): −k_c dT/dr |_{r_co} = h (T_co − T_b).

Axial conduction in the solids is neglected ("1.5D" model; documented in `theory.md`).

**Analytical solution** (for V1, V2; q' = π R_f² q'''):

    T_co = T_b + q' / (2π r_co h)
    T_ci = T_co + q' ln(r_co/r_ci) / (2π k_c)
    T_fs = T_ci + q' / (2π R_f h_gap)
    T(r) = T_fs + q''' R_f² / (4 k_f) · (1 − r²/R_f²)          (fuel)
    T(r) = T_ci − q' ln(r/r_ci) / (2π k_c)                     (cladding)

### 3.2 Grid (vertex-centred finite volume)

- Fuel: N_f nodes uniformly spaced from r = 0 to r = R_f (both ends are nodes). Control volumes
  are bounded by face radii at the midpoints, with half cells at r = 0 and r = R_f.
- Cladding: N_c nodes uniformly spaced from r_ci to r_co (half cells at both ends).
- Per unit length, a node's volume is π(r₊² − r₋²) and a face area is 2π r_face. The control
  volumes tile the pellet and the cladding exactly.

**Symmetry at r = 0:** the first control volume [0, Δr/2] has zero face area at r = 0, so the
symmetry condition is satisfied exactly, with no L'Hôpital special case.

### 3.3 Discrete balance (per unit length, W/m)

For node i with neighbours across faces of conductance G = 2π r_face k / Δr:

    Σ_faces G (T_i − T_nb) + [boundary terms] = q'''_i V_i

- Fuel surface node ↔ clad inner node: G_gap = 2π R_f h_gap (eq. 4).
- Clad outer node: G_conv = 2π r_co h, with right-hand side G_conv T_b (Robin condition).
- Source only in fuel nodes: Σ V_i = π R_f², so the discrete source is exactly q'.

This gives a symmetric positive-definite, tridiagonal system of N_f + N_c unknowns per slice. For
n slices it is block diagonal, assembled as one CSR matrix (`scipy.sparse`) and solved with
`scipy.sparse.linalg.spsolve`. The inputs q''', h and T_b are arrays of length n (scalars are
broadcast). The fuel conductivity, clad conductivity and h_gap are constant (config).

**Accuracy (known in advance, and checked by the tests):**
- Fuel with uniform q''': the scheme reproduces the parabola **exactly** (the face gradient of a
  quadratic is exact at the midpoint radius, and the source integrals are exact). The V1 error is
  therefore at round-off level relative to the computed T_fs.
- Cladding: 2nd order, ΔT_clad error ∝ Δr². At N_c = 8 it is ≈ 1e-4 relative, far below 0.5 %.
- Global conservation is exact: wall heat flow = q' to round-off.

### 3.4 API

```python
RadialGrid(r_fuel_m, r_clad_m, fuel_faces_m, clad_faces_m, ...)         # frozen dataclass
build_radial_grid(geometry, numerics) -> RadialGrid
fuel_face_conductances(grid, k_fuel) / cladding_face_conductances(grid, k_clad)   # W/(m·K)
gap_conductance_per_length(fuel_radius_m, h_gap) -> float                         # W/(m·K)
gap_temperature_drop(q_lin_W_m, fuel_radius_m, h_gap) -> float                    # K
assemble_radial_steady(grid, materials, q3, h, T_b) -> (csr_matrix, rhs)
solve_radial_steady(grid, materials, q3_W_m3, h_W_m2K, T_bulk_K) -> RadialSolution
  # RadialSolution: T_fuel_K (n, N_f), T_clad_K (n, N_c), T_wall_K (n,),
  #                 wall_heat_flux_W_m2 (n,), linear_power_W_m (n,)
```

---

## 4. Default numbers (illustrative slice, axial-average power)

q' = 17.8 kW/m, T_b = 565.15 K. h = 34 472 W/(m²·K) is a Dittus–Boelter estimate at reference
conditions (Re = 4.47 × 10⁵, Pr = 0.884). It is used **only** for the Phase 03 figure; Phase 04
computes h properly. Analytical drops: film 17.30 K, cladding 21.30 K, gap 121.34 K,
fuel 472.16 K, so T_centre = 1197.3 K (924.1 °C).

---

## 5. Test plan

| ID / test | Proves | Pass threshold |
|---|---|---|
| `test_grid_volumes_tile` | Σ fuel volumes = πR_f², Σ clad volumes = π(r_co² − r_ci²); nodes at 0, R_f, r_ci, r_co | rel < 1e-14 |
| `test_grid_from_numerics` | node counts follow `Numerics` | exact |
| **V1** `test_fuel_profile_vs_analytical` | default mesh: max\|T_num − T_ana\| / (T_ana(0) − T_s), with T_s the computed surface temperature | < 0.5 % (expected ~1e-12) |
| V1b `test_full_slice_vs_analytical` | whole slice vs the fully analytical solution (incl. clad, gap, film) | max rel. error in temperature rise above T_b < 0.5 % |
| **V2** `test_clad_profile_vs_analytical` | cladding ΔT and profile vs log solution, default mesh | < 0.5 % of ΔT_clad (expected ~1e-4) |
| `test_gap_temperature_drop` | numerical T_fs − T_ci = q'/(2πR_f h_gap) | rel < 1e-10 |
| `test_energy_conservation` | wall heat flow 2π r_co h(T_co − T_b) = q' | rel < 1e-12 |
| **V9a** `test_zero_power_uniform` | q''' = 0 → all T = T_b | abs < 1e-9 K |
| **V9b** `test_infinite_h` | h = 1e12 → T_w − T_b → 0 (and the film drop matches q'/(2πr_co h)) | T_w − T_b < 1e-5 K |
| **V9c** `test_infinite_gap_conductance` | h_gap = 1e12 → T_fs − T_ci → 0 | < 1e-5 K |
| `test_mesh_convergence_clad` | ΔT_clad error at N_c = 4, 8, 16, 32 | observed order 2 ± 0.1 |
| `test_mesh_convergence_fuel_exact` | fuel error at N_f = 3, 10, 30 stays at round-off | < 1e-10 rel |
| `test_vectorized_matches_single` | n = 50 random slices in one solve = 50 separate solves | abs < 1e-9 K |
| `test_matrix_symmetric_and_sparse` | assembled matrix is symmetric, block-tridiagonal (nnz = 3N − 2 per block) | exact |
| `test_invalid_inputs` | h ≤ 0, q''' < 0, shape mismatch, non-finite → `PhysicsRangeError` | raises |
| `test_performance` (marked `slow`) | 50 slices × 38 nodes, steady solve | < 50 ms (informational, report the time) |

Verification tests go in `tests/verification/` (V1, V2, V9), unit tests in `tests/unit/`.

**Artifacts (`artifacts/phase-03/`):**
- `radial_profile.png`: numerical vs analytical T(r) across fuel, gap and cladding, with regions
  shaded and the film drop annotated. The illustrative h is labelled as such.
- `mesh_convergence.md`: a table of N, error and observed order for cladding and fuel.

---

## 6. Risks / open questions

- **Q1 — Vertex-centred FV with half cells** (nodes at r = 0, R_f, r_ci, r_co). Alternative:
  cell-centred, where the surface temperature must be extrapolated. I recommend vertex-centred:
  T_fs, T_ci and T_co are then solution values, which the gap model, the HUD and the blueprint
  overlays need directly.
- **Q2 — Consequence for V6 (Phase 07):** because the fuel scheme is exact for uniform q''', the
  fuel's *spatial order* is not observable with the spec's model. The observed order ≈ 2 will
  be demonstrated on the cladding (log profile) and, in Phase 07, on transient fuel profiles.
  The V6 table will explain this rather than report a meaningless ratio of round-off errors. OK?
- **Q3 — New file `solver/radial.py`** for the slice solver, so `solver/steady.py` stays for the
  Picard coupling (Phase 05). Alternatively it could go into `steady.py`. I recommend `radial.py`.
- **Q4 — Physics vs solver split:** physics modules provide the *coefficients* (face
  conductances, gap conductance, analytical relations); `solver/assembly.py` builds the matrix.
  This keeps the equations owned by Geleta separate from the linear algebra owned by Mulisa.
- **Q5 — Illustrative h** in the Phase 03 figure (Dittus–Boelter estimate, 34.5 kW/(m²·K)) before
  the Phase 04 correlation code exists. It is clearly labelled and only used for the artifact.
- **Note:** T_centre ≈ 1197 K at average power implies roughly 1650–1750 K at the axial peak (sine,
  ×π/2). This is plausible for UO₂ with constant k = 3 W/(m·K). Constant k is the spec's model
  (temperature-dependent k is not in scope).
