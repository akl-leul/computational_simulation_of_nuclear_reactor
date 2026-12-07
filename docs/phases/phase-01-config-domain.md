# Phase 01 — Configuration & Domain Model

**Status:** ✅ APPROVED 2026-12-07 — merged to `main`, tag `phase-01` (plan approved 2026-12-07 with default answers to Q1–Q6)
**Branch (on GO):** `phase/01-config-domain`
**Owner (review):** Leul A. Kassahun (config, loader) · Geleta S. Jarso (fuel/clad/gap values) ·
Imran N. Abajebal (coolant values, saturation, roughness) · Mulisa T. Chali (numerics, domain arrays)
**Date:** 2026-12-07

---

## 1. Objective

Provide typed, validated, immutable inputs and result containers. Every simulation case is one
frozen pydantic v2 model (`RadthermCase`) loaded from / saved to TOML. Non-physical input is
rejected with clear messages. Derived subchannel geometry (A, P_w, D_h) comes from computed
properties. Result containers are frozen dataclasses with read-only NumPy arrays. **No solver
or physics model (other than the saturation line needed for validation) is implemented.**

---

## 2. Files to create / modify

### Create / fill
| Path | Content |
|---|---|
| `src/radtherm/config/_base.py` | `FrozenModel` base: `ConfigDict(frozen=True, extra="forbid", validate_default=True)` |
| `src/radtherm/config/geometry.py` | `Geometry` + computed properties |
| `src/radtherm/config/materials.py` | `SolidMaterial`, `GapModel`, `CoolantProperties`, `Materials` |
| `src/radtherm/config/operating.py` | `AxialProfile`, `LocalLosses`, `OperatingConditions` |
| `src/radtherm/config/numerics.py` | `Numerics` (mesh, Picard, time stepping) |
| `src/radtherm/config/scenarios.py` | discriminated union of transient scenarios |
| `src/radtherm/config/case.py` **(new file, not in §5 tree)** | `CaseMetadata`, `RadthermCase` (top-level, cross-field validation) |
| `src/radtherm/config/loader.py` | `load_case`, `save_case`, `list_presets`, `load_preset` |
| `src/radtherm/config/__init__.py` | public re-exports |
| `src/radtherm/config/constants.py` **(new)** | named physical / limit constants (g, minimum mass flow, …) |
| `src/radtherm/physics/saturation.py` **(new, see Q1)** | IAPWS-IF97 region-4 `saturation_temperature_K(pressure_Pa)` |
| `src/radtherm/domain/__init__.py` + `mesh.py`, `fields.py`, `results.py` **(new modules in existing package)** | `Mesh`, `FieldState`, `SteadyResult`, `TransientResult`, `ResultSummary`, `ConvergenceHistory` |
| `configs/presets/pwr_reference.toml` | reference case §2.5 with a source comment on every value |
| `configs/presets/low_flow.toml` | reduced flow (see D9) |
| `configs/presets/high_power.toml` | increased linear power (see D9) |
| `tests/unit/config/…` | see §5 |
| `tests/unit/domain/test_results.py`, `tests/unit/physics/test_saturation.py` | see §5 |

### Modify
- `docs/adr/0001-src-layout-and-layering.md` — note that `config` may import the leaf module
  `physics.saturation` (only if Q1 is answered "yes").
- `tests/unit/test_architecture.py` — add a rule: `physics/saturation.py` imports no other
  `radtherm` module (keeps it a leaf, so there is no import cycle).
- `CHANGELOG.md`, `docs/PROGRESS.md`.

---

## 3. Data model (all SI; key names carry units)

### 3.1 `Geometry`
| Field | Unit | Default (reference) | Validation |
|---|---|---|---|
| `fuel_radius_m` (R_f) | m | 4.096e-3 | > 0 |
| `clad_inner_radius_m` (r_ci) | m | 4.180e-3 | > R_f |
| `clad_outer_radius_m` (r_co) | m | 4.750e-3 | > r_ci |
| `rod_pitch_m` (p) | m | 12.6e-3 | > 2 r_co (rods may not touch) |
| `heated_length_m` (L) | m | 3.66 | > 0 |
| `wall_roughness_m` (ε) | m | 1.5e-6 (see Q5) | ≥ 0, ε/D_h < 0.05 (Colebrook range) |

