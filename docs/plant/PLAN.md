# RADTHERM v2.0 — Power Plant add-on ("RADTHERM PLANT") — PLAN

**Status:** EXECUTE (`GO` with the proposed defaults Q1–Q13, 2026-12-07; Phase 14 approved and merged first)
**Branch (on GO):** `feature/plant3d`, from `main` *after* Phase 14 (v1.0.0) is approved and merged
**Release target:** RADTHERM 2.0.0
**Owners (review):** Leul A. Kassahun (integration, runtime, Qt embedding, packaging) · Geleta S.
Jarso (kinetics, reactivity, decay heat, core thermal, hot-rod adapter) · Imran N. Abajebal (RCS,
pumps, pressurizer, SG, turbine, condenser) · Mulisa T. Chali (integrator, PV1–PV10, scenarios)
· Siyam S. Buzuneh (Panda3D world, assets, navigation, interaction, tour, docs)

> Generic educational PWR — simplified model — not for operator training or safety analysis.

---

## 0. Where the project stands, and sequencing

- Phases 00–13 are approved and merged. **Phase 14 (Packaging, Docs & Release v1.0.0) is in
  EXECUTE** on `phase/14-release`. The installer, self-test and docs are built; the frozen-build
  checks are being completed. Nothing is pushed.
- The add-on extends the v1.0.0 packaging (spec, installer, self-test, release workflow). It
  should therefore start from `main` **after** Phase 14 is `APPROVED` and merged (Q2).
- This plan was written from the `phase/14-release` working tree. It is committed to
  `feature/plant3d` as that branch's first commit.

## 1. Audit of the existing code

### 1.1 Reused as is (public API only)

| Existing module | Used for |
|---|---|
| `config` (`RadthermCase`, loader, presets, pydantic + TOML) | the hot-rod case; the pattern for the new plant config models |
| `solver.transient.TransientSolver.solve(case, initial_state=…, progress, cancel)` | advancing the hot rod in chunks (restart from the last `FieldState`) |
| `solver.steady` / `services.SimulationService.run_steady` | the hot rod's initial state; PV8 |
| `domain` (`FieldState`, `TransientResult`, `SteadyResult`, `Mesh`) | hot-rod results passed to the rod scene |
| `physics.saturation` (IAPWS-IF97 T_sat) | SG secondary and pressurizer saturation |
| `physics.properties` (constant / CoolProp providers) | primary-coolant properties at the lumped nodes |
| `visualization.reactor_3d.ChannelScene`, `interface.viewer_3d`, `interface.flow_view` (Ride the Flow) | level 5, "Enter fuel rod" (PyVista; unchanged) |
| `utils` (exceptions, logging with run IDs and `run_context`, units, paths) | everything |
| `services.errors.describe` / `interface.error_dialog` | friendly dialogs for plant errors |
| `interface.settings` (QSettings INI), `interface.theme`, `interface.shortcuts` | plant settings (quality preset, last camera), themes, shortcuts |
| `interface.self_test` | extended with plant steps (below) |
| `packaging/` (spec, installer, `build_release.py`, `check_frozen_build.py`), `release.yml` | extended for Panda3D, shaders and assets; version 2.0.0 |

### 1.2 Extended (additive changes; the ADR column needs your approval, §11 Q3)

| Existing item | Change | ADR |
|---|---|---|
| `config/scenarios.py` (`Scenario` union) | **new scenario kind `tabulated`**: piecewise-linear time series of power factor G(t), mass-flow factor and inlet temperature, used by the hot-rod adapter. The existing kinds and their behaviour are unchanged. | **ADR-0002** |
| `physics/boundary_conditions.py`, `physics/heat_generation.power_factor` | evaluate the `tabulated` kind (interpolation). The other branches are untouched. | ADR-0002 |
| `utils/exceptions.py` | `PlantError(RadthermError)` → `PlantConfigError`, `PlantRuntimeError`, `PlantRangeError` (additive) | — |
| `cli.py` | `radtherm plant run --scenario X --out DIR` and `radtherm plant list` (new sub-commands; `run` is unchanged) | — |
| `interface/main_window.py` | a **"Power Plant" tab** (the 7th, after Data Table), a **Plant** menu, the plant settings; `closeEvent` stops the plant runtime | **ADR-0003** |
| `interface/shortcuts.py` | `Ctrl+7` for the new tab (the table drives the menus and the F1 dialog) | ADR-0003 |
| `tests/gui/test_main_window.py` (tab-name list), the shortcuts test | **existing tests that must change**: the tab list gains "Power Plant", and the `Ctrl+1…6` range becomes `Ctrl+1…7` | **ADR-0003** |
| `tests/unit/test_architecture.py` | new layering rules for `plant/` and `plant3d/` (§2.2); the existing rules are unchanged | — |
| `interface/self_test.py` | extra steps: plant runtime start, 10 s at 1×, Panda3D off-screen frame, hand-off | — |
| `packaging/radtherm.spec`, `installer.iss`, `release.yml`, `ci.yml`, `pyproject.toml` | Panda3D, simplepbr shaders and assets; `[plant]` extra; `-m gpu` marker; LFS checkout; version 2.0.0 | — |

