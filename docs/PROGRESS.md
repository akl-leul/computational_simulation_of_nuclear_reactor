# RADTHERM — Project Progress

> Single source of truth for project status (Hard Rule 7). Updated at every PLAN, REPORT and APPROVED step.

**Current phase:** v2.0 Power Plant add-on (`docs/plant/PLAN.md`)
**Current step:** all 14 phases and the v2.0 Power Plant add-on approved; `main` is at `v2.0.0` (local tag, nothing pushed). Waiting for instructions.

Legend: ⏳ not started · 🔄 in progress · 🟡 ready for review · ✅ approved & merged

| Phase | Name | Status | Plan |
|---|---|---|---|
| 00 | Repository Scaffold & Tooling | ✅ approved, tag `phase-00` | [phase-00-scaffold.md](phases/phase-00-scaffold.md) |
| 01 | Configuration & Domain Model | ✅ approved, tag `phase-01` | [phase-01-config-domain.md](phases/phase-01-config-domain.md) |
| 02 | Heat Generation | ✅ approved, tag `phase-02` | [phase-02-heat-generation.md](phases/phase-02-heat-generation.md) |
| 03 | Steady Radial Conduction (Fuel + Gap + Cladding) | ✅ approved, tag `phase-03` | [phase-03-radial-conduction.md](phases/phase-03-radial-conduction.md) |
| 04 | Coolant Hydraulics & Heat-Transfer Correlations | ✅ | [phase-04-hydraulics.md](phases/phase-04-hydraulics.md) |
| 05 | Coolant Energy & Coupled Steady-State Solver | ✅ | [phase-05-steady-solver.md](phases/phase-05-steady-solver.md) |
| 06 | Transient Solver | ✅ approved, tag `phase-06` | [phase-06-transient-solver.md](phases/phase-06-transient-solver.md) |
| 07 | Verification Suite & Auto Report | ✅ approved, tag `phase-07` | [phase-07-verification-report.md](phases/phase-07-verification-report.md) |
| 08 | 2D Engineering Visualization | ✅ approved, tag `phase-08` | [phase-08-engineering-plots.md](phases/phase-08-engineering-plots.md) |
| 09 | Blueprint Engineering Drawings | ✅ approved, tag `phase-09` | [phase-09-blueprint-drawings.md](phases/phase-09-blueprint-drawings.md) |
| 10 | Realistic 3D Scene | ✅ approved, tag `phase-10` | [phase-10-3d-scene.md](phases/phase-10-3d-scene.md) |
| 11 | Flow Animation & "Ride the Flow" | ✅ approved, tag `phase-11` | [phase-11-flow-animation.md](phases/phase-11-flow-animation.md) |
| 12 | Desktop GUI (PySide6) | ✅ approved, tag `phase-12` | [phase-12-gui.md](phases/phase-12-gui.md) |
| 13 | Hardening & Polish | ✅ approved, tag `phase-13` | [phase-13-hardening.md](phases/phase-13-hardening.md) |
| 14 | Packaging, Docs & Release v1.0.0 | ✅ approved, tags `phase-14`, `v1.0.0` | [phase-14-release.md](phases/phase-14-release.md) |
| v2.0 | Power Plant add-on (M1–M10) | ✅ approved, tag `v2.0.0` | [plant/PLAN.md](plant/PLAN.md) |

## Decisions log

- 2026-12-07 — Phase 00 plan approved (`GO`) with the proposed defaults: MIT license; CODEOWNERS
  placeholders until real GitHub handles are provided; Python 3.13 added to the CI matrix; no GitHub
  remote/push until instructed; all runtime deps (incl. PySide6/PyVista) installed in Phase 00;
  repo root = `D:\computational_simulation_of_nuclear_reactor`.
- 2026-12-07 — Phase 00 `APPROVED`; merged `phase/00-scaffold` into `main` (`--no-ff`), tagged `phase-00`.
- 2026-12-07 — Phase 01 plan `GO` with the proposed defaults: T_sat in leaf module
  `physics/saturation.py`; reject cases whose outlet estimate reaches T_sat, WARNING below 5 K
  margin (wall-above-T_sat surfaced as a results warning in Phase 05); minimum mass flow 0.01 kg/s;
  TOML in SI with unit-suffixed keys (temperatures in K); roughness default 1.5 µm pending review.
- 2026-12-07 — Phase 01 `APPROVED`; merged `phase/01-config-domain` into `main` (`--no-ff`), tagged `phase-01`.
  Open action: Geleta/Imran to verify preset values and add exact sources.
- 2026-12-07 — Phase 02 plan `GO` with defaults: λ per end (L_e = L + 2λ); G = 0 means no decay
  heat (documented, out of scope); radially uniform q'''; right-continuous power step.
- 2026-12-07 — Repo incident: external `git branch -M main` + push to `origin`
  (github.com/akl-leul/computational_simulation_of_nuclear_reactor) at `c1858f4`; repaired locally
  (see Phase 02 report). Policy unchanged: Claude does not push unless asked.
- 2026-12-07 — Phase 02 `APPROVED`; merged `phase/02-heat-generation` into local `main` (`--no-ff`),
  tagged `phase-02`. Not pushed.
- 2026-12-07 — Phase 03 plan `GO` with defaults: vertex-centred FV; fuel order shown via cladding/
  transients in V6; new `solver/radial.py`; physics = coefficients, solver = assembly;
  illustrative Dittus–Boelter h in the Phase 03 figure only.
- 2026-12-07 — User-performed history rewrite (removed Co-Authored-By trailers, rewrote all
  hashes/tags, removed `origin`). New commits carry no Co-Authored-By trailer.
- 2026-12-07 — Phase 03 `APPROVED`; merged into local `main` (`--no-ff`), tagged `phase-03`. Not pushed.
- 2026-12-07 — Phase 04 plan `GO` with defaults: linear Nu/f blends in transition; system pressure
  at inlet plenum; even spacer-grid placement; laminar Nu = 4.36 (branch unreachable at min flow);
  `physics/hydraulics.py`; physics returns reports, solver logs once per run.
- 2026-12-07 — Phase 04 `APPROVED`; merged into local `main` (`--no-ff`), tagged `phase-04`. Not pushed.
- 2026-12-07 — Phase 05 plan `GO` with defaults: V3 at faces normalized by the coolant rise (cell
  values reported, order ≈ 1); march with radial wall heat; lagged cellwise c_p; new SteadyResult
  fields as arrays; T_b ≥ T_sat error, T_w ≥ T_sat warning; CSV/JSON layout + thin
  SimulationService + `--preset`; runtime test < 1 s; relax T_b only, residual over all fields.
- 2026-12-07 — Phase 05 `APPROVED`; merged into local `main` (`--no-ff`), tagged `phase-05`. Not pushed.
- 2026-12-07 — Phase 06 plan `GO` with defaults: nominal steady IC (events at t = 0 act from the
  first step); events inserted into the step grid; cancel returns a partial result
  (`completed=False`, no new exception); cached `splu`; new TransientResult fields; transient
  CLI/export now; lagged coolant capacity.
- 2026-12-07 — Phase 06 `APPROVED`; merged into local `main` (`--no-ff`), tagged `phase-06`. Not pushed.
- 2026-12-07 — Phase 07 plan `GO` with defaults: fuel V6 reported as exact (clad gives the
  conduction order); coupled mesh study reported, monotone convergence asserted only; figures
  committed under `docs/figures/verification/`; `validation` guarded as core; sensitivity ±30 %
  (ṁ, q', h_gap) and ±30 K (T_in); existing V-tests kept unchanged; no CLI command this phase.
- 2026-12-07 — Phase 07 `APPROVED`; merged into local `main` (`--no-ff`), tagged `phase-07`. Not pushed.
- 2026-12-07 — Phase 08 plan `GO` with defaults: °C display (K option); Okabe–Ito line palette with
  fixed roles, `inferno` heat map; per-slice clad max = inner node, fuel max = centreline; nearest
  slice/snapshot (no interpolation); q' + q'' heat-generation plot; pressure/flow/heat generation
  steady-only; gallery git-ignored; verification figures moved to the shared style; Phase 06
  script untouched.
- 2026-12-07 — Phase 08 `APPROVED`; merged into local `main` (`--no-ff`), tagged `phase-08`. Not pushed.
- 2026-12-07 — Phase 09 plan `GO` with defaults: illustrative constants for plenum/spring/end caps/
  pellet height; broken longitudinal view; standard 17×17 guide-tube pattern (VERIFY); static
  redrawable flow overlay (`flow_phase`); simulated rod next to the centre; sheets git-ignored;
  title-block date defaults to today (fixed in tests).
- 2026-12-07 — Phase 09: user chose to add an `assume()` guard to the Phase 04 property test
  `test_v4_property` (inputs kept in the single-phase domain).
- 2026-12-07 — Phase 09 `APPROVED`; merged into local `main` (`--no-ff`), tagged `phase-09`. Not pushed.
- 2026-12-07 — Phase 10 plan `GO` with defaults: procedural environment cubemap (no download);
  axial display scale 0.05 (0.01–1.0); exploded view = quarter-cut layers moved out along the cut
  bisector; glow = blackbody colour blend above 600 °C; chamfered pellets at High, plain at
  Medium, one body at Low; spacer grids from config else 8 illustrative; VTK time slider plus
  `set_time`; default quality MEDIUM (detection only lowers); xvfb step added to Linux CI.
- 2026-12-07 — Phase 10 `APPROVED` with its deviations (no shadow pass at any level; exploded
  layers side by side along x = y; cutaway removes the +x/−y quarter); merged into local `main`
  (`--no-ff`), tagged `phase-10`. Not pushed.
- 2026-12-07 — Phase 11 plan `GO` with defaults Q1–Q10: turbulent profile for transitional cells
  (no jitter); channel starts full; FLOWING ≥ 95 % nominal ṁ; HUD in the PyVista view now, Qt
  overlay in Phase 12; transient Re / p via `channel_hydraulics`; fps reported as measured;
  1280×720 30 fps MP4 + GIF; `jump_to_event` + keys; guided tour and fly-through in scope; 2D
  schematic built now.
- 2026-12-07 — Phase 11 `APPROVED` with its deviations (profile test by adaptive quadrature at
  1e-6; HUD u is the cell value; GIF rendered at 1280×720 and downsampled; ASCII on-screen text for
  "mass flow" / "to"); merged into local `main` (`--no-ff`), tagged `phase-11`. Not pushed.
- 2026-12-07 — Phase 12 plan `GO` with defaults Q1–Q7: plan from the exit criteria (proposal
  §10.1/10.4 not available); static 3D fallback for offscreen GUI tests, native screenshots by
  script; `openpyxl` as a main dependency; Pause / Cancel disabled for steady runs; separate
  scenes for the 3D and Flow tabs; the Summary tab is the dashboard; MP4 export on the GUI thread
  in timer chunks.
- 2026-12-07 — Phase 12 `APPROVED` with its deviations (Ride HUD panel beside the view; static
  blueprint overlay; Fly-through off in the static fallback; transient MP4 at 1×; lazy 3D / Flow
  scenes; static fallback about 23 fps; added °C / K menu and forced light Fusion palette;
  placeholder GUI test replaced); merged into local `main` (`--no-ff`), tagged `phase-12`.
  Not pushed.
- 2026-12-07 — Phase 13 plan `GO` with the proposed defaults: 30-minute stress run as a script,
  short version in the suite; "valid" = passes validation (rejections and convergence failures
  are handled and reported); dark theme for the Qt chrome only; speedups only with identical
  results; settings in an INI file in the user config folder; Q6 (schematic labels) and Q7
  (worker-thread coverage hook) included.
- 2026-12-07 — Phase 13 `APPROVED` with its deviations (stress harness in `tests/stress/`;
  100-draw short stress test; Ctrl+R on a Simulation-menu action; session restored on start;
  schematic pipe moved left) and known issues (17 s results-folder export of a long transient
  on the GUI thread; no speedups made); merged into local `main` (`--no-ff`), tagged
  `phase-13`. Not pushed.
- 2026-12-07 — Phase 14 plan `GO` with the proposed defaults: you install Inno Setup 6
  locally (Q1); stripped-environment check here plus the CI runner once pushed (Q2); local tags
  only, `release.yml` parse-tested (Q3); unsigned exes (Q4); no CoolProp, ffmpeg included (Q5);
  GUI screenshots in `docs/figures/gui/` (Q6); self-test records the 3D mode (Q7);
  `5 - Production/Stable` (Q8); long-export issue left for after 1.0.0 (Q9).
- 2026-12-07 — v2.0 Power Plant add-on plan (`docs/plant/PLAN.md`) `GO` with the proposed
  defaults: CLAUDE.md scope exception for the add-on only (lumped point kinetics, simplified
  decay heat and trips, plant-level lumped T-H; still no CFD, boiling/CHF, burnup, severe
  accidents, real-plant replication) (Q1); Phase 14 finished and approved first, then
  `feature/plant3d` from `main` (Q2); ADR-0002 (`tabulated` scenario) and ADR-0003 (7th tab,
  Ctrl+7, two GUI tests updated) approved (Q3); M1–M10 without approval stops (Q4); hot-rod
  F_ΔH 1.20 with freeze + alarm at saturation (Q5); `pwr_reference` unchanged (Q6); Python-
  generated assets (Q7); High-GPU fps not measured here (Q8); ANS-5.1-1979 group fit (Q9);
  local tag only, release on your push (Q10); TTS off by default (Q12).

- 2026-12-07 — Phase 14 `APPROVED`; merged `phase/14-release` into local `main` (`--no-ff`),
  tagged `phase-14` and `v1.0.0` (local only, not pushed, so the release workflow has not run).
- 2026-12-07 — Plant add-on M1 (scaffold, Power Plant tab, Panda3D embedding spike) done on
  `feature/plant3d`; details in `docs/plant/PROGRESS.md`.
- 2026-12-07 — Plant add-on M2 (point kinetics, decay heat, core thermal, hot-rod adapter,
  runtime) done; PV2/3/4/5/7/8 pass; decay heat uses Way–Wigner instead of ANS-5.1 (Q9
  deviation, see `docs/plant/PROGRESS.md`).
- 2026-12-07 — Plant add-on M3 (4-loop RCS, pumps, pressurizer, SGs, turbine, condenser,
  feedwater, steam dump) done; PV1/PV6/PV10 pass; simplifications listed in
  `docs/plant/PROGRESS.md`.
- 2026-12-08 — Plant add-on M4 (control, protection trips, annunciator, 9 TOML scenarios,
  `radtherm plant run/list` CLI) done; PV7/PV9 pass, all scenarios pass headless; the load-follow
  T_avg check uses the 3 K alarm band (deviation noted in `docs/plant/PROGRESS.md`).
- 2026-12-08 — Plant add-on M5 (assets as code: 23 generated assets × 3 LODs, PBR materials,
  manifest, turntable gallery) done; every asset loads and is within its triangle budget.
- 2026-12-08 — Plant add-on M6 (3D world, live state mapping, 5 zones, procedural PBR textures,
  generated sky/IBL and haze; the plant tab now runs the plant) done.
- 2026-12-08 — Plant add-on M7 (orbit/fly/walk navigation with capsule collision, teleports,
  minimap, breadcrumbs, Enter fuel rod → 3D View / Ride the Flow and Back to plant) done.
- 2026-12-08 — Plant add-on M8 (picking, info cards with live values, sparklines and an
  "illustrative" badge, callout labels, x-ray, per-part cutaways, system highlight) done.
- 2026-12-08 — Plant add-on M9 (operator console, annunciator, mimic, trends, scenario panel,
  event log CSV, 3D control room with a live wall display, guided tour with MP4 export) done.
- 2026-12-08 — v2.0 Power Plant add-on `APPROVED`: `feature/plant3d` merged into `main` with
  `--no-ff` and tagged `v2.0.0` locally. Nothing pushed.

## Phase reports

<!-- Reports are appended below at each REPORT step. -->

## Phase 00 — Repository Scaffold & Tooling — ✅ APPROVED (2026-12-07)

Delivered:
- Branch `phase/00-scaffold` (7 commits on top of `main`@`aaf3a34`).
- `pyproject.toml` (hatchling, dynamic version, deps with lower bounds, extras `coolprop` / `dev`,
  scripts `radtherm` + `radtherm-gui`, ruff / mypy --strict / pytest / coverage config).
- Root files: `README.md` (with disclaimer), `CHANGELOG.md`, `CONTRIBUTING.md`, `LICENSE` (MIT),
  `CLAUDE.md`, `.gitignore`, `.gitattributes`, `.editorconfig`, `.pre-commit-config.yaml`.
- `.github/`: `ci.yml` (ubuntu + windows × py3.11/3.12/3.13), placeholder `release.yml`,
  `CODEOWNERS` (placeholder handles, rules commented out), `PULL_REQUEST_TEMPLATE.md`.
- `configs/logging.toml`; `configs/presets/` (empty).
- Working code: `version.py`, `__main__.py`, `cli.py` (`--version`, `run` stub → exit 2),
  `app.py` (GUI stub, no Qt), `utils/exceptions.py`, `utils/logging_setup.py` (TOML dictConfig,
  rotating file in platformdirs log dir, run ID filter, fallback default), `utils/paths.py`,
  `utils/units.py` (°C↔K).
- 72 stub modules for the full §5 tree (docstring with purpose, owner and implementing phase).
- Tests: 26 in `tests/unit/` (smoke, CLI, exceptions, logging, units w/ hypothesis, paths,
  architecture/layering guard); empty `integration/`, `verification/`, `gui/`.
- Docs: `docs/PROGRESS.md`, ADR-0001 (src layout + layering, mermaid diagram), placeholders for
  `architecture.md`, `theory.md`, `user_manual.md`, `verification_report.md`.

Tests:            26/26 passed, coverage 98.6 % (physics/solver: stubs only, 0 statements — N/A)
Lint / types:     ruff ✅  (check + format)   mypy --strict ✅ (82 source files)
Numerical checks: none in this phase (no physics implemented)
Artifacts:        none (no visual output in this phase)

Environment (local, Windows 11, Python 3.13.9 in `.venv`): numpy 2.5.5, scipy 1.18.1,
pandas 3.1.2, matplotlib 3.11.2, pyvista 0.49.3, pyvistaqt 0.14.1, vtk 9.7.2, PySide6 6.12.1,
pydantic 2.14.4, ruff 0.17.6, mypy 2.4.1, pytest 9.2.0. Off-screen import of PySide6 + PyVista
checked manually: OK.

Known issues:
- **CI has not run**: there is no GitHub remote. `ci.yml` is only checked to be valid YAML.
- `src/radtherm/__main__.py` shows 0 % coverage: it is exercised by `test_module_version`, but
  in a subprocess that coverage does not track. Harmless; could enable subprocess coverage later.
- CI on Python 3.11/3.12 is untested locally (only 3.13 installed); the lower bounds were chosen
  to be compatible but have not been resolved on those versions.
- CODEOWNERS rules are commented out until real GitHub handles are provided.

Deviations from plan:
- Added `.gitattributes` (LF normalization: git here has `core.autocrlf=true`, which otherwise
  rewrites line endings and conflicts with `.editorconfig`).
- Pre-commit ruff hooks run as local hooks from the venv instead of the pinned
  `ruff-pre-commit` repo, so hook and CI ruff versions cannot drift.
- Extra tests beyond the plan: `test_no_command_prints_help`, `test_gui_placeholder`,
  `test_invalid_toml_falls_back`, `test_paths` (2), `test_guard_detects_violation`,
  `test_known_values` (units). Additive only.
- `configure_logging` takes an optional `log_dir` argument (needed to test it without writing
  into the real user log directory).
- Added `src/radtherm/py.typed` (PEP 561 marker).

Reviewers:
- Leul A. Kassahun: `pyproject.toml`, `.github/`, `cli.py`, `app.py`, `utils/`, `CLAUDE.md`.
- Mulisa T. Chali: `tests/`, pytest/coverage config, `tests/unit/test_architecture.py`.
- Siyam S. Buzuneh: `README.md`, `docs/` (ADR-0001, PROGRESS.md).
- Geleta / Imran: check that the stub docstrings in `physics/` name the right owners and phases.

Next phase:       Phase 01 — Configuration & Domain Model

## Phase 01 — Configuration & Domain Model — ✅ APPROVED (2026-12-07)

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

## Phase 02 — Heat Generation — ✅ APPROVED (2026-12-07)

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

## Phase 03 — Steady Radial Conduction (Fuel + Gap + Cladding) — ✅ APPROVED (2026-12-07)

Delivered:
- Branch `phase/03-radial-conduction` (4 commits on top of `main`).
- `solver/spatial_grid.py`: `RadialGrid` (vertex-centred, half cells at r = 0, R_f, r_ci, r_co;
  control volumes tile each region exactly), `make_radial_grid`, `build_radial_grid`.
- `physics/fuel_conduction.py` (eq. 3 face conductances 2π r_face k/Δr, sources q'''V),
  `physics/cladding_conduction.py` (eq. 5 conductances, exact log ΔT),
  `physics/gap_heat_transfer.py` (eq. 4 conductance 2πR_f h_gap, heat flow, ΔT).