Computed properties (pydantic `@computed_field`, so they appear in exports):
- `flow_area_m2` A = p² − π r_co²
- `wetted_perimeter_m` P_w = 2π r_co
- `hydraulic_diameter_m` D_h = 4A / P_w
- `relative_roughness` ε / D_h
- `gap_thickness_m` r_ci − R_f, `clad_thickness_m` r_co − r_ci

### 3.2 `Materials`
- `fuel: SolidMaterial` — `conductivity_W_mK` 3.0, `density_kg_m3` 10 400, `specific_heat_J_kgK` 300
- `cladding: SolidMaterial` — 17.0, 6 550, 330
- `gap: GapModel` — `conductance_W_m2K` 5 700 (> 0; "∞" limit handled in Phase 3 tests by a large value)
- `coolant: CoolantProperties` — `model: Literal["constant", "coolprop"]` = "constant";
  `density_kg_m3` 726, `specific_heat_J_kgK` 5 500, `conductivity_W_mK` 0.56,
  `viscosity_Pa_s` 9.0e-5 (all > 0). The constant values stay required even in `coolprop`
  mode — they are the fallback if CoolProp is not installed.

Solid properties are constant (temperature-independent), as specified in §2.5.

### 3.3 `OperatingConditions`
| Field | Unit | Default | Validation |
|---|---|---|---|
| `pressure_Pa` | Pa | 15.5e6 | 0.1 MPa ≤ P < 22.064 MPa (critical point; IF97 region-4 range) |
| `inlet_temperature_K` | K | 565.15 (292 °C) | > 273.16 K; `< T_sat(P)` checked at case level |
| `mass_flow_kg_s` | kg/s | 0.30 | ≥ `MIN_MASS_FLOW_KG_S` (Q3); 0 is rejected with a message that natural circulation is out of scope |
| `linear_heat_rate_avg_W_m` | W/m | 17 800 | ≥ 0 (0 allowed: V9 limiting case) |
| `axial_profile` | — | `{shape="sine"}` | `shape ∈ {sine, uniform, chopped_cosine}`; `extrapolation_length_m ≥ 0`, required only for `chopped_cosine` |
| `local_losses` | — | inlet 0.5, outlet 1.0, spacer 0.0 × 0 grids | all K ≥ 0; `spacer_grid_count` int ≥ 0; optional grid positions (m) within [0, L] |

### 3.4 `Numerics`
`n_radial_fuel` 30 (≥ 3), `n_radial_clad` 8 (≥ 2), `n_axial` 50 (≥ 2),
`picard_tolerance_K` 1e-6 (> 0), `picard_max_iterations` 100 (≥ 1),
`under_relaxation` 1.0 (0 < ω ≤ 1), `time_step_s` 0.1 (> 0), `end_time_s` 100.0 (> time_step_s),
`output_interval_s` = time_step_s by default (≥ time_step_s).

### 3.5 Scenarios (discriminated union on `kind`)
- `SteadyOnly` (`kind="none"`) — default.
- `PowerStep` — `time_s ≥ 0`, `power_factor > 0` (G jumps 1 → factor).
- `PowerRamp` — `start_time_s`, `end_time_s > start_time_s`, `final_power_factor ≥ 0`.
- `MassFlowStep` — `time_s`, `flow_factor > 0`; resulting ṁ must be ≥ `MIN_MASS_FLOW_KG_S` (case-level check).
- `InletTemperatureStep` — `time_s`, `new_inlet_temperature_K`; must be < T_sat(P) (case-level check).

`G(t)` itself is implemented in Phase 2; here only the data models exist. Event times must be
< `numerics.end_time_s` (case-level check).

### 3.6 `RadthermCase` (top level) — cross-field checks
1. `inlet_temperature_K < T_sat(pressure_Pa)` (and same for an inlet-T step).
2. **Outlet subcooling estimate** (see Q2): `T_out,est = T_in + q'_avg L / (ṁ c_p)` must be
   `< T_sat(P)`; for transient scenarios the estimate uses the most severe factor (max power, min flow).
3. Scenario event times inside `[0, end_time_s)`; scaled flow ≥ minimum.
4. Spacer-grid positions inside the heated length.
All violations raise `ConfigError` listing **every** failing field with its value, limit and unit.