### 1.3 New

`src/radtherm/plant/`, `src/radtherm/plant3d/`, `src/radtherm/interface/plant/`,
`src/radtherm/services/plant_service.py`, `configs/plant/`, `assets/plant/`, `tools/assets/`,
`tests/plant/`, `docs/plant/`.

### 1.4 Gaps found

1. **The transient solver has no time-varying boundary input from outside.** Its G(t), ṁ(t) and
   T_in(t) come only from the four scenario kinds (step / ramp). The `tabulated` kind (ADR-0002)
   closes this gap. Restarting from a `FieldState` already works (`initial_state=`). No solver
   code is copied or rewritten.
2. **Hot-rod saturation.** The rod model is single-phase and rejects a saturated outlet. With
   realistic hot-channel factors (F_ΔH ≈ 1.45–1.65) the hot rod's outlet reaches about
   344–351 °C, at or above T_sat = 344.8 °C at 15.5 MPa, and is rejected. See §4.6 and Q5.
3. **Reference values differ slightly from `pwr_reference`.**
   - Average linear heat rate: 3 411 MWt / (193 × 264 rods × 3.66 m) = **18.29 kW/m**, against
     17.8 kW/m in `pwr_reference`.
   - Flow per rod: **0.323–0.341 kg/s** (5.5 %–0 % bypass), against 0.300 kg/s in
     `pwr_reference`.
   - The plant config states the numbers. `pwr_reference` stays unchanged, because existing
     tests and the verification report use it. See Q6.
4. **Layering.** Under ADR-0001 the GUI reaches the core only through `services`, so the Qt
   side gets a `services/plant_service.py` facade. Your folder tree puts `embed_qt.py` and
   `handoff.py` in `plant3d/`, but both need Qt, so they move to `interface/plant/` and
   `plant3d/` stays Qt-free (§2.2). This is a deviation from your tree, for the layering rule.
5. **No Blender on this machine.** Assets come from Python ("assets as code", §6). Blender
   scripts are optional (Q7).
6. **GPU here: Intel Iris Xe (integrated), 16 GB RAM.** The Low / Medium budgets can be measured
   here; "≥ 60 fps High on a mid-range GPU" cannot be (Q8).
7. **Installer size.** The v1.0.0 one-folder build is already **716 MB** on disk (Qt, VTK,
   SciPy, ffmpeg). Panda3D (~60–90 MB) and assets (≤ 300 MB budget) will add to it. The 2.0.0
   installer size is measured and reported, not promised.

## 2. Architecture

### 2.1 Packages

```
src/radtherm/
├── plant/            pure Python + NumPy/SciPy: model, integrator, runtime, scenarios (no Qt, Panda3D, PyVista)
├── plant3d/          Panda3D only: world, systems, navigation, interaction, tour (no Qt; reads PlantState)
├── services/plant_service.py   facade used by the GUI and the CLI (runtime, commands, scenarios, export)
└── interface/plant/  Qt: plant_view (embedding), operator_console, mimic_diagram, annunciator,
                      trends (pyqtgraph), scenario_panel, handoff (switch to the PyVista rod view)
```

### 2.2 Import rules (added to `tests/unit/test_architecture.py`)

- `plant/` must not import PySide6, panda3d, pyvista, vtk, matplotlib, `plant3d`, `interface`,
  `visualization` or `services`. Its only link to the existing core is `plant/hot_channel.py` →
  `radtherm.solver` / `radtherm.config` / `radtherm.domain` (public API).
- `plant3d/` must not import PySide6, pyvista or `interface`, and from `plant/` only
  `plant.state`, `plant.commands` and `plant.config` (it never computes physics).