- `solver/assembly.py`: block-diagonal CSR assembly over n slices, with input checks.
- `solver/radial.py` (new): `solve_radial_steady` → `RadialSolution` (T_fuel, T_clad, centre /
  surface / wall temperatures, wall heat flux, linear power). One sparse solve for all slices.
- `validation/analytical.py`: exact slice solution and fuel parabola.
- `scripts/phase03_radial_profile.py`: figure and mesh table. `docs/theory.md` §3.
- Tests: `tests/unit/solver/` (grid, assembly, solver, physics helpers),
  `tests/verification/test_v1_v2_radial.py`, `test_v9_radial_limits.py`, shared `tests/radial_case.py`.

Tests:            261/261 passed (31 new), coverage 99.7 % overall; physics + solver 100 %; core gate ✅
Lint / types:     ruff ✅  mypy --strict ✅
Performance:      50 slices × 38 nodes, one steady radial solve: 1.5 ms (target for the whole
                  steady solve in Phase 05: < 1 s)

Numerical checks (reference geometry, q' = 17.8 kW/m, T_b = 565.15 K, illustrative h = 34.47 kW/(m²·K)):

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| V1 fuel profile vs T_s + q'''R_f²/(4k_f)(1 − r²/R_f²), N_f = 30 | < 0.5 % | max 2.5e-14 of (T_c − T_s) | round-off (scheme exact) | ✅ |
| V1b full slice vs analytical (temperature rise above T_b) | < 0.5 % | 1.54e-5 | — | ✅ |
| V2 cladding profile vs log solution, N_c = 8 | < 0.5 % of ΔT_clad | 2.79e-5 | — | ✅ |
| V2 cladding ΔT | 21.302739 K | 21.302145 K | 2.79e-5 rel | ✅ |
| Gap ΔT = q'/(2πR_f h_gap) | 121.340374 K | 121.340374 K | 9e-15 rel | ✅ |
| Energy: wall heat flow = q' | 17 800 W/m | 17 800 W/m | 3.4e-14 rel | ✅ |
| V9a q''' = 0 → T ≡ T_b | 0 K | 6.5e-12 K | — | ✅ |
| V9b h = 1e12 → T_w − T_b | → 0 (< 1e-5 K) | 5.96e-7 K | — | ✅ |
| V9c h_gap = 1e12 → T_fs − T_ci | → 0 (< 1e-5 K) | 6.92e-7 K | — | ✅ |
| Mesh convergence, cladding ΔT (N_c = 4…64) | order 2 | 1.999, 2.000, 2.000, 2.000 | — | ✅ |
| Fuel error, N_f = 3 / 10 / 30 / 60 | round-off | ≤ 1.6e-13 | — | ✅ |
| T_centre (info) | 1197.2540 K (analytical) | 1197.2534 K | 5e-7 rel | info |
| 50 slices in one solve vs 50 single solves | identical | ≤ 1e-9 K | — | ✅ |

Artifacts:        `artifacts/phase-03/radial_profile.png` (computed vs analytical across fuel / gap /
                  cladding; illustrative h labelled), `artifacts/phase-03/mesh_convergence.md`.
                  (`artifacts/` is git-ignored by design. Regenerate with
                  `python scripts/phase03_radial_profile.py`.)

Known issues:
- The figure and the tests use an illustrative h (Dittus–Boelter estimate) until Phase 04.
- As planned (Q2), the fuel spatial order cannot be observed with uniform q'''; V6 will show
  order 2 on the cladding and transient profiles.
- **Repository events during this phase (outside this session):**
  1. The work in progress was stashed as "temp-before-history-rewrite".
  2. The history was rewritten (all commit hashes changed; all `Co-Authored-By` trailers removed).
  3. The `origin` remote was removed (git filter-repo default).
  After you confirmed, I restored the work from the stash onto the rewritten branch; nothing was
  lost. New commits no longer carry `Co-Authored-By` trailers, following the rewrite. There is
  currently **no remote**. If one is re-added, GitHub's history (old hashes) will differ from
  local, and updating it would need a force-push (only with your explicit go-ahead).
- Still open: preset value verification (Geleta/Imran).

Deviations from plan:
- Added `tests/radial_case.py` (shared test helpers) and `tests/unit/solver/test_spatial_grid.py`
  in addition to the planned test files. The gap tests live in `tests/unit/solver/test_radial.py`
  rather than a separate `tests/unit/physics/test_gap.py`.
- `scipy.*` added to mypy's third-party `ignore_missing_imports` list (no stubs installed); the
  en dash was added to ruff's allowed confusables.
- `make_radial_grid` (explicit radii and counts) added next to `build_radial_grid`, used for mesh
  studies.

Reviewers:
- Geleta S. Jarso: `physics/fuel_conduction.py`, `cladding_conduction.py`, `gap_heat_transfer.py`,
  `docs/theory.md` §3.
- Mulisa T. Chali: `solver/spatial_grid.py`, `assembly.py`, `radial.py`, `validation/analytical.py`,
  `tests/verification/*`.
- Siyam S. Buzuneh: `scripts/phase03_radial_profile.py` and the figure.

Next phase:       Phase 04 — Coolant Hydraulics & Heat-Transfer Correlations

---

## Phase 04 — Coolant Hydraulics & Heat-Transfer Correlations — ✅ APPROVED (2026-12-07)

Delivered:
- `physics/properties.py`: `CoolantState`, `PropertyProvider` protocol, `ConstantProperties`,
  `CoolPropProperties` (lazy import, subcooled-only check), `make_property_provider` (WARNING +
  constant fallback when CoolProp is missing, `ProviderInfo.fell_back`).
- `physics/fluid_dynamics.py`: u, ṁ, Re, Pr (eqs. 8, 10), `FlowRegime`, `classify_regime`.
- `physics/heat_transfer.py`: Dittus–Boelter, laminar 4.36, linear transition blend, h = Nu k/D_h
  (eq. 6), `CorrelationReport`, `log_correlation_report` (each line once per run).
- `physics/pressure_drop.py`: 64/Re, Colebrook (fixed point from Haaland, tol 1e-12, max 50 →
  `ConvergenceError`), friction blend 2 300–4 000, friction/local/elevation ΔP (eq. 11),
  face-pressure profile from the inlet plenum, spacer grids (even placement by default).
- `physics/hydraulics.py` (new, Q5): `channel_hydraulics` → `HydraulicState` per axial cell.
- Tests: `tests/unit/physics/test_properties.py`, `test_fluid_dynamics.py`, `test_heat_transfer.py`,
  `test_pressure_drop.py`, `test_hydraulics.py`; `tests/verification/test_v10_hydraulics.py`.
- `docs/theory.md` §4; `scripts/phase04_hydraulics_reference.py`.

Tests:            336 passed, 1 skipped (`test_coolprop_real`: CoolProp not installed), coverage
                  99.77 % (core physics/solver coverage 100 %)
Lint / types:     ruff ✅  mypy --strict ✅

Numerical checks:

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| u, Re, Pr, Nu, h, ΔP terms vs hand formulas (reference case) | rel < 1e-6 | ≤ 3.1e-16 rel | — | ✅ |
| u / Re / Nu / h | 4.702246 m/s / 4.467507e5 / 725.0149 / 34 472.21 W/(m²·K) | same | ≤ 3.1e-16 | ✅ |
| f Colebrook (reference) vs brentq | 0.014911506 | 0.0149115057 | < 1e-10 | ✅ |
| ΔP friction / local / elevation / total | 37 192.40 / 12 039.51 / 26 057.84 / 75 289.74 Pa | same | ≤ 2e-16 | ✅ |
| Colebrook vs brentq (hypothesis, Re 4e3–1e8, ε/D 0–0.05) | rel < 1e-10 | max 2.5e-13 (2 000 random samples) | — | ✅ |
| Haaland vs Colebrook (grid of 24 points) | < 2 % | max 1.34 % | — | ✅ |
| Colebrook with max_iter = 1 | `ConvergenceError` | raised with diagnostics | — | ✅ |
| V10a ṁ = ρAu round-trip (hypothesis) | rel < 1e-14 | passes | — | ✅ |
| V10b f jump at Re = 2 300 / 4 000 | < 1e-9 rel | 1.0e-12 / 7.2e-13 | — | ✅ |
| V10c transition warning (Re = 3 000) / none at reference | present / absent | present / absent | — | ✅ |
| V10d total = Σ terms; profile + inlet + outlet = total | rel < 1e-12 | 0 / 6.9e-15 | — | ✅ |
| Nu jump at Re = 2 300 / 10⁴ | < 1e-9 rel | 0 / 1.1e-12 | — | ✅ |
| Σ cell friction = f(L/D_h)ρu²/2 (n = 1, 7, 50, 333) | rel < 1e-12 | passes | — | ✅ |
| Spacer grids: n K ρu²/2 added, (i + ½)L/n placement | rel < 1e-12 | passes | — | ✅ |
| `channel_hydraulics`, 50 cells (info) | — | 0.43 ms per call | — | info |

Artifacts:        `artifacts/phase-04/hydraulics_reference.md` (hand formula vs RADTHERM table;
                  git-ignored, regenerate with `python scripts/phase04_hydraulics_reference.py`).

Known issues:
- CoolProp is not installed here: the CoolProp path is tested with a fake `CoolProp` module only,
  and `test_coolprop_real` is skipped. It should run once in an environment with the `coolprop`
  extra (CI does not install it either).
- The laminar and transitional branches cannot be reached at the minimum allowed flow
  (Re ≈ 1.5 × 10⁴ at 0.01 kg/s). They are tested by calling the functions directly.
- Still open: preset value verification (Geleta/Imran).

Deviations from plan:
- `make_property_provider` logs the CoolProp fallback itself (one WARNING per call). All other
  physics functions return reports and do not log, as planned.
- Added `spacer_grid_positions()` and `positive_array()` helpers (public, used by tests and
  `hydraulics.py`). `FlowRegime` is a `StrEnum` (ruff UP042).
- `CorrelationReport` lives in `heat_transfer.py` and is reused by `pressure_drop.py`.
- `pressure_drop` also rejects grids outside the channel and a profile reaching p ≤ 0.

Reviewers:
- Imran N. Abajebal: all `physics/` modules of this phase, `docs/theory.md` §4.
- Mulisa T. Chali: the new tests and V10.

Next phase:       Phase 05 — Coolant Energy & Coupled Steady-State Solver

---

## Phase 05 — Coolant Energy & Coupled Steady-State Solver — ✅ APPROVED (2026-12-07)

Delivered:
- `physics/coolant_energy.py`: steady first-order upwind (donor-cell) march of eq. 7 with
  cellwise c_p and a T_sat check; `enthalpy_rise_W`.
- `solver/spatial_grid.py`: `axial_faces`, `build_mesh(case) -> (Mesh, RadialGrid)`.
- `solver/convergence.py`: `ConvergenceMonitor` (residual history, `ConvergenceError` with the last
  residuals), `relax`, `max_abs_change`.
- `solver/coupling.py`: exact cell q''', `CoupledContext` / `CoupledState`, `coupled_evaluation`
  (hydraulics → radial solves of all slices → wall heat → coolant march).
- `solver/steady.py`: `SteadySolver` / `solve_steady` (Picard, under-relaxation of T_b, logging,
  `SteadyResult` + `ResultSummary`, wall-above-T_sat warning, CoolProp fallback warning).
- `domain/results.py`: new `SteadyResult` fields (`T_bulk_faces_K`, `linear_heat_rate_W_m`,
  `nusselt`, `prandtl`, `friction_factor`, `regimes`, `saturation_temperature_K`,
  `property_provider`).
- `validation/analytical.py`: `coolant_temperature_sine_K` (V3); `validation/conservation.py`:
  `steady_energy_balance` (V4).
- `io/export.py` (CSV: axial, faces, fuel, clad; JSON summary), `services/simulation_service.py`,
  `cli.py`: `radtherm run --config X | --preset NAME --mode steady --out DIR`.
- Tests: `tests/unit/physics/test_coolant_energy.py`, `tests/unit/solver/test_convergence.py`,
  `test_coupling.py`, `test_steady.py`, `tests/unit/io/test_export.py`,
  `tests/integration/test_cli_steady.py`, `tests/verification/test_v3_coolant.py`,
  `test_v4_energy_balance.py`, `test_v9_coupled_limits.py`; helpers in `tests/steady_case.py`.
- `docs/theory.md` §5; `scripts/phase05_steady_profiles.py`.

Tests:            385 passed, 1 skipped (`test_coolprop_real`: CoolProp not installed), coverage
                  99.81 % (core physics/solver coverage 100 %)
Lint / types:     ruff ✅  mypy --strict ✅

Numerical checks:

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| V3 face T_b vs analytical (max error / coolant rise) | < 0.5 % | 4.0e-14 | — | ✅ |
| V3b cell T_b vs analytical at cell centres, rel. in K | < 0.5 % | 1.06e-3 (0.106 %) | — | ✅ |
| V3b cell T_b, error / rise (info, first-order offset) | ≈ π/200 = 1.571 % | 1.57 % | — | info |
| Axial order of cell T_b (N_z 25/50/100/200) | ≈ 1 (0.9–1.1) | 0.999 / 1.000 / 1.000 | — | ✅ |
| V4 energy balance, reference | < 0.1 % | 4.1e-14 | — | ✅ |
| V4 property test (ṁ, q', T_in, 3 shapes; 25 cases) | < 1e-10 | passes | — | ✅ |
| T_out (reference) | 604.633636 K | 604.633636 K | < 1e-12 rel | ✅ |
| Each slice = standalone Phase 03 radial solve | < 1e-9 K | 0.0 K | — | ✅ |
| V9 q' = 0 → all T = T_in | < 1e-9 K | 5.9e-12 K | — | ✅ |
| V9 h × 1e6 → T_w − T_b | < 1e-3 K | 2.7e-5 K | — | ✅ |
| Picard, constant properties | converges | 2 iterations, residual 3.2e-12 K | — | ✅ |
| Picard, T-dependent test provider, ω = 1 vs ω = 0.5 | same solution < 1e-5 K | 7 vs 22 iterations, 4.4e-7 K | — | ✅ |
| Picard through `CoolPropProperties` (fake module) | equals the direct provider | < 1e-9 K | — | ✅ |
| max_iter = 1 | `ConvergenceError` | raised with diagnostics | — | ✅ |
| Steady runtime, default mesh (30 + 8 radial × 50 axial) | < 1 s | 4.4 ms (median of 20) | — | ✅ |

Reference results (pwr_reference, constant properties): T_out 331.48 °C, max fuel T 1305.2 °C
(1578.4 K), average fuel T 708.0 °C, max clad T 376.1 °C, ΔP 75.29 kPa.

Artifacts:        `artifacts/phase-05/steady_axial_profiles.png`, `convergence_history.png`,
                  `steady_summary.md` (git-ignored; regenerate with
                  `python scripts/phase05_steady_profiles.py`).

Known issues:
- **The reference case raises the wall-saturation warning.** The cladding wall reaches 618.97 K,
  1.03 K above T_sat = 617.94 K, in 8 cells around z ≈ 2.3–2.8 m. This is plausible for a PWR
  hot spot (local subcooled boiling), which the single-phase model does not represent. As planned
  (Q5) it is a result warning, not an error. Geleta/Imran may want to check this against the
  preset values (h, q'_avg, ṁ).
- With T-dependent properties, c_p is lagged cellwise (eq. 7 c_p form, plan Q3). The energy
  balance is consistent with that form by construction. It is not an enthalpy balance.
- The CoolProp path is still verified only with a fake module (CoolProp is not installed here or
  in CI).
- Still open: preset value verification (Geleta/Imran).

Deviations from plan:
- `tests/unit/test_cli.py::test_run_not_implemented` (the Phase 00 placeholder test for `run`) was
  replaced by `test_run_transient_not_implemented`. Steady `run` is now implemented, as this phase
  requires, so the placeholder contract no longer applies.
- `pandas.*` was added to mypy's third-party `ignore_missing_imports` list (no stubs installed).
- With zero generated power the relative energy balance is undefined. A named absolute tolerance
  (`ZERO_POWER_ABS_TOL_W = 1e-6 W`) treats round-off-level convected power as a perfect balance,
  in both the solver summary and `validation.conservation`.
- A bug found by the tests was fixed in this phase: the solver initially logged only the
  provider-fallback warning, not the other result warnings.
- `--log-level` CLI option added. The radial Picard check uses the final `T_b` from the march
  (the solids were solved with the previous iterate, within the tolerance).

Reviewers:
- Mulisa T. Chali: `solver/convergence.py`, `coupling.py`, `steady.py`, `spatial_grid.py`,
  `validation/*`, `tests/verification/test_v3_*`, `test_v4_*`, `test_v9_coupled_limits.py`.
- Imran N. Abajebal: `physics/coolant_energy.py`, and the wall-above-T_sat result for the reference
  case.
- Leul A. Kassahun: `cli.py`, `services/simulation_service.py`, `io/export.py`,
  `tests/integration/test_cli_steady.py`.
- Siyam S. Buzuneh: `docs/theory.md` §5, `scripts/phase05_steady_profiles.py` and the figures.

Next phase:       Phase 06 — Transient Solver

---

## Phase 06 — Transient Solver — ✅ APPROVED (2026-12-07)

Delivered:
- `physics/boundary_conditions.py`: ṁ(t), T_in(t) per scenario (right-continuous steps).
- `solver/assembly.py`:
  - `TransientCoefficients`, `solid_capacities`;
  - `transient_matrix` / `transient_rhs`: one sparse backward-Euler system for all solid nodes of
    every slice plus the coolant cells.
- `solver/time_integrator.py`:
  - `build_time_grid` / `TimeGrid` (events and end time as step boundaries, snapshot indices,
    round-off-free uniform steps);
  - `BackwardEulerStepper` (`splu` with factorization reuse).
- `solver/transient.py`: `TransientSolver` / `solve_transient` with:
  - the steady initial condition at nominal conditions (or a given `initial_state`);
  - lagged properties;
  - per-step energy balance and running maxima;
  - the T_b ≥ T_sat error and the wall ≥ T_sat warning;
  - `progress` callback and `cancel` hook (partial result, `completed=False`).
- `domain/results.py`: new `TransientResult` fields:
  - `inlet_temperature_K`, `heat_transfer_coefficient_W_m2K`;
  - `convected_power_W`, `stored_power_W`;
  - `completed`, `n_steps`, `n_factorizations`;
  - the `max_energy_balance_rel_error` property.
- `validation/conservation.py`: `transient_energy_balance` (independent V5 recomputation).
- Export, service and CLI:
  - `io/export.py`: `transient_history.csv`, optional `transient_axial.csv`,
    `transient_summary.json`;
  - `SimulationService.run_transient` / `export_transient`;
  - `radtherm run --mode transient [--snapshots]`.
- Tests:
  - `tests/unit/physics/test_boundary_conditions.py`;
  - `tests/unit/solver/test_time_integrator.py`, `test_transient_assembly.py`, `test_transient.py`;
  - `tests/unit/io/test_export_transient.py`, `tests/integration/test_cli_transient.py`;
  - `tests/verification/test_v5_transient_energy.py`, `test_v7_time_order.py`,
    `test_v8_transient_to_steady.py`.
- `docs/theory.md` §6; `scripts/phase06_transient_histories.py`.

Tests:            428 passed, 1 skipped (`test_coolprop_real`: CoolProp not installed), coverage
                  99.81 % (core physics/solver coverage 99.93 %)
Lint / types:     ruff ✅  mypy --strict ✅

Numerical checks:

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| V5 per-step energy balance, 4 scenarios (solver) | < 1 % | max 7.8e-14 | — | ✅ |
| V5 independent recomputation from snapshots, 4 scenarios | < 1 % | max 7.8e-14 | — | ✅ |
| V7 time order, power step (T_centre / T_out), Δt 0.2→0.025 s | 0.9–1.1 | 0.977, 0.988 / 0.990, 0.995 | — | ✅ |
| V7 time order, flow step (T_centre / T_out), Δt 0.2→0.025 s | 0.9–1.1 | 0.946, 0.973 / 1.035, 1.017 | — | ✅ |
| V7 coarsest pair (Δt 0.4→0.2→0.1), info | — | 0.895 / 0.921; 0.833 / 1.012 | — | info (pre-asymptotic) |
| V8 constant power from uniform T_in, 100 s → steady | < 0.1 K | 1.25e-7 K | — | ✅ |
| V8 steady IC is a fixed point (10 s) | < 1e-8 K | 9.1e-12 K | — | ✅ |
| Final state vs steady state at the new conditions (power/ramp/flow/inlet, 100 s) | < 0.1 K | 1.2e-7 / 4.9e-5 / 2.5e-8 / 1.7e-8 K | — | ✅ |
| Runtime, 100 s at Δt = 0.1 s, default mesh (1 950 unknowns) | < 30 s | 1.0–1.2 s per scenario | — | ✅ |
| LU factorizations, 1 000 steps, constant properties | reuse | 1 (flow step: 2; event-split steps: 3) | — | ✅ |
| T-dependent test provider, power step: energy balance | < 1e-8 | 2.0e-13 (refactorized every step) | — | ✅ |

Artifacts:        `artifacts/phase-06/history_power_step.png`, `history_power_ramp.png`,
                  `history_mass_flow_step.png`, `history_inlet_temperature_step.png`,
                  `transient_summary.md`, `time_order.md` (git-ignored; regenerate with
                  `python scripts/phase06_transient_histories.py`).

Known issues:
- **V7 at Δt = 0.4 s is pre-asymptotic.** The observed order from the 0.4/0.2/0.1 s triple is
  0.83–0.92, outside 0.9–1.1. That Δt is about half the coolant transit time (≈ 0.78 s). From
  Δt = 0.2 s down, all orders are within 0.946–1.035, tending to 1. The V7 test therefore uses
  Δt = 0.2/0.1/0.05/0.025 s (see Deviations). The 0.4 s values are shown in `time_order.md`.
- **The wall-above-T_sat warning appears in every reference transient.** It is already present at
  the steady initial condition (Phase 05). The −15 % flow step raises the hot wall to about
  354 °C, roughly 10 K above T_sat. This is reported as a warning (subcooled boiling is not
  modelled).
- **T-dependent properties change the matrix every step**, so it is refactorized every step. That
  is still fast (200 steps in well under 1 s at the test mesh). CoolProp is still verified only
  with a fake module.
- Still open: preset value verification (Geleta/Imran).

Deviations from plan:
- **V7 step sizes:** Δt = 0.2/0.1/0.05/0.025 s instead of 0.4/0.2/0.1/0.05 s, with all pairs
  asserted in 0.9–1.1. The threshold is unchanged, and the 0.4 s results are reported, not hidden.
- **Snapshots:** one long-format `transient_axial.csv` (time, z, T_b, T_w, T_centre, h) instead of
  one file per snapshot.
- **New fields:** `n_steps` and `n_factorizations` were added to `TransientResult` (diagnostics).
  `max_energy_balance_rel_error` is a property that reads the summary rather than a separate
  field.
- **Step sizes:** `TimeGrid.steps_s` returns exactly Δt for uniform steps. Without it, round-off in
  t_k − t_{k−1} caused 629 needless refactorizations in the first run.
- **Removed tests:**
  - `tests/unit/test_cli.py::test_run_transient_not_implemented` was removed, because transient
    mode is now implemented.
  - The first version of `test_saturation_during_transient` hit the steady initial condition
    instead of the time loop (found through coverage). It was rewritten to exercise the
    transient check.
- **Row 0 convention:** the energy error and stored power in row 0 (the initial condition) are 0 by
  convention.

Reviewers:
- Mulisa T. Chali:
  - `solver/assembly.py` (transient part), `time_integrator.py`, `transient.py`;
  - `validation/conservation.py`;
  - `tests/verification/test_v5_*`, `test_v7_*`, `test_v8_*`.
- Imran N. Abajebal: `physics/boundary_conditions.py`, and the wall-above-T_sat behaviour in the
  flow transient.
- Leul A. Kassahun: `cli.py`, `services/simulation_service.py`, `io/export.py`, the
  progress/cancel API (for Phase 12 workers).
- Siyam S. Buzuneh: `docs/theory.md` §6, `scripts/phase06_transient_histories.py` and the
  figures.

Next phase:       Phase 07 — Verification Suite & Auto Report

---

## Phase 07 — Verification Suite & Auto Report — ✅ APPROVED (2026-12-07)

Delivered:
- `validation/suite.py`: `CheckResult`, `RefinementStudy` (observed order, Richardson estimate),
  `ProfileOverlay`, `TimeSeries`, `SuiteSettings` (full / quick), one function per check
  V1–V10, `run_verification_suite`, `with_values` (dotted-path case copy, re-validated).
- `validation/sensitivity.py`: `SensitivityParameter` (ṁ, q', h_gap, T_in),
  `sensitivity_sweep` / `sensitivity_study`, invalid and out-of-range points recorded with their
  message, normalised coefficient S = (x/(y − T_in)) ∂y/∂x.
- `visualization/verification_figures.py`: analytical overlays, log-log convergence, V8 decay,
  V10 friction factor, 2×2 sensitivity panels. Uses the object-oriented API (no pyplot);
  metadata-free PNGs are byte-identical across runs.
- `io/verification_report.py`: Markdown rendering and writing.
- `scripts/generate_verification_report.py [--quick]`: exit code 1 if any check fails.
- `docs/verification_report.md` (generated, full run) and `docs/figures/verification/*.png`
  (8 files, about 562 kB).
- `docs/theory.md` §7: observed order, Richardson estimate, V6 findings, sensitivity
  coefficient.
- Tests:
  - `tests/verification/test_v6_mesh_refinement.py`;
  - `tests/unit/validation/test_suite.py`, `test_sensitivity.py`;
  - `tests/unit/io/test_verification_report.py`;
  - `tests/unit/visualization/test_verification_figures.py`;
  - `tests/integration/test_generate_verification_report.py`.
- `tests/unit/test_architecture.py`: `validation` is now a guarded core package.

Tests:            464 passed, 1 skipped (`test_coolprop_real`: CoolProp not installed), coverage
                  99.79 % (core physics/solver coverage 99.93 %; validation 99.50 %)
Lint / types:     ruff ✅  mypy --strict ✅

Numerical checks (full run, `docs/verification_report.md`; all 25 records pass):

| Check | Expected | Got | Pass |
|---|---|---|---|
| V1 fuel parabola, peak slice | < 0.5 % | 2.0e-14 | ✅ |
| V2 clad log profile / V2b gap ΔT | < 0.5 % | 2.8e-5 / 3.5e-14 | ✅ |
| V3 coolant faces / V3b cell centres | < 0.5 % | 4.0e-14 / 1.06e-3 | ✅ |
| V4 steady energy balance | < 0.1 % | 4.1e-14 | ✅ |
| V5 transient balance, 4 scenarios (solver and independent) | < 1 % every step | ≤ 1.23e-13 | ✅ |
| V6a clad radial order, N_c = 4…32 | 2 ± 0.1 | 1.999, 2.000, 2.000 | ✅ |
| V6b fuel radial, N_f = 3…60 | exact (< 1e-10) | ≤ 1.6e-13 | ✅ |
| V6c coolant axial order (upwind), N_z = 25…200 | 1 ± 0.1 | 0.999, 1.000, 1.000 | ✅ |
| V6d coupled average fuel T vs N_z | monotone | differences 0.395, 0.197, 0.099 K (order 1.000) | ✅ |
| V6, info: Richardson error of the average fuel T at N_z = 50 | — | ≈ 0.40 K (981.17 vs 980.78 K) | info |
| V6, info: peak fuel T, N_z = 50 vs 200 | — | 1578.38 vs 1578.13 K | info |
| V7a/b time order, power step / flow step | 1 ± 0.1 | 0.977–0.995 / 0.946–1.035 | ✅ |
| V7, info: Δt 0.4/0.2/0.1 s | — | 0.895 (pre-asymptotic) | info |
| V8 uniform start → steady, 100 s / V8b fixed point | < 0.1 K | 1.25e-7 K / 9.1e-12 K | ✅ |
| V9a q''' = 0 / V9b h → ∞ / V9c h_gap → ∞ | 1e-6 / 1e-5 / 1e-5 K | 5.9e-12 / 9.4e-7 / 1.1e-6 K | ✅ |
| V10a ṁ = ρAu / V10b f_D jump / V10c warning / V10d ΔP sum | identities | 0 / 1e-12 / issued / 0 | ✅ |
| Sensitivity, h_gap: peak fuel T linear in 1/h_gap, slope q'/(2πR_f) | rel. 1e-9 | passes | ✅ |
| Sensitivity, T_in: one-for-one shift | 1e-9 K | passes | ✅ |
| Sensitivity, q': rises ∝ q' (S = 1) | rel. 1e-9 | passes | ✅ |
| Report generation, full run | — | 6.5–7 s; quick mode about 6 s | info |

Sensitivity coefficients at the reference point:

| Input | S (peak fuel T) | S (peak clad T) | S (T_out) |
|---|---|---|---|
| ṁ | −0.043 | −0.565 | −1.010 |
| q' | 1 | 1 | 1 |
| h_gap | −0.190 | 0 | 0 |
| T_in | 1 K/K | 1 K/K | 1 K/K |

The sweep rejects three points as outside the model (estimated outlet ≥ T_sat): ṁ = 0.21 kg/s
and T_in = 585.15 and 595.15 K.

Artifacts:        `docs/verification_report.md`, `docs/figures/verification/*.png` (committed);
                  `artifacts/phase-07/report_run.txt` (console log, git-ignored).

Known issues:
- **The peak fuel temperature does not converge monotonically with N_z.** It is a maximum over
  cells, so it depends on where the cell faces fall. N_z = 25 and N_z = 50 give the identical
  value, because both peak cells end at z = 0.52 L and the sine is symmetric. It is reported
  only. The difference between the default mesh and N_z = 200 is 0.25 K.
- **The default-mesh discretization error is about 0.4 K** (Richardson estimate for the average
  fuel T, first order from the upwind coolant value seen by the slices). This is small compared
  with the temperature rises, but it is not round-off.
- `ruff format .` also formats Python code blocks inside Markdown. It aligned the comments in the
  plan's code sample (cosmetic, committed).
- Still open: preset value verification (Geleta/Imran); CoolProp tested only with a fake module;
  the reference case raises the wall ≥ T_sat warning.

Deviations from plan:
- **V6d asserts the average fuel T instead of the peak fuel T.** The peak is not monotone (see
  Known issues), so asserting it would have failed for a sampling reason, not a solver error. The
  average fuel T is a smooth integral quantity and converges at order 1.000. The peak is still
  reported in the table, and the threshold (monotone) is unchanged.
- **The V1/V2/V9 slice checks use the peak slice of the coupled reference result** (its q''', h
  and T_b) instead of a separate illustrative h. The existing Phase 03 tests are unchanged.
- **More check records than planned:** the summary has 25 records, with sub-IDs V2b, V3b, V5a–d,
  V6a–d, V7a/b, V8b, V9a–c and V10a–d.
- **New field `ProfileOverlay.analytical_at_x`:** the overlay error panels use exact nodal values.
  Interpolating the dense curve showed a false 0.004 K error.
- **PNG size:** about 562 kB in total. The sensitivity figure alone is 158 kB; the plan estimated 50–100
  kB per figure.
- **Generator fix:** `main()` restores the `radtherm` log level. Without this, the integration
  test leaked log state into `test_coolprop_fallback`; the fix is a separate commit.

Reviewers:
- Mulisa T. Chali: `validation/suite.py`, `validation/sensitivity.py`, `tests/verification/test_v6_*`,
  `docs/verification_report.md` content, theory §7.
- Siyam S. Buzuneh: `visualization/verification_figures.py`, `docs/figures/verification/`,
  report layout.
- Geleta S. Jarso: V1/V2/V9 records and the h_gap sensitivity.
- Imran N. Abajebal: V3/V10 records and the ṁ/T_in sweeps (rejected points near T_sat).
- Leul A. Kassahun: `io/verification_report.py`, `scripts/generate_verification_report.py`, the
  architecture-guard change.

Next phase:       Phase 08 — 2D Engineering Visualization

---

## Phase 08 — 2D Engineering Visualization — ✅ APPROVED (2026-12-07)

Delivered:
- `visualization/style.py`:
  - Okabe–Ito palette with fixed colour roles (fuel, clad, wall, coolant, saturation, power,
    flow, reference), each with its own line style and marker;
  - `inferno` colormap;
  - `TemperatureUnit` (°C by default, K option; converted at the display boundary);
  - standard sizes, `new_figure`, `style_axes`, `line_style` and `save_png` (metadata-free).
- `visualization/snapshots.py`: `field_at` (steady field or the nearest transient snapshot),
  `axial_index` (nearest slice), `hottest_slice`.
- `visualization/engineering_plots.py`:
  - `radial_profile_figure` (fuel + gap band + clad + coolant T_b, gap ΔT annotated);
  - `axial_temperature_figure` (centreline, inner clad, wall, bulk, T_sat, peaks marked);
  - `heat_generation_figure` (q' per cell, q'_avg·F(z), wall heat flux on a second axis);
  - `pressure_figure` (p(z) from the plenum, ΔP-term bars);
  - `flow_summary_figure` (u(z), Re(z), visible regime boundaries, summary box);
  - `transient_history_figure` (ΔT from t = 0, drivers P/P₀, ṁ/ṁ₀ and T_in, per-step energy
    error).
- `visualization/temperature_map.py`: `rz_temperature_map`, with control-volume cells, a blank
  gap, a shared colour scale, isotherms and the hot spot marked.
- `utils/units.py`: `kelvin_to_celsius_array`.
- `visualization/verification_figures.py`: now uses the shared style and palette. The
  verification figures were regenerated (colours only); `docs/verification_report.md` is
  unchanged.
- `scripts/phase08_plot_gallery.py [--coarse]`: 21 PNGs (7 steady and 14 transient).
- Tests:
  - `tests/unit/visualization/conftest.py`, `test_style.py`, `test_snapshots.py`,
    `test_engineering_plots.py`, `test_temperature_map.py`;
  - `tests/integration/test_plot_gallery.py`.

Tests:            495 passed, 1 skipped (`test_coolprop_real`: CoolProp not installed), coverage
                  99.70 % (core physics/solver coverage 99.93 %; new visualization modules 98.73 %)
Lint / types:     ruff ✅  mypy --strict ✅

Checks:

| Check | Expected | Got | Pass |
|---|---|---|---|
| Plotted data equal the result arrays (radial, axial, q', q'', p, u, Re, histories) | 1e-12 | equal | ✅ |
| °C vs K curves differ by exactly 273.15 | exact | 273.15 | ✅ |
| q'_avg·F(z) reference averages to q'_avg over L (trapezoid, 200 points) | rel. 1e-3 | 17.8 kW/m | ✅ |
| ΔP bars equal friction / local / elevation / total | exact | 37.2 / 12.0 / 26.1 / 75.3 kPa | ✅ |
| r–z map: fuel and clad meshes only, gap R_f…r_ci blank, colorbar unit | structural | yes | ✅ |
| Every axis label carries a unit in parentheses (10 figures) | all | all | ✅ |
| No pyplot figures created (pure factories) | 0 | 0 | ✅ |
| Okabe–Ito colours, distinct colour and line style per quantity | exact | yes | ✅ |
| Steady-only figures reject transient results | `TypeError` | raised | ✅ |
| Gallery script, coarse mesh | 21 PNGs | 21 | ✅ |

Artifacts:        `artifacts/phase-08/*.png` (21 figures: `steady_*`,
                  `transient_{power_step,flow_step}_{history,radial,axial,map}_*`; git-ignored,
                  regenerate with `python scripts/phase08_plot_gallery.py`).

Known issues:
- **The velocity and Re plots are flat for the reference case.** With constant properties, ρ and μ
  do not change along the channel, so u and Re are uniform (Re ≈ 4.47e5). The plot is correct but
  not very informative until temperature-dependent properties (CoolProp) are used.
- The regime-boundary lines are drawn only when they are within a factor 2 of the plotted Re
  range. For the reference case none are drawn, and the summary box states "regime: turbulent".
  That drawing line is covered by a unit test of the helper, not by a full figure.
- In the transient history, the legend of the drivers panel can overlap the curves (it is placed
  automatically). This is cosmetic.
- Still open: preset value verification (Geleta/Imran); CoolProp tested only with a fake module.

Deviations from plan:
- **The top panel of the transient history shows ΔT from t = 0, not absolute temperatures.** The
  starting values are given in the legend. On one absolute axis (fuel about 1 300 °C, coolant
  about 330 °C) the transient changes were invisible.
- **The pressure bar chart's x label is "term (–)".** The unit-label test caught that the
  category axis had no unit marker.
- **The r–z heat map has no grid**, because a grid hid the colour field.
- **`snapshots.py` gained `hottest_slice`**, which the radial plot and the map share.
- **`verification_figures.save_figure` is now an alias** of `style.save_png`, and the duplicate
  Agg code was removed.

Reviewers:
- Siyam S. Buzuneh: `visualization/style.py`, `engineering_plots.py`, `temperature_map.py`, the
  gallery and its look.
- Mulisa T. Chali: `visualization/snapshots.py`, data-equality tests, and the verification-figure
  restyle.
- Imran N. Abajebal: `pressure_figure`, `flow_summary_figure` (regime boundaries, flat u/Re note).
- Geleta S. Jarso: `radial_profile_figure` (gap band, ΔT), `heat_generation_figure`,
  `rz_temperature_map`.
- Leul A. Kassahun: API shape for the GUI (`size_in`, unit toggle, `TypeError` for steady-only
  figures).

Next phase:       Phase 09 — Blueprint Engineering Drawings

## Phase 09 — Blueprint Engineering Drawings — ✅ APPROVED (2026-12-07)

Delivered:
- `visualization/blueprint/themes.py`: frozen `BlueprintTheme`. Three themes: `BLUEPRINT`
  (#0B3D91, white lines, cyan #7FDBFF dimensions, 5 mm grid), `PAPER` (white/black) and `DARK`
  (#1E1E1E, #E0E0E0, #56B4E9). `get_theme(name)`.
- `visualization/blueprint/hatching.py`: `Material` with one hatch each (UO₂ `////`, Zircaloy
  `xxxx`, water `...`, He gap blank). `hatched_patch` draws an opaque hatched fill plus an
  outline.
- `visualization/blueprint/dimensions.py`: `format_mm` (2 decimals; 3 for the gap and clad
  thickness), `linear_dimension`, `diameter_dimension` (Ø), `radial_dimension` (R),
  `leader_callout`, `centre_line` (dash-dot), `section_marker`, `scale_bar`, `break_lines`.
- `visualization/blueprint/title_block.py`: `TitleBlockInfo`, `draw_title_block` and
  `scale_text`. Fixed texts: RADTHERM, Shaggar Institute of Technology, Dept. of Nuclear
  Engineering, "Drawn by: Group 3", "EDUCATIONAL — NOT FOR CONSTRUCTION". Each sheet carries its
  drawing no. `RT-09-00k`, "Sheet k of 4", revision A, issue date, scale, units and case name.
- `visualization/blueprint/sheets.py`: A3 landscape sheets. Each view is its own axes in
  real-part millimetres, placed so that 1 real mm = scale × 1 paper mm. The four sheets:
  1. **Radial section A–A** (10:1): pellet, blank He gap, clad and water in the pitch cell. Ø
     dimensions for the pellet, clad ID and clad OD; the pitch; gap and clad callouts; centre
     lines; marker B–B; scale bar; **detail C** of the gap at 50:1 with its own dimensions.
  2. **Longitudinal section B–B** (2:1, broken view): end caps, pellet stack with pellet
     boundaries, plenum with spring, coolant channels, flow arrows. Labels: `L = 3660.00 (broken
     view)`, Ø clad OD, marker A–A, z = 0 / z = L, T_in, and T_out from the result (or "≈ …
     (estimated, energy balance)").
  3. **Subchannel unit cell** (10:1): water-hatched flow area, wetted perimeter as a thick line,
     pitch and Ø dimensions. Formula box with A = p² − π r_co², P_w = 2π r_co and D_h = 4A/P_w;
     the values come from the geometry properties.
  4. **17×17 lattice plan** (1:2, see deviations): 264 fuel positions, 24 guide tubes and 1
     instrument tube; the simulated rod highlighted and called out; 17p and p dimensions; legend
     with counts; the "visual only" note.
  - Live overlay (`overlay=True`, steady result): the drawn coolant is coloured cell by cell by
    T_b. A full-length T_b(z) strip (`inferno`, °C colorbar) is labelled "coolant temperature
    T_b(z) (1D model, not CFD)". Arrows are offset by `flow_phase` ∈ [0, 1) of the 12 mm spacing.
  - `all_sheets(...)`, `choose_scale`, `lattice_pattern`.
  - `export_sheets` writes a multi-page PDF, one SVG per sheet (text kept as text) and one PNG
    per sheet at 300 dpi, all without software/date metadata.
- `visualization/blueprint/__init__.py`: the public API.
- `scripts/phase09_blueprints.py [--out DIR] [--formats …]`: four sheets plus the overlay sheet
  in each of the three themes.
- Tests:
  - `tests/unit/visualization/blueprint/` (`conftest.py`, `test_primitives.py`,
    `test_sheets.py`; 33 tests);
  - `tests/integration/test_blueprint_export.py` (3 tests).

Tests:            531 passed, 1 skipped (`test_coolprop_real`: CoolProp not installed);
                  coverage 99.54 % (core physics/solver coverage 99.93 %; new blueprint modules
                  98.95 %).
Lint / types:     ruff ✅  mypy --strict ✅

Checks:

| Check | Expected | Got | Pass |
|---|---|---|---|
| Radial labels equal the config (Ø2R_f, Ø2r_ci, Ø2r_co, p, gap, clad) | exact strings | Ø8.19, Ø8.36, Ø9.50, 12.60, 0.084, 0.570 | ✅ |
| Changing R_f → 4.00 mm and p → 13.00 mm changes the labels on sheets 1, 3 and 4 | old gone, new present | Ø8.00, 13.00, 221.00, He gap 0.180 | ✅ |
| Subchannel box equals `flow_area_m2`, `wetted_perimeter_m`, `hydraulic_diameter_m` | exact strings | 87.878 mm², 29.845 mm, 11.778 mm | ✅ |
| Longitudinal labels: L, Ø, T_in, T_out (result) / estimated | strings | 3660.00, Ø9.50, 292.0 °C, 331.5 °C | ✅ |
| Lattice: 289 positions = 264 fuel + 24 guide + 1 instrument; 90° and transpose symmetric | counts / symmetry | yes | ✅ |
| Guide-tube, instrument and off-lattice simulated-rod positions rejected | `ValueError` | raised | ✅ |
| Distinct hatch per material on the right patches (sheets 1–3) | exact | yes | ✅ |
| Title block fields on all four sheets | strings | yes | ✅ |
| Theme colours (figure, border, dimension text, hatch); grid only on blueprint | exact | yes | ✅ |
| Paper scale: axes width / height ÷ data span = scale (all views, incl. detail 50:1) | rel. 1e-6 | equal | ✅ |
| Scale fallback: p = 25 mm → radial sheet at 5:1, stated in the title block | "Scale: 5:1" | yes | ✅ |
| Overlay strip array = T_b(°C) per cell; inlet / outlet cells = colormap ends | 1e-8 / exact | equal | ✅ |
| Arrows shift by `flow_phase` × spacing; `overlay` without result / bad phase rejected | 3.00 mm / `ValueError` | yes | ✅ |
| Section markers (B–B on sheet 1, A–A on sheet 2), dash-dot centre lines on all sheets | presence | yes | ✅ |
| No pyplot figures created | unchanged | unchanged | ✅ |
| Export: PDF 4 pages; SVG text searchable; PNG 300 dpi | 4 / text / 4960 × 3507 px | yes | ✅ |
| Re-export of SVG and PNG byte-identical | identical | identical | ✅ |
| Gallery script (pdf + svg) | 21 files | 21 | ✅ |

Artifacts:        `artifacts/phase-09/` (36 files: `sheets_{blueprint,paper,dark}.pdf`,
                  `sheets_<theme>_{1..4}.{svg,png}`, `overlay_<theme>.pdf`,
                  `overlay_<theme>_1.{svg,png}`; git-ignored, regenerate with
                  `python scripts/phase09_blueprints.py`, about 22 s).

Known issues:
- At 1:2 the lattice view is small (107 mm) and leaves white space on sheet 4.
- The radial Ø leaders cross the hatched regions, which is acceptable in drafting but busy. The
  "C" detail label sits close to its circle.
- The overlay colours only the short drawn pieces of the channel, which are almost uniform near
  the inlet and outlet. The full-length strip shows the actual T_b(z).
- Still open: preset value verification (Geleta/Imran); guide-tube layout marked VERIFY
  (Siyam/Imran); CoolProp tested only with a fake module.

Deviations from plan:
- **The lattice sheet is at 1:2, not 1:1.** 17p = 214.2 mm does not fit the 211 mm drawing height
  above the title block. The planned fallback chose 1:2, and the title block states it.
- **The PNG size is 4960 × 3507 px, not 4961 × 3508.** Matplotlib truncates 420/25.4 × 300 =
  4960.6 and 297/25.4 × 300 = 3507.9. The test checks the actual size.
- **Additions not named in the plan:**
  - a full-length T_b(z) strip on the overlay sheet, because the broken view shows only about
    50 mm of the channel;
  - the end-cap Ø dimension, placed on the top end cap;
  - `lattice_pattern`, `choose_scale` and `get_theme` as public helpers;
  - `text_above` on `linear_dimension`, for dimensions too short to hold their text (gap 0.084).
- **Plan names:** the hatch helper is `hatched_patch` (as planned). The section letters are
  assigned as the sheet titles state: sheet 1 is section A–A and carries the B–B cutting plane;
  sheet 2 is section B–B and carries the A–A cutting plane.
- `CHANGELOG.md` entry added.
- **Fix to the Phase 04 property test `test_v4_property`, at the user's request.** In the first
  test run, Hypothesis drew ṁ = 0.2 kg/s, q' = 14 409 W/m and T_in = 570 K. With those inputs
  the estimated outlet temperature reaches T_sat (617.94 K), so config validation correctly
  rejected the case and the test failed. Its ranges (up to about 636 K) include boiling cases.
  An `assume()` now keeps only inputs whose energy-balance outlet estimate is below T_sat. The
  checked property (relative error < 1e-10) is unchanged.

Reviewers:
- Siyam S. Buzuneh: themes, hatching, dimensions, title block, export, the sheets' look; the
  guide-tube table (VERIFY).
- Geleta S. Jarso: radial sheet and detail C, pellet stack and illustrative constants.
- Imran N. Abajebal: subchannel sheet and formula box, flow overlay; guide-tube table (VERIFY).
- Leul A. Kassahun: sheet API for the GUI tab (`all_sheets`, `flow_phase`, `export_sheets`).
- Mulisa T. Chali: dimension-equals-config tests.

Next phase:       Phase 10 — Realistic 3D Scene

---

## Phase 10 — Realistic 3D Scene — ✅ APPROVED (2026-12-07)

Delivered:
- `visualization/lattice.py` (new): the 17×17 pattern (`lattice_pattern`, `LatticeCell`, guide-tube
  table) moved out of `blueprint/sheets.py`. The sheets re-import it, so 2D and 3D share one
  source; the Phase 09 tests pass unchanged.
- `visualization/scene/materials.py`: frozen, validated `MaterialLook`. Presets `ZIRCALOY`,
  `UO2`, `WATER` (opacity 0.25), `HELIUM_GAP`, `STEEL`. `mesh_kwargs(look, pbr=…)` returns PBR or
  Phong `add_mesh` arguments.
- `visualization/scene/lighting.py`: key / fill / rim scene lights placed from the scene bounds;
  procedural sky-to-ground cubemap (NumPy, no download).
- `visualization/scene/quality.py`:
  - `QualityLevel` HIGH / MEDIUM / LOW, `QualitySettings`, `GLCapabilities` (parsed from VTK's
    capability report), `choose_quality`;
  - `apply_quality` steps down a level and logs a WARNING when a feature raises **or** when a
    probe render reports a VTK error (VTK only logs shader failures, it does not raise).
- `visualization/scene/assembly_context.py`: visual-only 17×17 context. 263 other fuel rods
  (merged), 24 guide tubes, the instrument tube, spacer grids (config positions, else 8
  illustrative), top and bottom nozzles. Labelled "assembly context: visual only".
- `visualization/camera/presets.py`: ISOMETRIC, TOP, SIDE, GAP_CLOSE_UP and ASSEMBLY computed from
  the scene bounds; `interpolate` / `transition` with smoothstep easing (frames for the GUI timer).
- `visualization/reactor_3d.py`:
  - pure builders: fuel, gap, clad and coolant structured grids on the true radii (display
    z = model z × axial scale); pellet stack (chamfered, segmented or one body); end caps,
    plenum and spring (illustrative);
  - temperature mapping: solver radial nodes × axial nodes [z₀, cell centres…, L] for fuel and
    clad; T_b on the faces (steady) or [T_in, cells…] (transient) for the coolant;
  - `ChannelScene`:
    - colour modes REALISTIC / THERMAL (shared fuel+clad range, coolant range, °C/K) / GLOW
      (blackbody blend above 600 °C);
    - quarter cutaway, exploded view, assembly context, Blueprint-3D toggle;
    - z-slice; axial scale 0.01–1.0;
    - transient `set_time` (arrays updated in place, ranges fixed over the run) and a VTK time
      slider;
    - camera presets (TOP is a true section: near plane just above the slice);
    - on-screen labels "computed 1.5D results, not CFD" and "axial scale 1:20 (radii true)";
    - `texts()` and `mesh(name)` for tests and accessibility.
- `scripts/phase10_render_gallery.py [--out DIR] [--quick]`: 10 views × 3 quality levels.
- `.github/workflows/ci.yml`: Xvfb + Mesa OpenGL step on Linux. Tests get GL through the
  `render_plotter` fixture (`tests/conftest.py`), which starts Xvfb if needed and **skips with
  the stated reason** if no off-screen context can be made.
- Tests (62 new):
  - `tests/unit/visualization/scene/` (materials, lighting, quality, assembly context; 24);
  - `test_camera_presets.py` (9);
  - `test_reactor_3d_geometry.py` (13; no rendering);
  - `test_reactor_3d_scene.py` (15; off-screen);
  - `tests/integration/test_render_gallery.py` (1).

Tests:            593 passed, 1 skipped (`test_coolprop_real`: CoolProp not installed);
                  coverage 99.34 % (core physics/solver coverage 100 % lines; new 3D modules
                  96–100 %: reactor_3d 99 %, quality 96 %, presets 98 %, others 100 %).
Lint / types:     ruff ✅  mypy --strict ✅

Numerical checks (reference case, 64 angular nodes):

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| True radii: max r fuel = R_f, clad = [r_ci, r_co], coolant box = ±p/2 | config | equal | max rel 2.2e-16 | ✅ (≤ 1e-12) |
| Axial extent = L × scale for 0.01, 0.05, 1.0; radii unchanged | L·s | equal | rel ≤ 1e-12 | ✅ |
| Fuel / clad point T = solver field at the cell centres; ends = end cells | T field | equal | 0 K | ✅ (≤ 1e-12 K) |
| Coolant point T at each face plane = `T_bulk_faces_K` | T_b faces | equal | 0 K | ✅ (≤ 1e-12 K) |
| Transient coolant nodes = [T_in(t), T_b cells, last cell] | arrays | equal | 0 K | ✅ |
| Slice midway between cells = linear interpolation of the field | interp. T | equal | 4.5e-13 K | ✅ (≤ 1e-10 K) |
| °C arrays = K − 273.15; fuel and clad share one range | exact | exact | 0 | ✅ |
| Glow weights: base colour at/below 600 °C, colormap end at T_max | exact | exact | 0 | ✅ |
| Cutaway: no point inside the removed +x/−y quarter (all meshes) | none | none | — | ✅ |
| Exploded: layer boxes pairwise disjoint; nested when not exploded | structural | yes | — | ✅ |
| Pellet count = ceil(3.66 / 0.0098) | 374 | 374 | 0 | ✅ |
| Pellet stack length = L × scale (float32 VTK points) | 0.183 m | 0.183 m | rel 9.1e-9 | ✅ (≤ 1e-6) |
| Assembly: 263 + 1 simulated + 24 guide + 1 instrument = 289; spacers from config | counts | yes | — | ✅ |
| `set_time`: same mesh objects and actor count, arrays = snapshot, ranges fixed | in place | yes | 0 K | ✅ |
| Camera presets: focal point inside the bounds, view-up ⟂ view | 1e-9 | yes | < 1e-9 | ✅ |
| Transition: exact endpoints, n frames, unit up, monotone easing (Hypothesis) | 1e-12 | yes | — | ✅ |
| Quality: llvmpipe / GDI / GL 3.1 → LOW; Intel GL 4.5 → requested; raising feature or probe error → step down + WARNING | rule | yes | — | ✅ |
| "not CFD" label in every mode and in Blueprint-3D | present | present | — | ✅ |
| Render smoke LOW + MEDIUM: 320 × 240 image; realistic ≠ thermal | differ | differ | — | ✅ |
| Gallery `--quick`: 10 PNGs with the expected names and size | 10 | 10 | — | ✅ |

Artifacts:        `artifacts/phase-10/` (30 PNGs, 1600 × 1200:
                  `{thermal_isometric, thermal_cutaway, realistic_cutaway, glow_cutaway,
                  gap_close_up, exploded, top_section, side_elevation, assembly_context,
                  blueprint_3d}_{high,medium,low}.png`; git-ignored, regenerate with
                  `python scripts/phase10_render_gallery.py`, about 40 s). Rendered on Intel
                  Iris Xe (OpenGL 4.5) with no VTK errors; detection kept every requested level.

Known issues:
- **No shadows at any level (see deviations).**
- **Gap close-up.** The 84 µm gap and the 0.57 mm clad are thin strips next to the fuel face. The
  view mainly shows the fuel's radial gradient. SSAO also draws a thin dark line where the two
  cut faces meet on the axis.
- **Clad colour.** The clad (≈ 320–350 °C) sits at the dark end of the shared fuel+clad scale,
  as planned. It reads as nearly black in THERMAL mode.
- **Exploded labels.** Labels are placed above the heated top and can touch the plenum and
  spring at small window sizes.
- **Not verified on Linux CI.** The Xvfb step has not run on CI yet (nothing has been pushed).
  It is verified only locally on Windows with a real GPU. If Mesa cannot create a context there,
  the render tests skip with the reason; they do not pass silently.
- Carried over: preset value verification (Geleta/Imran); guide-tube layout marked VERIFY
  (Siyam/Imran).

Deviations from plan:
- **HIGH has no shadow pass, so HIGH = MEDIUM's passes + SSAA, 96 angular nodes and chamfered
  pellets.** With VTK 9.7.2 the shadow pass fails to compile the shaders of unlit and line
  actors (the slice, Blueprint-3D edges, the highlight ring). Together with SSAO it also fails
  for every actor added after the first render, which is every toggle. Shadows only, or SSAO
  only, does not fix both. The plan's risk note expected this; the `shadows` flag remains for
  newer VTK.
- **Exploded view direction (Q3).** The approved answer was "outward along the cut bisector". Along
  the bisector the layers move toward the isometric camera and look stacked vertically. The
  layers now sit side by side along x = y (screen-right in the isometric view). The quarter cut
  of each layer still faces the camera, and the layers stay disjoint.
- **Cutaway quadrant.** The removed quarter is +x / −y (θ from 270° to 360°), so the open cut
  faces the isometric camera. Earlier drafts used +x / +y.
- **Additions not named in the plan:**
  - the TOP preset clips the near plane just above the slice, so the view is a true section
    (otherwise the upper end cap hides the slice);
  - a probe render in `apply_quality`;
  - `ChannelScene.mesh(name)` and `texts()`;
  - `SSAO_BIAS_FRACTION` (VTK's absolute default bias is far too big for a 0.2 m scene);
  - `ChannelScene.screenshot` renders the window first (before `show()`,
    `Plotter.screenshot` reuses the last frame).
- `CHANGELOG.md` entry added.

Reviewers:
- Siyam S. Buzuneh: materials, lighting, quality levels and fallback, camera presets, the scene's
  look (gallery).
- Geleta S. Jarso: fuel / clad mapping, pellet stack, glow mode.
- Imran N. Abajebal: coolant volume and T_b mapping, assembly context (spacer grids).
- Leul A. Kassahun: `ChannelScene` API for the Phase 12 GUI (`set_*`, `set_time`, `camera_to`
  frames, `mesh`, `texts`).
- Mulisa T. Chali: mapping-equals-field tests, CI Xvfb step.

Next phase:       Phase 11 — Flow Animation & "Ride the Flow"

## Phase 11 — Flow Animation & "Ride the Flow" — ✅ APPROVED (2026-12-07)

Delivered:
- `visualization/flow/velocity_profile.py`: visual cross-section profile in the wall coordinate
  η = (r − r_co)/(r_box(θ) − r_co). Turbulent and transitional cells use the 1/7 power law, laminar
  cells a parabola. Both are normalised so the subchannel area mean is 1, using exact η-moments
  and Gauss–Legendre in θ (c = 1.12692 / 1.42446 for the reference geometry).
- `visualization/flow/field.py`: `FlowField` / `FlowSnapshot`, holding only computed values.
  - Steady: the stored arrays.
  - Transient: snapshot temperatures, plus u, Re, regimes and face pressures from the solver's
    own `channel_hydraulics` on each snapshot's T_b and ṁ (Q5).
  - Travel time τ(z) = ∫dz/u is exact for the cell-wise constant u.
- `visualization/flow/particles.py`: `ParticleSystem`.
  - 200–10 000 particles (default 2 000), seeded uniformly over the subchannel; the channel
    starts full.
  - Marched in travel time, so the transit time is exact at any frame rate.
  - Recycled at the outlet; trails.
  - Optional jitter, labelled "cosmetic turbulence (not computed)", applied in turbulent cells
    only.
  - "Jump to z".
- `visualization/timeline.py`: scenario events (labels built from the scenario values) and the
  flow state FLOWING / REDUCED / STARTING / STOPPED.
- `visualization/hud.py`: `HudState` / `hud_state` / `hud_lines`, giving at the particle's z:
  - z, time in channel;
  - T_b, T_w, T_clad,max, T_fuel,CL;
  - q″, h, Re (regime), u;
  - p and ΔP so far.
- `visualization/flow/glyphs.py`:
  - near-wall band coloured by T_w(z), labelled "visual cue, not a resolved boundary layer";
  - optional pressure band;
  - velocity arrow glyphs.
- `visualization/flow_visualization.py`: `FlowAnimation`, a layer on the Phase 10 `ChannelScene`.
  - Particles coloured by T_b (coolant colormap), updated in place.
  - Playback 0.01–1× (default 0.05×, "Slow motion 20×"): play / pause / step / advance.
  - Transient clock that loops or stops; events: jump / next / previous.
  - Status line with flow state and an ṁ gauge.
  - On-screen label "Flow visualization from 1D model — not CFD".
- `visualization/camera/ride_the_flow.py`: `RideTheFlow`.
  - Camera on one particle at true axial scale (1:1), looking up the channel, tilted toward the
    rod.
  - Arrow-key and mouse look; `r` releases.
  - HUD text plus two PyVista 2D charts (position mini-map, T_b travelled).
  - Everything is restored on release.
- `visualization/camera/fly_through.py`: `FlyThroughCamera`, a free camera clamped to the coolant
  region (W/S/A/D/Q/E).
- `visualization/camera/guided_tour.py`: four stops (inlet → hottest fuel region → gap close-up →
  outlet) with eased transitions. Every number in the captions comes from the result.
- `visualization/recording.py`: `Recorder` (MP4 H.264 via imageio-ffmpeg, GIF via imageio; driven
  frame by frame), `capture_frame`, `save_png` at 1×/2×/4×.
- `visualization/flow/schematic_2d.py`: `FlowSchematic`, an animated P&ID-style matplotlib figure
  (OO API).
  - Channel gradient from T_in to T_out.
  - Dashes moving at a speed ∝ mean u.
  - Pump symbol with the flow state.
  - `draw_frame(phase)`, `set_time(t)`.
- `reactor_3d.py`: `set_coolant_visible`. The coolant volume is hidden while particles show and
  restored on `close()`.
- `scripts/phase11_flow_demo.py` (`--quick` for the integration test).
- `CHANGELOG.md` entry.

Tests: 648 passed / 1 skipped (CoolProp not installed, as before), 55 new; coverage 98.70 %
(core physics/solver 99 %).
Lint / types: ruff ✅ (check + format)  mypy --strict ✅ (104 files)

Numerical checks (reference case, full mesh):

| Check | Expected | Got | Error | Pass |
|---|---|---|---|---|
| Transit time, φ = 1 particle, 200 steps | Σ Δz/u = 0.778351 s | 0.778351 s | 5.7e-16 rel | ✅ (≤ 1 %) |
| Transit time, slowest particle (φ = 0.6444), 600 steps | (Σ Δz/u)/φ = 1.207793 s | 1.207793 s | 1.7e-14 rel | ✅ (≤ 1 %) |
| Profile area mean, 1/7 law (adaptive quadrature) | 1 | 1 | 2.2e-16 | ✅ (≤ 1e-6) |
| Profile area mean, parabola (adaptive quadrature) | 1 | 1 | 4.4e-16 | ✅ (≤ 1e-6) |
| Particle speed ratio after a ×0.8 flow step | ṁ ratio × ρ ratio per cell | same | 2.2e-16 rel (max) | ✅ (≤ 1e-9) |
| HUD T_fuel,CL / Re / q″ at the cell centres | solver arrays | same | 0 | ✅ (≤ 1e-9) |
| HUD ΔP at z = L | p[0] − p[−1] = 63 250.24 Pa | 63 250.24 Pa | 0 | ✅ (≤ 1e-9) |
| Transient HUD Re / u / p | `channel_hydraulics` on the snapshot | same | ≤ 1e-9 | ✅ |
| Particle colour | T_b interpolated at z | same | ≤ 1e-9 K | ✅ |

Frame rate (`artifacts/phase-11/fps.md`).
- Setup: off-screen, Intel Iris Xe, 2 000 particles, 1280 × 720, cutaway, isometric view.
- Statistic: median of 100 frames (particle update + render) after 5 warm-up frames.
- Glyphs and jitter are off, so these numbers are a best case; see Known issues.

| Quality | Trails off | Trails on |
|---|---|---|
| HIGH | 143.2 fps (6.98 ms) | 118.6 fps (8.43 ms) |
| MEDIUM | 200.0 fps (5.00 ms) | 122.1 fps (8.19 ms) |
| LOW | 254.6 fps (3.93 ms) | 196.8 fps (5.08 ms) |

The target is ≥ 30 fps at MEDIUM: met off-screen.

Artifacts (`artifacts/phase-11/`):
- `ride_the_flow.mp4`: 1280 × 720, 30 fps, 468 frames, one full transit at 0.05×.
- `flow_step.gif`: ×0.85 flow step, real time, 120 frames, 640 × 360. Rendered at 1280 × 720 and
  2×2 block-averaged so the on-screen text fits.
- `tour_0_inlet.png` … `tour_3_outlet.png`.
- `schematic.png`.
- `fps.md`.
- Development renders in `dev/`.

Guided-tour captions (reference case, generated):
- "Inlet: coolant enters at 292.0 °C, u = 4.70 m/s, Re = 446,751 (turbulent)."
- "Peak centreline temperature here: 1305 °C at z = 1.87 m (51 % of L)."
- "Across the 84 µm gap the temperature drops 190 K (fuel surface 564 °C to clad inner 374 °C)."
- "Outlet: coolant leaves at 331.5 °C (+39.5 K); channel pressure drop 63.3 kPa."

Known issues:
- **Frame rates are off-screen numbers.** An interactive window (vsync, a bigger window, Qt in
  Phase 12) will be slower; this was not measured.
  - The benchmark leaves glyphs and jitter off. An earlier informal run with glyphs and jitter
    on, at 900 × 700, was slower (about 35–87 fps across levels and trails) and was not
    repeated with the script.
- **GIF frame merging.** Pillow merges identical consecutive GIF frames into one longer frame.
  A GIF of a paused view therefore has fewer frames, but the same duration. MP4 is not
  affected; documented in `recording.py`.
- **Ride view.** At true scale, with the cutaway, the rod surface fills much of the ride view.
  The HUD and charts cover part of the 3D view at 1280 × 720.
- **The velocity profile and jitter are visual models,** not computed; both are labelled on
  screen. Particles do not interact with spacer grids; the 1D model has none by default.
- **Not verified on Linux CI** (nothing pushed); render tests skip with the reason when there is
  no GL context.
- **The reference case still logs the existing warning** "subcooled boiling possible" (clad wall
  619 K ≥ T_sat 617.9 K). This is outside the single-phase model and unchanged by this phase.

Deviations from plan:
- **Profile-normalisation test.** It uses an independent adaptive quadrature in (η, θ) at the
  planned 1e-6 threshold, plus a Cartesian-grid cross-check at 1e-4 (the grid's own error is
  about 1e-5).
- **The HUD shows u as the cell value** (piecewise constant, as in the solver). The other cell
  quantities are interpolated linearly between cell centres.
- **GIF resolution.** The GIF is rendered at 1280 × 720 and downsampled, because at 640 × 360
  the fixed-size on-screen text overlapped.
- **The 2D schematic has its own label** "Schematic of the 1D model, not CFD".
- **Additions not named in the plan:**
  - `FlowAnimation.refresh()`, `texts()`, `velocity_samples()`, `frame_callbacks`;
  - `RideTheFlow.hud_text()`;
  - `ChannelScene.set_coolant_visible`;
  - the wall band is hidden while riding, so the rod stays in view;
  - tour captions are wrapped at 60 characters;
  - the recorder pads odd frame sizes (H.264 needs even sizes);
  - the VTK font cannot draw "ṁ" or "→", so on-screen text uses "mass flow" and "to".

Reviewers:
- Siyam S. Buzuneh: particles, cameras, HUD, recording, the look of the demo artifacts.
- Imran N. Abajebal: velocity profile, transient u / Re / p via `channel_hydraulics`, transit-time
  checks.
- Geleta S. Jarso: guided-tour fuel and gap captions.
- Leul A. Kassahun: `FlowAnimation`, `RideTheFlow`, `Recorder`, `FlowSchematic` and timeline API
  for the Phase 12 Flow tab.
- Mulisa T. Chali: test coverage, the demo integration test.

Next phase:       Phase 12 — Desktop GUI (PySide6)

## Phase 12 — Desktop GUI (PySide6) — ✅ APPROVED (2026-12-07)

Delivered:
- `services/` (Qt-free, so the GUI reaches the core only through services):
  - `parameters.py`: one `FieldSpec` per editable field (display units, SI conversion through
    `utils.units`), `case_values` / `build_case`, and `validate`, which maps pydantic errors to
    field keys.
  - `presets.py` (`PresetService`), `types.py` (core types re-exported for the GUI).
  - `figures.py` (the 2D plot catalogue), `export_service.py` (CSV, JSON, Excel, PNG at 1/2/4×,
    blueprint PDF, full results folder).
  - `simulation_service.py`: `run(case, mode, progress, cancel)`.
- `interface/`:
  - `main_window.py`: parameter dock (preset, panel, run controls); six tabs on one shared time
    cursor; File / Export / View / Help menus; status bar; error dialogs; About dialog
    (disclaimer, "not CFD", team credits).
  - `parameters.py` (live validation, 150 ms debounce, invalid fields marked) and
    `simulation_controls.py` (Run / Pause / Resume / Cancel / Reset, progress).
  - `workers.py`: `RunController` / `SimulationWorker` on a QThread. Pause blocks inside the
    solver's progress callback; Cancel returns a partial transient result.
  - `dashboard.py` (Summary: animated schematic, metric cards, correlations, warnings),
    `plot_widgets.py`, `results_view.py` (time cursor, slider, Data Table), `blueprint_view.py`.
  - `viewer_3d.py`: interactive QtInteractor on a desktop, static off-screen fallback (labelled)
    elsewhere.
  - `flow_view.py`, `hud_overlay.py`, `timeline_bar.py`: Flow tab with playback, Ride /
    Fly-through / Guided tour, the HUD panel, the event timeline, and MP4 recording in timer
    chunks with a progress dialog.
  - `resources/` (`app.qss`, `radtherm.svg`).
- `app.py`: `radtherm-gui` sets up logging, a light Fusion palette, the stylesheet, an excepthook
  (log + dialog) and loads `pwr_reference`.
- `scripts/phase12_screenshots.py` (native platform; grabs only RADTHERM's own widgets).
- Tests: `tests/unit/services/` and `tests/gui/` (pytest-qt, offscreen), plus the extended
  architecture test.

Tests: 686 passed / 1 skipped (CoolProp not installed, as before); coverage 96 % (core
physics/solver 99 %). The GUI tests take 71 s and the full suite 131 s on this machine.
Lint / types: ruff ✅ (check + format)  mypy --strict ✅ (110 files)

Numerical / behaviour checks:

| Check | Expected | Got | Pass |
|---|---|---|---|
| display → SI → display, every spec, all 3 presets | exact | exact (==) | ✅ |
| Values rebuild the preset case | equal | equal | ✅ |
| Every editable case field has exactly one spec (all 5 scenario kinds) | complete | complete | ✅ |
| Error mapping: r_ci ≤ R_f, pitch ≤ 2 r_co, ṁ = 0, T_in ≥ T_sat | named fields | named fields | ✅ |
| Preset `low_flow` in the editors | 1e-12 rel | equal | ✅ |
| Summary cards = `ResultSummary` (formatted) | exact strings | equal | ✅ |
| Data Table rows (steady) | N_z = 50 | 50 | ✅ |
| Event loop runs during a run (0 ms timer) | ticks > 0 | yes | ✅ |
| Progress while paused (300 ms hold) | no new steps | none | ✅ |
| Cancel → partial result, `completed = False`, buttons follow the state | yes | yes | ✅ |
| Results folder from the GUI = `ExportService.results_folder` file list | names exact | equal (14 files, steady) | ✅ |
| MP4 frames = `record_frames()` (steady transit) | exact | equal | ✅ |
| Blueprint pitch 12.6 → 13.0 mm redraws the label | "13.000 mm" | present | ✅ |
| Static 3D: camera preset / cutaway change the image | differs | differs | ✅ |
| Timeline marker click → cursor at the event time | exact | equal | ✅ |
| Ride HUD panel text = `hud_lines` | exact | equal | ✅ |

Timings (this laptop, informal): steady run 0.01 s; 30 s transient (300 steps) 0.9 s; static 3D
frame about 42 ms (about 23 fps); 3D scene build about 2 s; steady results folder 3.2–3.7 s.

Artifacts (`artifacts/phase-12/`, native platform, real interactive 3D):
- `00_start.png`, `steady_1_summary.png` … `steady_6_data_table.png`.
- `steady_ride_the_flow.png`, `transient_1_summary.png` … `transient_6_data_table.png` (mass-flow
  step ×0.8 at 5 s, shown at t = 15 s), `about.png`.
- Development renders in `dev/`.

Known issues:
- **Thread code not counted by coverage.** `SimulationWorker.run` executes on a QThread that
  coverage does not trace (workers.py 82 %). It is exercised by the run / pause / cancel tests.
- **Interactive frame rate in the window was not measured.** Only the static fallback was timed.
- **Summary schematic labels can be clipped** at narrow widths ("outlet 331.5 °" in the
  screenshots); Phase 13 polish.
- **Ride the Flow camera** at 1:1 scale fills most of the view with the rod surface (Phase 11
  camera, unchanged here).
- Error wording per error type is Phase 13, as planned.

Deviations from plan:
- The Ride HUD is a Qt panel beside the 3D view, not drawn over it (an overlay on a GL widget
  does not composite reliably).
- The blueprint overlay in the GUI is static: no arrow animation, because a sheet redraw takes
  about 0.4 s.
- Fly-through is disabled in the static fallback (it needs keyboard input in the render window).
- The transient MP4 is recorded at 1× speed, so the video length equals the run time.
- 3D and Flow scenes are built lazily when their tab is shown (2 s each).
- The static fallback runs at about 23 fps, below the 30 fps animation timer.
- Additions not in the plan: a View → Temperature unit menu (°C / K) for Summary and 2D Plots;
  forcing a light Fusion palette (a dark Windows theme made the text unreadable).
- Fix made while testing: the worker thread's `quit` uses a direct connection. Before, `wait()`
  on the GUI thread blocked until its 60 s timeout. Hidden 3D tabs now ignore time-cursor
  changes until they are rebuilt (a steady scene raised on a transient time).
- `tests/unit/test_cli.py::test_gui_placeholder` checked the Phase 00 placeholder exit code,
  which this phase replaces by design. It is replaced by a check that importing `radtherm.app`
  loads no Qt; `main()` itself is tested in `tests/gui/test_main_window.py`.
- pytest filter for one third-party warning (matplotlib's Qt backend uses a deprecated Qt
  enum).

Next phase:       Phase 13 — Hardening & Polish

## Phase 13 — Hardening & Polish — ✅ APPROVED (2026-12-07)

Delivered:
- **Error reports (exit 1).** `services/errors.py` turns any exception into an `ErrorReport` (title, summary, details, hints, traceback). Each `RadthermError` subclass gets its own title and hints; `ConfigError` lists every problem; `ConvergenceError` shows the iterations, residual and tolerance. `interface/error_dialog.py` is a non-modal dialog with *Show details* and *Open log folder*. Run, export, open-case, preset and MP4 failures and the excepthook all use it, and the worker sends the report object.
- **Input-range warnings (exit 2).** `validate()` captures the `radtherm.*` WARNING records of the calling thread (`services/logs.capture_warnings`) as advisories. The parameter panel shows them in an amber line, and Run stays enabled. Result warnings also get a 15 s status-bar note.
- **Run-log viewer (exit 3).** A thread-local `run_context(run_id)` tags every log record with its run. `services/logs.py` parses the rotating log and its backups. `interface/log_viewer.py` (Help → Run log, Ctrl+L) filters by run, level and text.
- **Settings (exit 4).** `interface/settings.py`: a QSettings INI at `<user config dir>/radtherm-gui.ini`, overridable with `RADTHERM_SETTINGS_FILE`. It saves the window geometry and dock state, theme, unit, export folder, and the last preset or case file (falling back to `pwr_reference` if that file is gone). The tests and scripts always use a temporary file.
- **Profiling (exit 5).** `scripts/profile_hotspots.py` and `docs/performance.md`. No speedups were made: see Known issues.
- **Theme (exit 6).** `interface/theme.py` with a Fusion palette and a stylesheet per theme (`resources/app_dark.qss`), switched from View → Theme or Ctrl+Shift+T. It applies whatever the OS mode is. The plots and drawings keep their light faces (Q3: the Qt chrome only).
- **Shortcuts (exit 7).** `interface/shortcuts.py` is one table that drives the menu actions and the F1 dialog: Run, Pause, Cancel and Reset (new Simulation menu), tabs Ctrl+1…6, full screen, dock, log, theme. Space plays the animation only while the Flow tab has focus.
- **Stress run (exit 8).** `tests/stress/harness.py` draws Hypothesis parameters through the services. It runs steady and transient solves, exports every 5th valid draw, checks finite temperatures, T_out > T_in, energy balance and convergence, and records every outcome. `tests/stress/test_stress_short.py` runs 100 draws in the suite; `scripts/stress_run.py` runs the timed version.
- **Polish (Q6, Q7).** Schematic labels are no longer clipped (pipe moved left, labels tested at 3.8 in and 4.4 in widths). The worker QThread is traced for coverage.
- `scripts/phase13_screenshots.py`: native platform, widget grabs only, temporary settings.

Tests: 720 passed / 1 skipped (CoolProp not installed, as before); coverage 96 % (core
physics/solver 99 %). Full suite 185 s on this machine.
New tests: `tests/unit/services/test_errors.py` (7), `test_logs.py` (4), `test_advisories.py` (2),
`tests/gui/test_error_dialogs.py` (6), `test_log_and_advisories.py` (2),
`test_settings_theme_shortcuts.py` (7), `tests/stress/test_stress_short.py` (2), plus additions
to `test_logging_setup.py` and `test_schematic_2d.py`.
Lint / types: ruff ✅ (check + format)  mypy --strict ✅ (117 files)

Numerical / behaviour checks:

| Check | Expected | Got | Pass |
|---|---|---|---|
| 30-min stress run (seed 20261207, 1 681 batches) | 0 unhandled | 0 unhandled, 84 050 draws | ✅ |
| Checks on every valid draw (finite T, T_out > T_in, energy balance ≤ 1e-8, converged; transient completed) | 0 failures | 0 failures (29 356 steady, 17 932 transient runs, 5 871 export sets) | ✅ |
| Draws rejected by validation | handled `ConfigError` | 54 694, all handled | ✅ |
| Slowest valid draw (steady + transient + export) | — | 0.66 s | info |
| Short stress test in the suite (100 draws, seed 13) | 0 failures | 0 failures | ✅ |
| Every `RadthermError` subclass has its own title and hints | exact | exact | ✅ |
| Settings round trip across two windows; missing case file falls back | exact | exact | ✅ |
| Shortcut table: every entry bound, no duplicate key sequences | exact | exact | ✅ |
| Steady solve, `pwr_reference` (cProfile) | — | 0.009 s (2 Picard iterations) | info |
| 100 s transient, 1 000 steps (cProfile) | — | 1.35 s | info |
| Results-folder export of that transient (cProfile) | — | 16.7 s (Excel 11.7 s) | info |
| 3D scene build + render / 50 flow frames (off-screen, cProfile) | — | 1.84 s / 1.13 s | info |

Artifacts: `artifacts/phase-13/`: `stress.md`; `profile/*.txt` (6 tasks); `dark_summary.png`, `dark_plots.png`, `dark_3d.png`, `error_dialog.png`, `log_viewer.png`, `shortcuts_dialog.png`.

Known issues:
- About 65 % of stress draws are rejected by validation, mostly because high power with low flow reaches saturation. This is expected for independent uniform draws over the full input ranges. The 29 356 valid draws still cover the whole range of every field.
- No speedups were made (Q4: only with identical results). The results-folder export of a long transient takes about 17 s, about 12 s of it in openpyxl writing the Excel file. It runs on the GUI thread, so the window does not respond for that time. `docs/performance.md` lists three candidates for later (Excel export, per-step input checks in transient hydraulics, pellet-stack merging).
- In the convergence error dialog, the iteration / residual numbers appear twice: once in the exception message and once in the structured details.
- Correlation-choice lines are logged at WARNING, so the advisory capture only listens during `validate()`. Otherwise every run's correlation lines would look like advisories.
- The lines of the worker's trace hook itself stay unmeasured by coverage.

Deviations from plan:
- The stress harness lives in `tests/stress/harness.py`; `scripts/stress_run.py` imports it through `sys.path`.
- The short stress test uses 100 draws instead of about 50, which is still fast.
- Ctrl+R moved from the Run button to a window action in a new **Simulation** menu (Run / Pause / Cancel / Reset), so all shortcuts come from one table.
- `create_window()` now restores the saved session (last preset or case file, theme, unit, layout).
- The flow schematic's channel and pump moved left (Q6) instead of only shrinking the labels.

Next phase:       Phase 14 — Packaging, Docs & Release v1.0.0

## Phase 14 — Packaging, Docs & Release v1.0.0 — ✅ APPROVED (2026-12-07)

Delivered:
- **Frozen and installed builds find their files.** `utils/paths.py` resolves `configs/` from `RADTHERM_CONFIGS_DIR`, then the PyInstaller bundle, then the wheel's package data (`radtherm/_configs`, hatch `force-include`), then the source checkout. If none exists it raises a `ConfigError` that lists every place it tried. Logging drops the console handlers when the windowed exe has no `stderr` / `stdout`.
- **Self-test.** `RADTHERM.exe --self-test[=PATH]` (`interface/self_test.py`) opens the window, runs the steady reference case, shows every tab, exports a results folder and a 10-frame MP4, writes a JSON report and exits 0 or 1. It shows no dialogs and uses a temporary settings file.
- **PyInstaller one-folder build** (`packaging/radtherm.spec`): `dist/RADTHERM/` holds `RADTHERM.exe` (windowed) and `radtherm-cli.exe` (console), which share one `_internal/`. Also the version resource and an icon generated from the app SVG (`scripts/make_icon.py`, 7 sizes).
- **Inno Setup installer** (`packaging/installer.iss`): `RADTHERM-Setup-1.0.0.exe`. It installs per-user or for all users and shows the disclaimer page. It adds Start-menu entries (RADTHERM, RADTHERM command line, Uninstall), an optional desktop icon and an uninstaller that keeps the user's settings and logs.
- **Build and checks** (`scripts/build_release.py`, `scripts/check_frozen_build.py`):
  - one command runs icon → PyInstaller → frozen checks → ISCC → optional silent install / check / uninstall test → `artifacts/phase-14/build.md` + `build.json`;
  - the checks use a stripped environment: system PATH only, and per-user folders in a temp folder.
- **Release workflow** (`.github/workflows/release.yml`): on a `v*` tag it runs on Windows:
  - checks the tag against the version;
  - runs the gates;
  - builds and checks the installer;
  - publishes a GitHub Release whose notes are the CHANGELOG section.
- **Docs:**
  - final `README.md`;
  - `docs/user_manual.md` (12 sections; the parameter and shortcut tables are generated by `scripts/docs_tables.py`, with a `--check` mode);
  - `docs/architecture.md` (the layer diagram is drawn from the measured import edges);
  - finalized `docs/theory.md` (validity table, references);
  - regenerated `docs/verification_report.md`;
  - six GUI screenshots in `docs/figures/gui/` (`scripts/docs_screenshots.py`, widget grabs only);
  - `packaging/README.md`;
  - `CHANGELOG.md` `[1.0.0] - 2026-12-07`.
- Version 1.0.0; classifier Production/Stable.

Tests: 756 passed / 1 skipped (CoolProp not installed, as before). Coverage 96 % (core physics/solver 99 %). Full suite 235 s on this machine.
New tests (36):
- `tests/unit/test_release_files.py` (21: version consistency, icon, spec, installer, workflow including the release-notes extraction, docs links and anchors, disclaimer, no experimental-validation claim, generated tables current);
- `tests/gui/test_self_test.py` (5);
- `tests/packaging/test_wheel.py` (2, slow);
- `test_paths.py`;
- additions to `test_logging_setup.py`;
- `test_cli.py::test_run_survives_a_narrow_output_encoding`.

Lint / types: ruff ✅ (check + format)  mypy --strict ✅ (118 files)

Build and install checks (measured on this machine, Windows 11, `artifacts/phase-14/build.md`):

| Check | Expected | Got | Pass |
|---|---|---|---|
| Frozen GUI self-test (window, steady run, 6 tabs, results folder, MP4), stripped environment | all steps ok | all ok; T_out = 604.63 K; 14 files; 10 frames | ✅ |
| Frozen CLI `radtherm-cli run --preset pwr_reference --mode steady` | exit 0, 5 files | exit 0, 5 files | ✅ |
| 3D view in the frozen self-test | interactive or static fallback | interactive (Qt platform `windows`) | ✅ |
| `dist/RADTHERM/` size | — | 709 MB | info |
| `RADTHERM-Setup-1.0.0.exe` size | — | 185.1 MB (194 046 216 bytes) | info |
| Cold start, launch → window shown (first launch after the build) | — | 3.35 s | info |
| Warm start (median of 3) | — | 3.13 s | info |
| Silent per-user install | exit 0 | 42.3 s | ✅ |
| Start-menu shortcuts | 3 | RADTHERM, RADTHERM command line, Uninstall RADTHERM | ✅ |
| Installed self-test + CLI checks | pass | pass; cold start 4.14 s | ✅ |
| Silent uninstall removes the program folder and shortcuts | yes | yes / yes; 0 files left | ✅ |
| Wheel contains `radtherm/_configs` (logging + 3 presets); installed copy loads a preset | exact | exact | ✅ |
| Verification report regenerated (full) | all pass | 25 / 25 pass | ✅ |
| Manual tables match the code (`docs_tables.py --check`) | current | current | ✅ |

Build times: PyInstaller 9 min 17 s for the first build, 5 min 08 s for the rebuild; Inno Setup compile 144 s.

Artifacts: `artifacts/phase-14/build.md` and `build.json` (the build report with the full self-test JSON); `dist/installer/RADTHERM-Setup-1.0.0.exe` (not tracked); `docs/figures/gui/*.png`.

Known issues:
- One earlier check, right after a build, measured a **24.8 s** cold start. This is probably the antivirus scanning the new files the first time. The later measurements were 3.35 s (dist) and 4.14 s (installed). A first launch after a reboot or a fresh install may be slower than these numbers.
- The "clean machine" is approximated by a stripped environment on this development machine. The build was not run on a separate clean Windows VM.
- `release.yml` has not run on GitHub: it runs only when a `v*` tag is pushed, and nothing is pushed (Q10). Its structure and the release-notes extraction are covered by unit tests.
- The installer and the exes are not code-signed, so Windows SmartScreen will warn on first run.
- The 709 MB install folder is dominated by VTK, Qt and SciPy.
- Unchanged from Phase 13:
  - exporting a results folder for a long transient takes about 17 s on the GUI thread;
  - the preset source citations (Todreas & Kazimi) are still marked pending.

Deviations from plan:
- The console exe is named `radtherm-cli.exe`, not `radtherm.exe`: Windows file names are case-insensitive, so it would clash with `RADTHERM.exe`.
- The spec also excludes `mypy` / `mypyc`. PyVista's optional mypy plugin probe crashed the frozen GUI exe with a missing mypyc module (the traceback you reported).
- `cli.py` now replaces characters the output encoding cannot print. The frozen CLI crashed printing "≥" to a cp1252 pipe. A regression test was added.
- Installer compression is `lzma2/max` with a separate LZMA process: `ultra64` ran out of memory in ISCC on this machine.
- `FlowView.start_recording` got an optional `n_frames` argument (used by the self-test's 10-frame MP4).
- `hatchling` was added to the `[dev]` extra so the wheel test can build without isolation.
- README states the version in text instead of a badge.
- Added `tests/packaging/__init__.py`, `scripts/docs_tables.py` and `scripts/docs_screenshots.py`.
- Warm starts: the median of 3, not 5.
- No installer wizard screenshots (silent install only).

Next phase: after APPROVED, merge and tag `phase-14` and `v1.0.0` locally (no push); then the v2.0 Power Plant add-on on `feature/plant3d` (`docs/plant/PLAN.md`, GO already given).

## Phase v2.0 — Power Plant add-on (M1–M10) — ✅ APPROVED (2026-12-08)

Delivered:        The v2.0 Power Plant add-on on `feature/plant3d` (details per milestone in
                  `docs/plant/PROGRESS.md`): lumped plant model with point kinetics, decay heat
                  and simplified trips (educational); Panda3D plant world (mirror view by default,
                  full screen, quality presets, .bam model cache, draw thread); control room,
                  scenarios, guided tour; docs (`docs/plant/*.md`, generated verification
                  report); version 2.0.0, PyInstaller bundle and `RADTHERM-Setup-2.0.0.exe`.
Tests:            1252 passed, 1 skipped (environment-conditional) / 1253; coverage 96 %
                  (core physics/solver coverage 99 %)
Lint / types:     ruff ✅  (format ✅)  mypy --strict ✅
Numerical checks:
| Check | Expected | Got | Pass |
|---|---|---|---|
| Plant numerical verification report (`docs/plant/verification_report.md`) | all rows pass | 23 / 23 | ✅ |
| Scene load, cached assets, worst quality | ≤ 10 s | 2.5 s | ✅ |
| RAM, plant world + session (peak working set) | ≤ 2 GB | 0.87 GB | ✅ |
| Physics worker at 10× (CPU per 60 Hz frame) | ≤ 5 ms | 2.23 ms | ✅ |
| Hot-rod chunk (1 s plant time), median of 3 | ≤ 300 ms | 10 ms | ✅ |
| fps, Low, 1920×1080, worst zone (assembly), p50 | ≥ 30 | 26 | ❌ |
| p95 frame, Low, worst zone (assembly) | ≤ 50 ms | 78.6 ms | ❌ |
| Frozen app self-test incl. plant scenario and 3D view | pass | pass | ✅ |
| Silent install / installed cold start / uninstall leaves files | exit 0 / — / 0 | 43.0 s / 4.27 s / 0 | ✅ |
Artifacts:        artifacts/plant/perf.md, artifacts/plant/release/build.md + build.json,
                  artifacts/plant/m1 … m9, dist/installer/RADTHERM-Setup-2.0.0.exe (not tracked)
Known issues:     Low budgets above fail in the assembly zone on the Iris Xe at full 1920×1080
                  (other zones pass; the app renders Low at half resolution); Medium/High run at
                  7–8 fps there; concrete/paint blotches; no text-to-speech; installer 227 MB
                  (830 MB installed), not code-signed; embedded 3D view stays opt-in (black on this
                  desktop); High ≥ 60 fps on a discrete GPU not measurable here.
Deviations from plan: listed per milestone in `docs/plant/PROGRESS.md`; M10 adds the Panda3D
                  draw thread, mirror-by-default, the full-screen window and the LOD-scale fix.
Next phase:       After APPROVED: merge `feature/plant3d` into `main` with `--no-ff`, tag `v2.0.0`
                  locally (no push).