### 3.7 Loader (`config/loader.py`)
- `load_case(path) -> RadthermCase` — `tomllib`; pydantic `ValidationError` is converted into
  `ConfigError` with one human-readable line per error (e.g. `geometry.clad_inner_radius_m =
  0.004 m must be greater than fuel_radius_m = 0.004096 m`).
- `save_case(case, path)` — `tomli-w`; writes inputs only (computed fields excluded) so a
  saved file loads back identically.
- `list_presets() -> list[str]`, `load_preset(name)` from `configs/presets/`.
- TOML layout: `[metadata]`, `[geometry]`, `[materials.fuel]`, `[materials.cladding]`,
  `[materials.gap]`, `[materials.coolant]`, `[operating]`, `[operating.axial_profile]`,
  `[operating.local_losses]`, `[numerics]`, `[scenario]`.

### 3.8 Domain (`domain/`) — frozen dataclasses, no logic beyond shape checks
- `Mesh` — `r_fuel_m (Nf)`, `r_clad_m (Nc)`, `z_m (Nz)` (cell centres), `z_faces_m (Nz+1)`.
- `FieldState` — `t_s`, `T_fuel_K (Nz, Nf)`, `T_clad_K (Nz, Nc)`, `T_bulk_K (Nz)`, `T_wall_K (Nz)`.
- `ConvergenceHistory` — `residuals_K` (per iteration), `converged: bool`.
- `PressureDrop` — `friction_Pa`, `local_Pa`, `elevation_Pa`, `total_Pa` (total checked = sum).
- `ResultSummary` — max/avg fuel T, max clad T, T_in, T_out, Q_gen, ṁ, Re (inlet/outlet/avg),
  ΔP, energy-balance relative error, `correlations: tuple[str, ...]`, `warnings: tuple[str, ...]`, run ID.
- `SteadyResult` — case, mesh, field, `h_W_m2K (Nz)`, `heat_flux_W_m2 (Nz)`, `velocity_m_s (Nz)`,
  `reynolds (Nz)`, `pressure_Pa (Nz+1)`, pressure drop, convergence, summary.
- `TransientResult` — case, mesh, `times_s (Nt)`, stacked fields `(Nt, …)`, per-step energy
  balance, summary.
- `__post_init__` checks every array's shape against the mesh and calls
  `arr.setflags(write=False)`, so results really are immutable.

Field layouts above are the proposal; Phases 5/6 may **add** fields but must report it.

---

## 4. Design decisions

| # | Decision | Rationale / rejected alternatives |
|---|---|---|
| D1 | **TOML stores SI with unit-suffixed keys, temperatures in K** (comment gives °C) | One unit system end-to-end, so there's no conversion code in the core. Rejected: storing °C/mm in TOML (more friendly, but needs a conversion layer and is error-prone). See Q4. |
| D2 | **pydantic v2 frozen models, `extra="forbid"`** | Typos in TOML keys fail loudly. |
| D3 | **Derived geometry as `@computed_field`** | Always consistent with the inputs; included in JSON exports. |
| D4 | **T_sat(P) from IAPWS-IF97 region-4 backward equation** (explicit, 10 coefficients, valid 611.213 Pa – 22.064 MPa) | Needed for the required "T_in < T_sat" validation without CoolProp. Verified against the IF97 check values (Table 35). Rejected: a polynomial fit (less accurate, needs its own source). |
| D5 | **One top-level `RadthermCase`** holding all sections + cross-field validators | The cross-checks (T_in vs P, power vs flow) need several sections. |
| D6 | **Results = frozen `dataclasses` with read-only arrays**, not pydantic | pydantic + NumPy arrays is awkward and slow; the results are produced internally, not parsed from user input. |
| D7 | **Wall roughness given as absolute ε (m)**; relative roughness derived | Physically meaningful input that stays correct when D_h changes. |
| D8 | **Errors aggregated** into one `ConfigError` with all violations | The GUI (Phase 12) can show every problem at once. |
| D9 | **Presets keep outlet subcooled:** `low_flow` ṁ = 0.27 kg/s (90 %) → T_out,est ≈ 335.9 °C; `high_power` q' = 19.6 kW/m (110 %) → T_out,est ≈ 335.5 °C; T_sat(15.5 MPa) = 344.79 °C | A larger change would push the coolant to saturation, which is outside the single-phase model. Values are illustrative, not plant data. |