- `interface/plant/` reaches the plant only through `services.plant_service` (ADR-0001).

### 2.3 Runtime and threading

```mermaid
flowchart LR
  ui["Qt UI (operator console, tabs)"] -- "Command objects" --> q[("command queue")]
  q --> rt["PlantRuntime (worker QThread → plain thread in plant/)"]
  rt -- "PlantState (frozen) every step" --> bus[("StateBus: latest + ring buffer")]
  bus --> p3d["plant3d renderer (Panda3D, interpolates two snapshots)"]
  bus --> ui
  rt -- "1–2 Hz sim time" --> hc["hot_channel adapter → TransientSolver (chunks)"]
```

- Fixed physics step **Δt = 20 ms sim time**. Time control: pause, 1×, 2×, 5×, 10×, 60×, step.
  At 60× the worker runs 3 000 steps per wall second; it is profiled in M2 (budget ≤ 5 ms of
  CPU per wall frame at 10×).
- **StateBus:** lock-protected latest snapshot plus a ring buffer (trends, at least 1 h at 1 Hz).
  Readers never block the writer for longer than a copy of references.
- **Commands** (frozen dataclasses): `SetRodBankMode`, `MoveRodBank`, `SetRCP`, `SetLoadSetpoint`,
  `SetPressurizerHeaters`, `SetSpray`, `SetFeedwaterMode`, `ReactorTrip`, `AckAlarm`,
  `ResetAlarm`, `SetTimeScale`, `Pause`, `Step`, `SaveState`, `LoadState`. Each is either
  reversible (it has an inverse command and an undo entry) or needs confirmation (`ReactorTrip`,
  `SetRCP(off)`, `LoadState`).
- **The hot rod** runs on its own worker thread. Every 0.5–1 s of sim time it receives a
  `tabulated` boundary history from the bus and returns peak fuel / clad temperatures and the
  T(r,z) fields; the next chunk starts from the last `FieldState`. The renderer never waits for
  it.
- The Panda3D task manager is driven by a `QTimer` (16 ms) inside the "Power Plant" tab; at most
  one 3D engine draws in a given widget (PyVista keeps the rod views).

### 2.4 Technology confirmation (checked on this machine, 2026-12-07)

| Package | Version available for Python 3.13 / Windows |
|---|---|
| panda3d | 1.10.16 |
| panda3d-simplepbr | 0.13.1 |
| panda3d-gltf | 1.3.0 |
| pyqtgraph | 0.14.0 |
| pyttsx3 | 2.99 (optional, offline TTS through SAPI5 / eSpeak) |
| git-lfs | 3.7.0 installed |
| Blender | **not installed** |

These are new dependencies in the `[plant]` extra; the Windows build installs `[plant]`. Without
the extra, the Power Plant tab shows an explanation instead of the 3D view, and v1 features are
unaffected.

## 3. Milestones (executed in order, no approval stops; checkpoint = tests that must pass)

| # | Delivers | Checkpoint |
|---|---|---|
| M1 | Scaffold: `plant/`, `plant3d/`, `interface/plant/`, `[plant]` extra, `.gitattributes` (LFS), CI changes, ADR-0002/0003/0004 (embedding); empty Power Plant tab; **spike**: Panda3D in the tab via `setParentWindow(int(winId))` + `QTimer`, simplepbr with shadows, a `.glb` loaded, 1 000 instanced cylinders, procedural-asset export to `.glb`; fallback = a separate Panda3D window on the same bus | existing suite green; smoke tests; spike fps logged to `artifacts/plant/m1_spike.md`; embedding works or the fallback is documented (**stop and ask** if neither works after 3 attempts) |
| M2 | Plant model core: config, state, commands, integrator, runtime + bus, point kinetics (6 groups + 1-group), reactivity, decay heat, core thermal, **hot-channel adapter** (ADR-0002 `tabulated` scenario) | PV2, PV3, PV4, PV5, PV8; coverage `plant/` ≥ 90 % |
| M3 | RCS loops (4), pumps, pressurizer, SGs, turbine-generator, condenser, cooling tower, feedwater | PV1, PV6, PV10 |
| M4 | Control (rods auto/manual on T_avg program, pressurizer, SG level, load), protection (trips), annunciator; 9 scenarios (TOML); `radtherm plant run` CLI with CSV | PV7, PV9; all scenarios run headless |
| M5 | Asset pipeline (assets as code, §6): every component at 3 LODs with PBR materials; `manifest.toml`; turntable gallery | every manifest entry loads; polycounts within budget |
| M6 | World and systems in 3D: site, containment interior, vessel cutaway (193 instanced assemblies), assembly 17×17, secondary side; live visual mapping | off-screen renders per zone; visual values equal state values (tested) |
| M7 | Navigation: orbit / fly / walk (capsule collision), teleport, minimap, breadcrumbs, five zoom levels, **"Enter fuel rod" hand-off** to the existing PyVista rod scene and Ride the Flow, "Back to plant" | walk bounds; transitions; the rod scene receives exactly the hot-channel state; the camera is restored |
| M8 | Interaction: picking, hover outline, info cards (with "illustrative" badges), callout labels, capped cutaways, x-ray, system highlight | every pickable has a card; card values equal state |
| M9 | 3D control room, Qt operator console, annunciator, mimic, trends, scenario panel, event log (CSV), guided tour (captions from live values, optional TTS, MP4 export) | pytest-qt: trip → rods drop → power falls; RCP stop → coastdown in the trends; tour MP4 exported |
| M10 | Hardening: quality presets + GPU probe, budgets, settings persistence, splash and watermark, installer 2.0.0, self-test with plant steps, user guide, plant model doc, verification report, README, CHANGELOG | full suite green (existing + plant); installed build launches here with a stripped environment; old tabs and the Power Plant tab work |