---

## 5. Test plan

Hand-calculated reference values (reference geometry; computed by hand formula, rel. tol 1e-9):

| Quantity | Formula | Value |
|---|---|---|
| A | p² − π r_co² | 8.787781575 × 10⁻⁵ m² |
| P_w | 2π r_co | 2.984513021 × 10⁻² m |
| D_h | 4A/P_w | 1.177784317 × 10⁻² m (11.78 mm) |
| gap thickness | r_ci − R_f | 8.4 × 10⁻⁵ m |
| clad thickness | r_co − r_ci | 5.7 × 10⁻⁴ m |
| T_sat(15.5 MPa) | IF97 | 617.94 K (344.79 °C) |

Sanity values for reviewers (not tested in this phase): u = 4.70 m/s, Re = 4.47 × 10⁵,
Q_rod = 65.15 kW, coolant ΔT = 39.5 K → T_out ≈ 331.5 °C.

| Test file / test | Proves | Pass threshold |
|---|---|---|
| `config/test_geometry.py::test_derived_reference` | A, P_w, D_h, thicknesses match the hand values | rel. err < 1e-9 |
| `…::test_derived_simple_square` | for p = 2, r_co = 0.5 (exact numbers): A = 4 − π/4, D_h = 4A/π | rel. err < 1e-12 |
| `…::test_rejects_*` (parametrized: negative radius, r_ci ≤ R_f, r_co ≤ r_ci, p ≤ 2 r_co, L ≤ 0, ε/D_h too big) | each invalid geometry raises `ConfigError` whose message names the field | raises + field in message |
| `config/test_materials.py` | positive properties; coolant model literal | invalid → `ConfigError` |
| `config/test_operating.py` | ṁ = 0 rejected with "natural circulation" message; ṁ < min rejected; q' = 0 allowed; chopped_cosine requires extrapolation length; P out of range rejected | as stated |
| `config/test_numerics.py` | mesh minimums, 0 < ω ≤ 1, end_time > dt | invalid → `ConfigError` |
| `config/test_scenarios.py` | discriminated union parses each `kind`; ramp end > start | correct type / raises |
| `config/test_case.py` | T_in ≥ T_sat rejected; outlet estimate ≥ T_sat rejected; event after end_time rejected; flow step below minimum rejected; **all** errors listed in one message | raises; message contains every failing field |
| `config/test_frozen.py` | assigning to any field raises | raises |
| `config/test_loader.py::test_roundtrip` | save → load gives an equal case (all presets) | `==` |
| `…::test_presets_load` | the 3 presets load and validate | no error |
| `…::test_reference_values` | `pwr_reference.toml` values equal the §2.5 table | exact |
| `…::test_unknown_key` / `test_bad_toml` | typo key / broken TOML → `ConfigError` with file path | raises |
| `…::test_roundtrip_property` (hypothesis) | random valid geometries/operating points round-trip through TOML | `==` |
| `physics/test_saturation.py` | IF97 check values: 0.1 MPa → 372.755919 K, 1 MPa → 453.035632 K, 10 MPa → 584.149488 K; out-of-range raises `PhysicsRangeError`; monotonic (hypothesis) | abs err < 1e-6 K |
| `domain/test_results.py` | shapes validated against mesh; arrays read-only; `PressureDrop` total ≠ sum rejected | raises / `ValueError` on write |

Coverage target: ≥ 90 % for `config/`, `domain/` and `physics/saturation.py`; ≥ 80 % overall.

---

## 6. Risks / open questions

- **Q1 — Where does T_sat(P) live?** The required validation "T_in ≥ T_sat → reject" needs a
  saturation curve in the config layer. I propose `physics/saturation.py` as a **leaf module**
  (imports nothing from radtherm; owner Imran), which `config/case.py` may import. ADR-0001 and
  the architecture test get a note/rule for it. Alternative: put it in `utils/` (no layering
  exception, but physics in utils). Recommendation: `physics/saturation.py`.
- **Q2 — Outlet subcooling check.** §2.5 gives T_out ≈ 331.5 °C vs T_sat = 344.8 °C (13 K margin).
  I propose to **reject** cases whose energy-balance outlet estimate reaches T_sat (single-phase
  model invalid) and to **log a WARNING** when the margin is below 5 K. Note: the reference case
  will very likely have **wall temperatures above T_sat** (subcooled nucleate boiling in a real
  PWR hot channel). Boiling is out of scope, so I plan to surface that as a results warning in
  Phase 5 rather than block it. OK?
- **Q3 — Minimum mass flow.** I propose `MIN_MASS_FLOW_KG_S = 0.01` kg/s (≈ 3 % of nominal; Re
  stays ≈ 1.5 × 10⁴, still turbulent). With the outlet-subcooling check (Q2) the practical lower
  limit at full power is ≈ 0.224 kg/s anyway. Different value?
- **Q4 — TOML units.** SI with K (D1), or would you prefer human units in the files (mm, °C, kW/m)
  converted on load? SI keeps the core simpler; the GUI will show °C/mm regardless.
- **Q5 — Wall roughness default** 1.5 µm (drawn tubing). Not in the §2.5 table; needs a source and
  the fluid-mechanics member's check.
- **Q6 — Coolant constant-property values.** ρ = 726 kg/m³ and c_p = 5 500 J/(kg·K) correspond to
  roughly 295–300 °C at 15.5 MPa. At the channel average (≈ 312 °C) water is closer to
  ρ ≈ 700 kg/m³, c_p ≈ 5 700–5 900 J/(kg·K). I keep the §2.5 values as specified; flagged for the
  thermal/fluids members to verify (as §2.5 requires).
- **Reminder (required by §2.5):** every reference value in `pwr_reference.toml` carries a source
  comment (Todreas & Kazimi Vol. I where applicable), but **the thermal-modelling member
  (Geleta) must still verify each value**. I will repeat this in the Phase 01 report.
- **Risk — new files outside the §5 tree:** `config/_base.py`, `config/case.py`,
  `config/constants.py`, `physics/saturation.py`, `domain/{mesh,fields,results}.py`. Listed here
  so they are approved explicitly.
- **Out of scope for this phase:** visual-only geometry for blueprints/3D (plenum length, end
  caps, pellet height, 17×17 lattice) is added in Phase 09/10 as a separate `VisualGeometry`
  model, so it never feeds the physics.

## Report — Phase 01 — Configuration & Domain Model — READY FOR REVIEW

Delivered:
- Branch `phase/01-config-domain` (7 commits on top of `main`).
- `config/`: frozen pydantic v2 models `Geometry` (computed A, P_w, D_h, ε/D_h, gap and clad
  thickness), `Materials` (`SolidMaterial`, `GapModel`, `CoolantProperties`),
  `OperatingConditions` (`AxialProfile`, `LocalLosses` with ΣK), `Numerics`, 5 scenarios
  (discriminated union on `kind`), top-level `RadthermCase` with cross-checks; `FrozenModel`
  base with `from_mapping()` (→ `ConfigError` listing every problem) and re-validating `replace()`;
  named constants in `config/constants.py`.
- `config/loader.py`: `load_case`, `save_case` (inputs only, disclaimer header), `parse_case`,
  `case_to_dict`, `list_presets`, `load_preset`.
- `physics/saturation.py`: IAPWS-IF97 region-4 T_sat(P) (leaf module).
- `domain/`: frozen dataclasses `Mesh`, `FieldState`, `ConvergenceHistory`, `PressureDrop`
  (total = sum enforced), `ResultSummary`, `SteadyResult`, `TransientResult` (`state_at`); arrays
  are copied, shape-checked, finite-checked and read-only.
- Presets: `pwr_reference.toml` (§2.5, source comment on every value), `low_flow.toml`
  (0.27 kg/s), `high_power.toml` (19.6 kW/m).
- `ConfigError` now carries `problems: tuple[str, ...]`; ADR-0001 updated; architecture test
  extended (saturation stays a leaf; config imports no other physics module).

Tests:            148/148 passed (122 new), coverage 99.6 % overall;
                  config 99 %, domain 100 %, physics (saturation) 100 %
Lint / types:     ruff ✅  mypy --strict ✅ (90 source files, pydantic plugin enabled)