After each milestone: its tests, Conventional Commits, and a 3–5 line note in
`docs/plant/PROGRESS.md` plus one line in `docs/PROGRESS.md`.

## 4. Plant model (simplified, lumped-parameter; all SI internally)

### 4.1 Reference values — `configs/plant/generic_4loop_pwr.toml`

Every value carries a source comment (Todreas & Kazimi Vol. I; the generic Westinghouse 4-loop
technology manual; or "derived" with the formula). **The team must verify these values**; the
report will say so.

| Quantity | Value | Note |
|---|---|---|
| Core thermal power | 3 411 MWt | |
| Electrical output | ≈ 1 150 MWe (η ≈ 0.337) | derived |
| Loops | 4 | |
| RCS pressure | 15.5 MPa | = `pwr_reference` |
| T_cold | 292 °C | = `pwr_reference` T_in |
| T_hot | ≈ 325–327 °C | derived: ΔT = Q/(W c_p) ≈ 34.4–35.6 K for c_p 5.7–5.5 kJ/(kg·K) |
| Total RCS flow | 17 400 kg/s (4 × 4 350) | |
| Core bypass | 5.5 % (configurable) | → 0.323 kg/s per rod |
| Assemblies / rods | 193 × 17×17 (264 fuel rods, 25 guide/instrument tubes) | 50 952 rods |
| Rod geometry | = `pwr_reference` (R_f 4.096 mm, r_ci 4.18, r_co 4.75, pitch 12.6, L 3.66 m) | |
| Average q' | 18.29 kW/m | derived (vs 17.8 in `pwr_reference`, Q6) |
| SG secondary | 6.9 MPa saturated (285 °C) | |
| Condenser | 5 kPa (≈ 33 °C) | |
| Kinetics | β_i, λ_i for U-235 (6 groups, Keepin), Λ = 2 × 10⁻⁵ s | |
| Feedback | α_D ≈ −2.5 pcm/K, α_M ≈ −20 pcm/K (BOL-like, configurable) | |

### 4.2 Reactor core

- **Point kinetics (eq. P1–P2):**
  dn/dt = ((ρ − β)/Λ) n + Σ λ_i c_i ,  dc_i/dt = (β_i/Λ) n − λ_i c_i  (i = 1…6, or 1 group).
- **Reactivity (eq. P3):** ρ = Σ_banks ρ_bank(z_b) + α_D (T_f − T_f,0) + α_M (T_m − T_m,0) + ρ_ext.
  The integral bank worth is an S-curve, ρ_bank(x) = W_b [x − sin(2πx)/(2π)], with x the
  fraction inserted. A trip inserts all banks over the drop time t_drop (≈ 2 s; linear in x as a
  simplification, documented).
- **Decay heat (eq. P4):** an N-group exponential model, P_d/P_0 = Σ a_j (1 − e^{−λ_j T_op}) e^{−λ_j t},
  with groups fitted to the **ANS-5.1-1979 simplified curve** (the fit and its error are
  documented). Alternative: Way–Wigner, P_d/P_0 = 0.0622 [t^−0.2 − (t + T_op)^−0.2] (Q9).