Numerical checks:

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| A (reference) | 8.787781575e-5 m² (hand) | 8.787781575e-5 | < 1e-9 rel | ✅ |
| P_w (reference) | 2.984513021e-2 m | 2.984513021e-2 | < 1e-9 rel | ✅ |
| D_h (reference) | 1.177784317e-2 m | 1.177784317e-2 | < 1e-9 rel | ✅ |
| A, P_w, D_h (p = 2, r_co = 0.5, exact) | 4 − π/4, π, 4A/π | same | < 1e-12 rel | ✅ |
| T_sat(0.1 MPa), IF97 Table 35 | 372.755919 K | matches | < 1e-6 K | ✅ |
| T_sat(1 MPa) | 453.035632 K | matches | < 1e-6 K | ✅ |
| T_sat(10 MPa) | 584.149488 K | matches | < 1e-6 K | ✅ |
| T_sat(15.5 MPa) | — | 617.9416 K (344.79 °C) | — | info |
| T_out estimate, reference | 565.15 + 17800·3.66/(0.30·5500) | 604.63 K (331.48 °C) | < 1e-12 rel | ✅ |
| T_out estimate, low_flow / high_power | — | 335.87 °C / 335.48 °C | margin ≈ 9 K | info |

Sample error (3 problems in one `ConfigError`):
```
Invalid RadthermCase configuration in example.toml (3 problem(s)):
  - geometry: clad_inner_radius_m (0.004 m) must be greater than fuel_radius_m (0.004096 m): the gap must have positive width
  - operating.mass_flow_kg_s: mass flow must be positive (got 0.0 kg/s): zero or reversed flow (natural circulation) is outside the RADTHERM model
  - numerics.under_relaxation = 1.5: Input should be less than or equal to 1
```

Artifacts:        none (no visual output in this phase)

Known issues:
- ⚠ **Reference values still need verification (required by §2.5):** every value in
  `pwr_reference.toml` has a source comment, but they currently cite "proposal §2.5 / typical
  value of the kind tabulated in Todreas & Kazimi Vol. I" **without exact table/page numbers**.
  Geleta (solids, gap, power, geometry) and Imran (coolant properties, pressure, flow,
  roughness) must check and fill these in.
- Wall roughness 1.5 µm is not in §2.5 (plan Q5): needs a source.
- Constant coolant ρ/c_p correspond to ≈ 295–300 °C rather than the channel average (plan Q6);
  kept as specified.
- Case-level checks (T_in vs T_sat, outlet estimate, event times, spacer positions) only run once
  every field in every section is individually valid. So the user sees field errors first and
  cross-check errors on the next attempt. This is pydantic's "after" validator behaviour.
- The small-subcooling WARNING is logged each time a case is validated (including on
  `replace()`), so it can repeat.
- `__main__.py` is still at 0 % coverage (it runs in a subprocess; same as Phase 00).
- CI has still never run (no GitHub remote).

Deviations from plan:
- Extra private helper `domain/_arrays.py` (array freezing), in addition to the files approved.
- `CaseMetadata` defaults to name "unnamed"; `metadata`, `numerics` and `scenario` sections are
  optional in TOML (defaults used). geometry/materials/operating have **no** code defaults, so the
  reference values live only in the preset file.
- `LocalLosses` field names spelled out (`inlet_loss_coefficient`, …) and a computed
  `total_loss_coefficient` (ΣK) added.
- `FrozenModel.replace()` added (re-validating copy), and `ConfigError.problems` added for the GUI.
- Mesh also checks node ordering, `z` centres between faces, fuel nodes inside cladding, and that
  values are finite.
- Tooling: ruff `pep8-naming` rules N802/N803/N806/N815/N816 disabled (physics names such as
  `T_fuel_K`, `saturation_temperature_K`); Greek letters and the minus sign allowed in docstrings;
  RUF043 ignored in tests; pydantic mypy plugin enabled.

Reviewers:
- Leul A. Kassahun: `config/_base.py`, `case.py`, `loader.py`, `scenarios.py`, `operating.py`.
- Geleta S. Jarso: `configs/presets/*.toml` (all solid, gap, geometry and power values + sources),
  `config/geometry.py`, `config/materials.py`.
- Imran N. Abajebal: `physics/saturation.py`, coolant values and roughness in the presets,
  `config/constants.py` (minimum flow, Colebrook range).
- Mulisa T. Chali: `config/numerics.py`, `domain/*`, `tests/unit/domain/`.
- Siyam S. Buzuneh: ADR-0001 update.

Next phase:       Phase 02 — Heat Generation