- **Core thermal (eq. P5–P6):** a lumped fuel node, M_f c_f dT_f/dt = P − (T_f − T_m)/R_fm, and a
  lumped moderator node, M_m c_m dT_m/dt = (T_f − T_m)/R_fm − W c_p (T_out − T_in), with
  T_m = (T_in + T_out)/2.
- **Hot rod (adapter).** P_rod(t) = P_core(t)/N_rods × F_ΔH (radial-axial factors from config);
  ṁ_rod = W_core (1 − bypass)/N_rods; T_in = the core inlet node; p = the pressurizer pressure.
  These are converted into a `RadthermCase` with a `tabulated` scenario and advanced in chunks
  with `TransientSolver.solve(initial_state=last)`. **If the solver raises `PhysicsRangeError`
  (saturation), the adapter freezes the last valid rod state and raises an annunciator
  "hot rod outside single-phase model" while the plant model continues.**

### 4.3 Reactor coolant system (4 loops)

- Per loop: hot leg → SG primary (two nodes: inlet / outlet plena lumped with the tube volume) →
  cold leg → RCP → vessel downcomer / lower plenum → core.
- **Transport delays** as plug-flow buffers with residence time τ = M/W, updated by the flow.
- **Pump (eq. P7):** head H = a_0 s² + a_1 s Q + a_2 Q² (homologous, speed s), momentum
  I dW/dt = Σ ΔP_pumps − K W|W|. **Coastdown after a trip (eq. P8):** w(t) = w_0/(1 + t/τ),
  which follows from I dw/dt = −k w² with τ = I/(k w_0). It is the analytical reference for PV6.
- **Pressurizer (eq. P9):** a lumped two-region (steam / liquid) model at saturation,
  dP/dt = (∂P/∂U)(Q_heaters − Q_spray + h_surge ṁ_surge) + (∂P/∂V)(−V̇_surge). Surge from coolant
  thermal expansion: V̇_surge = Σ M_k β_k dT_k/dt / ρ.

### 4.4 Secondary side

- **SG (eq. P10):** Q = U A ΔT_lm, with ΔT_lm = (T_hot − T_cold)/ln((T_hot − T_s)/(T_cold − T_s)),
  T_s = T_sat(p_s). Secondary mass and energy: lumped inventory → narrow-range level from the
  liquid volume (with a simplified swell term).
- **Turbine-generator (eq. P11):** P_e = ṁ_steam Δh η; the governor valve opening follows the load
  setpoint with a ramp-rate limit; rotor speed is synchronous (visual) unless tripped (coastdown).
- **Condenser + cooling tower (eq. P12):** Q_rej = ṁ_steam (h_exhaust − h_f,cond); plume
  intensity = Q_rej/Q_rej,100 % (visual mapping only).
- **Feedwater:** a PI level controller on the SG level; manual / auto.

### 4.5 Control, protection and alarms

- **Rod control:** manual bank in / out, or auto on the T_avg program (T_avg,ref linear in
  turbine load), with a deadband and a stepping rate.
- **Pressurizer pressure:** proportional heaters, spray above the setpoint.
- **Trips** (setpoints in config): high flux (109 %), high / low pressurizer pressure, low RCS
  flow (90 % of loop flow), high T_avg, a simplified overtemperature ΔT, turbine trip → reactor
  trip, manual. Each has a delay; the first trip is recorded as first-out.
- **Annunciator:** priority, first-out, acknowledge, reset (reset only if the condition cleared).

### 4.6 Integrator — choice and justification

The kinetics are stiff (prompt time Λ/β ≈ 3 ms, much shorter than Δt = 20 ms), so explicit
Euler / RK4 would be unstable or would need a much smaller step.

- **Chosen: fixed-step, linearly implicit (backward) Euler.** The kinetics + precursors form a
  small linear system per step (7×7, solved directly). The thermal-hydraulic nodes are linearized
  around the previous state (properties lagged one step, as in RADTHERM's transient solver). This
  is L-stable and deterministic (fixed real-time step), and first order. PV7 checks the
  first-order trend.
- **Rejected:** SciPy `solve_ivp(BDF)` per frame, because of its variable cost and step, and the
  hard-to-bound wall time for real time. It is still used **offline** in the tests as the
  high-accuracy reference for PV3 / PV7.

### 4.7 Plant-model verification (`tests/plant/verification/`)

| ID | Check | Pass |
|---|---|---|
| PV1 | steady heat balance at 100 / 75 / 50 %: core = Σ SG = turbine input; P_e = η × turbine input | < 0.5 % |
| PV2 | one-group prompt jump P⁺/P₀ = β/(β − ρ), measured at t ≫ Λ/(β − ρ) and t ≪ the stable period | < 1 % |
| PV3 | stable period vs the one-group inhour equation, after the prompt transient | < 2 % |
| PV4 | ρ = 0 → constant power over 1 h of sim time | drift < 0.1 % |
| PV5 | decay heat: the integrated groups vs the chosen correlation over 10 s–1 h | < 1 % |
| PV6 | pump coastdown vs w₀/(1 + t/τ) | < 1 % |
| PV7 | time-step convergence (Δt = 40 / 20 / 10 / 5 ms) | first-order trend, reported |
| PV8 | hot channel through the adapter at 100 % steady = a standalone RADTHERM steady run with the same inputs | < 0.1 K |
| PV9 | scenario trends: trip → power < 10 % in 5 s; loss of flow → low-flow trip; load ramp → T_avg follows the program | all pass |
| PV10 | RCS + pressurizer mass and energy conservation, closed system | < 0.5 % |

## 5. 3D world (Panda3D)

- **Five zoom levels:** site → containment → vessel cutaway → fuel assembly → single rod. Level
  5 hands off to the existing PyVista rod scene and Ride the Flow with the latest hot-rod
  `TransientResult`. The info cards and the rod scene read the same object, so they show the same
  temperatures (tested).
- **Secondary areas:** SG cutaway (U-tubes, plena, separators), turbine HP / LP cutaway with the
  rotor speed from state, generator, condenser, feedwater pumps, main steam lines.
- **Visual mapping** (driven only by `PlantState`): pipe colours on a blue → red temperature
  colormap (or realistic materials); flow particles with speed ∝ mass flow (stopped pumps → stopped
  particles); core glow ∝ assembly power (radial power map × core power, fading with decay heat);
  rod clusters at bank position; RCP and turbine rotation; plume; alarm beacons.
- **Navigation:** orbit / fly / walk (WASD, mouse look, jump / crouch, stairs, capsule
  collision), teleport menu, clickable minimap, breadcrumbs, Up-one-level key, smooth
  transitions.
- **Interaction:** hover outline, info cards (name, 2–3 educational sentences, live values,
  sparklines, Focus / Cutaway / Show in mimic; an **"illustrative" badge** when a value is not
  computed), callout labels with leader lines, capped clip-plane cutaways (vessel, SG,
  pressurizer, turbine, containment quarter), x-ray, system highlight.
- **Honesty labels:** splash, About and a 3D corner watermark — *"Generic educational PWR —
  simplified model — not for operator training or safety analysis."* Scenario plots are
  labelled "simplified educational transient".

## 6. Assets (assets as code)

No Blender here (Q7). Assets are **generated by Python** (`tools/assets/*.py`) from parametric
primitives (lathe, extrude, sweep along a path, boolean-free cutaways by construction). They are
written to `.glb` with 3 LODs and PBR materials (base colour, metallic-roughness, normal where
useful) and run headless. Blender scripts (`tools/blender/`) are added only if you install
Blender (Q7). No third-party assets are planned; any would be CC0 / CC-BY, recorded in
`assets/plant/ASSETS_LICENSES.md`. Generated `.glb` files are reproducible from the code, so
**only the generator code is committed** and the build regenerates the assets; Git LFS is set up
for textures / HDRI if any are added.

| Asset | LOD0 / LOD1 / LOD2 triangles (budget) | Instancing |
|---|---|---|
| Terrain tile (site) | 60k / 15k / 4k | |
| Containment (dome, cylinder, quarter-cut caps) | 25k / 8k / 2k | |
| Turbine hall, auxiliary, fuel buildings | 20k / 6k / 1.5k each | |
| Natural-draft cooling tower (×2) | 12k / 4k / 1k | yes |
| Switchyard transformer / pylon / line span | 6k / 2k / 0.5k each | yes (pylons, insulators) |
| Reactor vessel + head + CRDM forest (cutaway) | 60k / 20k / 5k | CRDMs instanced |
| Fuel assembly (17×17, grids, nozzles) | 40k / 8k / 0.5k (box) | 193 instances |
| Fuel rod (single, level 4) | 2k / 0.6k / 0.1k | 264 per assembly |
| Steam generator (U-tube cutaway) (×4) | 50k / 15k / 3k | yes |
| RCP (×4) | 15k / 5k / 1k | yes |
| Pressurizer (cutaway) | 15k / 5k / 1k | |
| Piping (hot / cold / crossover legs, main steam) | 30k / 10k / 2k | per loop |
| Turbine HP / LP + generator (cutaway, rotor separate) | 60k / 20k / 5k | |
| Condenser, feedwater pumps | 15k / 5k / 1k each | |
| Control room (consoles, panels) | 30k / 10k / 2k | |
| Walkways, stairs, grating | 20k / 6k / 1k | instanced grating |

Total on screen (Low): ≤ 1.5 M triangles; ≤ 1 500 draw calls (High), ≤ 600 (Low). Assets on
disk ≤ 300 MB (expected far less, because they are generated).

## 7. Performance budgets

| Item | Budget | Measured where |
|---|---|---|
| fps, Low, 1080p, integrated GPU | ≥ 30 (p50), p95 frame ≤ 50 ms | here (Iris Xe) |
| fps, Medium, 1080p | reported | here |
| fps, High, 1080p, mid-range GPU | ≥ 60 | **not measurable here** (Q8): reported for Iris Xe only |
| RAM (whole app, plant tab open) | ≤ 2 GB | here |
| Scene load (site level) from SSD | ≤ 10 s | here |
| Physics worker at 10× | ≤ 5 ms CPU per wall frame | here |
| Hot rod chunk (1 s sim) | ≤ 300 ms wall (off the render thread) | here |

Fps logs (p50 / p95 per zone and quality, draw calls, RAM) go to `artifacts/plant/perf.md`.

## 8. Test plan

| Area | Tests | Pass |
|---|---|---|
| Existing RADTHERM | the full v1 suite (≈ 740 tests) at every milestone | all pass, except the two ADR-0003 updates |
| Architecture | `plant/` and `plant3d/` import rules (§2.2) | exact |
| Plant unit | config validation (rejects non-physical values, ṁ = 0, T_cold ≥ T_sat …), commands, bus (thread safety with Hypothesis), each component model vs a hand calculation | exact / ≤ 1e-9 rel |
| Plant verification | PV1–PV10 (§4.7) | thresholds above |
| Scenarios | each of the 9 scenarios runs headless; expected trend checks from its TOML | all pass |
| CLI | `radtherm plant run --scenario … --out …` writes CSV; bad scenario → exit ≠ 0 with a friendly message | exact |
| Hot rod | PV8; tabulated scenario (ADR-0002) matches the step / ramp kinds when given the same data (< 1e-10 K); saturation → frozen state + alarm | exact |
| plant3d (`-m gpu`, off-screen) | each zone renders; LOD switching; instanced counts (193 / 264); visual mapping equals state (colour index, particle speed, rod position, glow); picking ids; cutaway caps | exact |
| GUI (pytest-qt, offscreen) | the Power Plant tab exists; embedding or fallback; operator console commands → state; trip → rods drop → power falls; RCP stop → coastdown in the trends; annunciator ack / reset; hand-off and back (camera restored) | exact |
| Tour | MP4 exported, frame count = duration × fps | exact |
| Packaging | spec includes Panda3D, simplepbr shaders and assets; self-test plant steps pass in the frozen build | exit 0 |
| Coverage | `plant/` ≥ 90 %; overall ≥ the v1.0.0 level (96 %); physics / solver ≥ 90 % | gates |

## 9. Documentation

`docs/plant/`: `PLAN.md` (this file), `PROGRESS.md`, `architecture.md`, `plant_model.md`
(equations P1–P12, reference values, assumptions, validity), `user_guide.md`,
`verification_report.md` (PV1–PV10, generated), `adr/` (ADR-0002 tabulated scenario, ADR-0003
Power Plant tab, ADR-0004 Panda3D embedding / fallback). README and CHANGELOG get a 2.0.0
section.

## 10. Effort and order of risk

This is a large build: an estimated 5–10 times the size of any earlier phase, with M5–M9 (3D
world, navigation, interaction, control room) the largest part. It is planned as one phase as
you asked. The riskiest items come first (M1 spike: embedding, simplepbr on Iris Xe, instancing;
M2: kinetics stiffness and the hot-rod adapter), so a blocking problem shows early.

## 11. Risks and open questions

- **Q1 — Scope conflict with CLAUDE.md (blocking).** CLAUDE.md hard rule 2 and the master prompt
  forbid "full-core, CFD, boiling/CHF, **neutronics, kinetics**, burnup, **accident analysis**".
  The add-on needs point kinetics, decay heat, trips and a whole plant.
  *Proposed:* you approve a written scope amendment in CLAUDE.md (and the decisions log):
  "Exception for the v2.0 Power Plant add-on only. Lumped point kinetics (no spatial neutronics),
  a simplified decay-heat correlation, simplified protection trips and plant-level lumped
  thermal-hydraulics are allowed, labelled educational. Still out of scope: CFD, detailed
  two-phase flow, boiling/CHF, burnup, severe accidents, real-plant replication, security
  details." I will not write any kinetics code without this.
- **Q2 — Sequencing with Phase 14 (blocking).** *Proposed:* finish Phase 14 (REPORT → your
  `APPROVED` → merge, tag `v1.0.0`), then branch `feature/plant3d` from that `main`.
  Alternative: pause Phase 14 now. The add-on depends on its packaging work, so this is not
  recommended.
- **Q3 — Approvals needed before EXECUTE, so I do not have to stop mid-phase.** ADR-0002 (new
  `tabulated` scenario kind, additive to the public config API), ADR-0003 (the 7th tab and the
  `Ctrl+7` shortcut, with the two existing GUI tests updated accordingly). *Proposed:* approve
  both with `GO`.
- **Q4 — One phase without stops.** CLAUDE.md's gated cycle stops after every phase. *Proposed:*
  record your one-phase rule (M1–M10 without approval stops, internal checkpoints) as a
  decisions-log entry.
- **Q5 — Hot rod vs saturation.** With F_ΔH = 1.65 the hot rod's outlet (≈ 351 °C) exceeds T_sat
  (344.8 °C), which the single-phase rod model rejects. *Proposed:* F_ΔH = 1.20 by default (hot-rod
  outlet ≈ 335 °C at 100 %), configurable. Above saturation the adapter freezes the rod state
  and alarms "hot rod outside single-phase model" (the plant continues). The info card labels the
  factor as illustrative.
- **Q6 — Consistency with `pwr_reference`.** Same T_in, pressure and geometry (as you asked).
  But q' (18.29 vs 17.8 kW/m) and per-rod flow (0.323 vs 0.300 kg/s) differ. *Proposed:* keep
  `pwr_reference` unchanged (v1 tests and the verification report use it), derive the plant
  values from 3 411 MWt, 17 400 kg/s and 5.5 % bypass, and document the difference.
- **Q7 — Blender.** Not installed. *Proposed:* Python-generated assets (assets as code) as the
  main pipeline (reproducible, small repository, testable in CI). Install Blender only if you
  want Blender-authored models.
- **Q8 — GPU targets.** This machine has Intel Iris Xe. "≥ 30 fps Low on integrated" is measured
  here. "≥ 60 fps High on a mid-range GPU" cannot be verified here: it will be reported as not
  measured unless you can run `scripts/plant_benchmark.py` on such a machine.
- **Q9 — Decay-heat correlation.** *Proposed:* exponential groups fitted to ANS-5.1-1979
  (simplified), with PV5 against the fitted curve. Alternative: Way–Wigner (simpler, less
  accurate at short times).
- **Q10 — Release.** "APPROVED → trigger the release build" needs a push of the tag to GitHub.
  No remote is configured and pushing needs your word. *Proposed:* on APPROVED I merge and tag
  `v2.0.0` locally and build the installer locally; the GitHub release runs when you push.
- **Q11 — Two OpenGL engines in one process.** Panda3D and VTK/pyvistaqt each create GL
  contexts. They never share a widget, but driver issues on Iris Xe are possible. The M1 spike
  tests both tabs in one process; the fallback is the separate Panda3D window.
- **Q12 — Narration.** pyttsx3 uses the OS voices (SAPI5 on Windows), so the voice differs
  between machines. Captions are always on; TTS is optional and off by default.
- **Q13 — Size.** The v1 bundle is 716 MB on disk. Panda3D and the assets add to that.
  *Proposed:* measure and report; trim the unused Qt plugins / VTK modules in M10 if the
  installer exceeds 400 MB.
- **Security / scope guard:** generic layout only. No real-plant drawings, security or
  physical-protection details, or operator-training claims.
