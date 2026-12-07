# Phase 12 — Desktop GUI (PySide6)

**Status:** 🟡 READY FOR REVIEW (plan approved 2026-12-07 with default answers to Q1–Q7)
**Branch (on GO):** `phase/12-gui`
**Owner (review):** Leul A. Kassahun (main window, services, workers, export, app bootstrap) ·
Siyam S. Buzuneh (plot widgets, 3D viewer, Flow tab, HUD overlay, timeline bar) · Mulisa T.
Chali (pytest-qt tests, worker cancel / pause tests) · Imran N. Abajebal (coolant and hydraulics
parameter ranges and units) · Geleta S. Jarso (geometry, materials and power parameter ranges)

---

## 1. Objective

Master prompt Phase 12 exit criteria. The prompt also says "section 10.1 + 10.4 of the
proposal", which is not in the repository (see Q1). The PySide6 desktop app hosts everything
built in Phases 05–11:

- A **main window** with:
  - a parameter panel, grouped into geometry, materials, coolant, heat generation, numerics and
    transient scenario, with live validation;
  - preset load / save;
  - a steady / transient mode selector;
  - Run / Pause / Cancel / Reset.
- **Runs on a `QThread` worker** with a progress bar. The UI never freezes.
- An **animated 2D flow schematic** on the dashboard.
- **Result tabs:**
  - Summary: metric cards, including the energy-balance error and correlation warnings;
  - 2D Plots: embedded matplotlib canvases with toolbar;
  - Blueprint;
  - 3D View;
  - Flow / Ride the Flow, with HUD and timeline bar;
  - Data Table.
- An **Export menu**: CSV, JSON, Excel, PNG, PDF blueprints, MP4, full results folder.
- An **About dialog** with the educational-use disclaimer and team credits.
- **pytest-qt tests** for run → results → export. Screenshots in `artifacts/phase-12/`.

Out of scope here (Phase 13):
- friendly error dialogs for *every* `RadthermError` path (Phase 12 has one generic error dialog);
- the run-log viewer;
- `QSettings` persistence;
- light / dark theme;
- keyboard-shortcut polish;
- the stress run.

## 2. Files

| Path | Change |
|---|---|
| `src/radtherm/services/parameters.py` | **new**, Qt-free: `FieldSpec` table (dotted path, label, group, display unit, SI ↔ display conversion via `utils.units`, min / max / step / decimals); `validate(values) → case \| list[FieldError]` (pydantic errors mapped to field paths) |
| `src/radtherm/services/presets.py` | **new**: `PresetService` (`list_presets`, `load_preset`, `load_file`, `save_file`) |
| `src/radtherm/services/export_service.py` | **new**: `ExportService` (CSV, JSON, Excel, figure PNG, blueprint PDF/SVG/PNG, MP4 via `Recorder`, full results folder) |
| `src/radtherm/services/types.py` | **new**: re-exports the case / result types the GUI needs, so `interface/` never imports the core directly |
| `src/radtherm/services/simulation_service.py` | modify: `run(case, mode, progress, cancel)` dispatching steady / transient |
| `src/radtherm/interface/workers.py` | implement: `SimulationWorker` (QObject on a QThread) with signals `progress`, `finished`, `failed`, `cancelled`; pause via a `threading.Event` waited on inside the solver's progress callback |
| `src/radtherm/interface/parameters.py` | implement: `ParameterPanel`, built from the `FieldSpec` table (grouped `QGroupBox`es / tool box); scenario page switches with the scenario kind; invalid fields marked red with the message as tooltip and in a status line; emits `caseChanged(case \| None)` |
| `src/radtherm/interface/simulation_controls.py` | implement: mode selector, Run / Pause / Cancel / Reset, progress bar, elapsed time; button enable states from a small state machine (IDLE / RUNNING / PAUSED / DONE) |
| `src/radtherm/interface/dashboard.py` | implement: Summary tab: animated `FlowSchematic` (QTimer, 30 fps), metric cards, correlation list, warnings list |
| `src/radtherm/interface/plot_widgets.py` | implement: `FigureView` (FigureCanvasQTAgg + NavigationToolbar2QT) and `PlotsTab` (plot selector over the Phase 08 figure functions + r–z map; z / time pickers) |
| `src/radtherm/interface/blueprint_view.py` | implement: sheet and theme selectors, live overlay toggle, redraw on config change (debounced) |
| `src/radtherm/interface/viewer_3d.py` | implement: `Viewer3D` hosting a `ChannelScene`; toggles for colour mode, cutaway, exploded, assembly, Blueprint-3D, slice, axial scale, quality, camera presets; time slider for transients. Uses `QtInteractor` when OpenGL is available, else the static fallback (§3.6) |
| `src/radtherm/interface/flow_view.py` | implement: Flow tab: `FlowAnimation` driven by a 30 fps QTimer; speed slider; play / pause / step; particle count; trails / glyphs / band / jitter toggles; Ride / Fly / Tour buttons; record button |
| `src/radtherm/interface/hud_overlay.py` | implement: Qt HUD panel over the 3D view from `HudState` (Phase 11 Q4) |
| `src/radtherm/interface/timeline_bar.py` | implement: timeline widget with event markers; click a marker → jump; drag → scrub |
| `src/radtherm/interface/results_view.py` | implement: tab container and Data Table tab (`QTableView` over a pandas model) |
| `src/radtherm/interface/main_window.py` | implement: `MainWindow` (dock with the parameter panel, central tabs, menus File / Export / View / Help, status bar), About dialog, generic error dialog (message + "details are in the log") |
| `src/radtherm/interface/resources/` | small icon set (SVG, drawn by us) and `app.qss` |
| `src/radtherm/app.py` | implement: QApplication bootstrap, logging, run ID, exception hook → error dialog + log |
| `src/radtherm/visualization/camera/ride_the_flow.py` | small change: option to leave out the in-view text HUD (the GUI shows the Qt overlay instead) |
| `pyproject.toml` | add `openpyxl` (Q3); `gui` pytest marker |
| `tests/gui/test_*.py` | **new** (see §4) |
| `tests/unit/services/test_parameters.py`, `test_presets.py`, `test_export_service.py` | **new** |
| `tests/unit/test_architecture.py` | extend: `interface` must not import `config`, `domain`, `physics`, `solver`, `validation`, `io` directly |
| `scripts/phase12_screenshots.py` | **new**: launches the window on the native platform, loads the reference case, runs steady and transient, and grabs every tab → `artifacts/phase-12/` |

## 3. Design

### 3.1 Layering

- **`interface/` → `services/` + `visualization/` only.**
  - Case and result types come from `services.types`.
  - The new architecture test enforces this.
- **`services/` stays Qt-free.** Its parameter table, validation, presets and export are
  unit-tested without a QApplication.

### 3.2 Parameters and live validation

- **One `FieldSpec` per editable field** (about 40), in display units:
  - mm for radii, pitch and roughness; m for length;
  - °C for temperatures; MPa for pressure;
  - kg/s for ṁ; kW/m for q′; plain SI for material properties and numerics.
- **Conversion** happens only in `services.parameters`, via `radtherm.utils.units`.
- **Editors:** `QDoubleSpinBox` / `QSpinBox` / `QComboBox`, with ranges from the spec. The spin-box
  ranges are wide; the physics limits come from pydantic.
- **Every edit runs validation** (debounced 150 ms):
  - the panel values are converted to SI and passed to `parse_case`;
  - pydantic errors map to field paths and mark those editors;
  - cross-field errors, such as r_ci ≤ R_f or pitch ≤ 2 r_co, mark every field they name and
    show in the status line;
  - Run is disabled while the case is invalid;
  - ṁ = 0 is rejected with the existing validation message.
- **Scenario page** changes with the kind:
  - none / power step / power ramp / mass-flow step / inlet-temperature step;
  - the transient numerics fields (Δt, end time) are enabled only in transient mode.
- **Presets:**
  - a combo of `list_presets()`;
  - File → Open / Save case as TOML (`save_case`);
  - Reset restores the last loaded preset or file and clears the results.

### 3.3 Runs

- **`SimulationWorker`** lives on a `QThread`. It calls `SimulationService.run` and emits:
  - `progress(step, n_steps, t_s, end_s)`;
  - `finished(result)`;
  - `failed(message)`, with the traceback logged;
  - `cancelled(partial_result)`.
- **Cancel** uses the existing cancel hook (polled after every step). The transient solver
  returns a partial result (`completed = False`), which is shown, labelled "(cancelled at t = …)".
- **Pause** waits on a `threading.Event` inside the progress callback, so the solver thread
  blocks between steps. No core change is needed.
- **Steady runs:**
  - they take about 0.01 s (reference case, measured: 9 ms);
  - the progress bar is indeterminate;
  - Pause and Cancel are disabled.
- **Mode selector:** Transient needs a scenario other than "none"; Run says why when that is
  missing.
- **Thread safety.** The result is immutable and handed over through a queued signal.
  VTK / matplotlib are touched only on the GUI thread.

### 3.4 Summary (dashboard) and plots

- **Summary tab** (the dashboard):
  - left: the animated `FlowSchematic` (Phase 11), on the current result and time;
  - right: metric cards from `ResultSummary`: T_fuel,max, T_clad,max, T_out, ΔT, ΔP, q′_max,
    energy-balance error, iterations / steps, run ID, runtime;
  - below: the correlation list and the warnings list, with range warnings highlighted.
- **2D Plots:**
  - selector over the Phase 08 figures: radial profile at z, axial temperatures, heat
    generation, pressure, flow summary, r–z temperature map, transient history;
  - each in a `FigureView` with the matplotlib toolbar;
  - z and time pickers where the figure takes them.
- **One app-level time cursor** for transients is shared by 2D Plots, 3D View, Flow and Summary.

### 3.5 Blueprint tab

- **Selectors:** sheet (four sheets), theme (blueprint / paper / dark), live overlay.
- **Live drawings.** Geometry sheets redraw from the *current valid* panel case (debounced
  300 ms), so editing a radius updates the drawing (master §4B.2).
- **The overlay needs a steady result:**
  - it uses the last steady result when its case matches the panel;
  - otherwise it is disabled with a tooltip;
  - for a transient result it is disabled (the Phase 09 overlay takes a `SteadyResult`).

### 3.6 3D View, Flow and Ride

- **`Viewer3D`:**
  - uses `pyvistaqt.QtInteractor` when an OpenGL context is available;
  - otherwise uses a **static fallback**: an off-screen `pv.Plotter` whose frames are drawn into
    a `QLabel`. Camera presets, toggles and the time slider still work; mouse orbit does not.
    The view is labelled "interactive 3D unavailable: static rendering".
  - Measured this session: under `QT_QPA_PLATFORM=offscreen` the QtInteractor has no GL context
    ("Render window is not current"). On the native Windows platform it renders. The off-screen
    `pv.Plotter` works in both, so GUI tests run the fallback path (Q2).
- **Flow tab:**
  - `FlowAnimation` on the same `ChannelScene` (or its own scene; Q5), driven by a 30 fps QTimer
    calling `advance(dt_wall)`;
  - controls for every Phase 11 setting;
  - **Ride:** the Qt `HudOverlay` (text) over the view, with the PyVista mini-map and sparkline
    charts kept in the view; `r` releases;
  - **Fly:** W/S/A/D/Q/E.
  - **Tour:** steps through the stops with eased transitions on the timer.
- **Timeline bar** under the view (transients):
  - the run's time axis, an event marker per scenario event, and the cursor;
  - clicking a marker calls `jump_to_event`;
  - dragging scrubs the time cursor.

### 3.7 Data Table and export

- **Data Table:** steady → `steady_axial_table`; transient → `transient_history_table`, plus the
  axial table at the cursor time. Shown in a `QTableView` (read-only pandas model, SI column
  names with units).
- **Export menu** (all through `ExportService`; a file dialog picks the target):
  - CSV and JSON: the existing writers;
  - Excel: one `.xlsx` with summary / axial / history sheets (Q3);
  - PNG: the current 2D figure, blueprint sheet or 3D view (1× / 2× / 4×);
  - PDF blueprints: all sheets (`export_sheets`);
  - MP4: records the Flow view for one transit (steady) or the whole run (transient) frame by
    frame on the GUI thread, in timer-driven chunks with a progress dialog and Cancel (VTK stays
    on the GUI thread);
  - full results folder: `<name>_<run id>/` with every format above except MP4, plus the case
    TOML.

### 3.8 About and errors

- **About:**
  - version and run ID;
  - the educational-use disclaimer: "educational tool — not for licensing, safety qualification
    or operational decisions; numerical verification only";
  - "flow animation is a visualization of the 1D model, not CFD";
  - team credits (Group 3, the five members and roles, Dept. of Nuclear Engineering, Shaggar
    Institute of Technology).
- **Errors:**
  - any `RadthermError` from a run or export shows a dialog with the message, while the log keeps
    the traceback;
  - an unexpected exception shows a generic dialog and is logged;
  - the per-error wording is Phase 13.

## 4. Test plan

GUI tests run with `QT_QPA_PLATFORM=offscreen` and pytest-qt (`qtbot`), marked `gui`. The 3D /
Flow tests are also marked `render3d` and skip with the reason when there is no GL context.

| Test | Proves | Pass threshold |
|---|---|---|
| `test_field_specs_round_trip` | display → SI → display is exact for every spec; every `RadthermCase` editable field has exactly one spec | exact / complete |
| `test_validate_maps_errors_to_fields` | r_ci ≤ R_f, pitch ≤ 2 r_co, ṁ = 0, T_in ≥ T_sat each return errors naming the right fields; a valid dict returns the same case as `load_preset` | exact |
| `test_presets_service` | lists the three presets; save → load round-trips a case | equal |
| `test_export_service` | CSV, JSON, Excel (sheets present), PNG, blueprint PDF, results folder written; MP4 has the expected frame count | names / counts exact |
| `test_parameter_panel_live_validation` | typing an invalid fuel radius marks the field, shows the message and disables Run; fixing it re-enables Run | exact |
| `test_preset_load_fills_panel` | loading `low_flow` puts its values (display units) in the editors | 1e-12 rel |
| `test_run_steady_to_results` | Run → worker → Summary cards equal `ResultSummary` values (formatted); 2D Plots, Data Table rows = N_z; UI thread stays responsive (event loop processes a timer during the run) | exact |
| `test_run_transient_progress_pause_cancel` | progress signals rise monotonically; Pause stops progress for ≥ 200 ms; Resume continues; Cancel returns a partial result labelled cancelled; buttons follow the state machine | exact |
| `test_run_to_export` | run → Export → full results folder contains every expected file | names exact |
| `test_blueprint_live_update` | changing the pitch in the panel redraws the sheet with the new dimension text | text present |
| `test_viewer_3d_fallback` | under offscreen the viewer uses the static fallback, shows the label, and camera preset / toggle buttons change the rendered image | image differs |
| `test_flow_tab_and_timeline` | timer advances the animation; clicking an event marker sets the cursor to the event time; Ride shows the Qt HUD with `hud_lines` text | exact |
| `test_about_dialog` | disclaimer, "not CFD" and all five team names present | text present |
| `test_architecture` (extended) | `interface` imports no core package directly | no violations |

Screenshots: `scripts/phase12_screenshots.py` on the native platform (real QtInteractor) →
`artifacts/phase-12/` (each tab, steady and transient, Ride with HUD).

## 5. Risks / open questions

- **Q1 — Proposal §10.1 / §10.4.** The master prompt refers to proposal sections 10.1 and 10.4,
  which are not in the repository. I plan from the Phase 12 exit criteria above. If those
  sections add requirements (layout sketches, extra widgets), please paste them now.
- **Q2 — 3D in offscreen GUI tests.** The QtInteractor cannot render under
  `QT_QPA_PLATFORM=offscreen` (measured).
  - I propose the static fallback (useful anyway for remote desktops / weak GPUs). Automated GUI
    tests use it; the real interactive widget is checked by the native screenshot script.
  - Alternative: an extra `gui_native` test set that runs on the Windows platform locally and
    skips in CI.
  - OK?
- **Q3 — Excel export needs `openpyxl`.** It is not installed and not in the master dependency
  list. I propose adding `openpyxl` (lower bound pin) as a main dependency. Alternative: an
  optional extra `[excel]`, with the menu item disabled when it is missing. OK?
- **Q4 — Steady Pause / Cancel.** Steady runs take ~10 ms and the steady solver has no cancel
  hook, so I propose disabling Pause / Cancel for steady runs rather than changing the solver.
  OK?
- **Q5 — Scene sharing.** I propose one `ChannelScene` per tab: the 3D View tab and the Flow tab
  each get their own scene. This costs more memory, but each tab keeps its own camera and
  toggles, and they cannot interfere. OK?
- **Q6 — Summary = dashboard.** I propose the first tab, "Summary", is the dashboard: the
  animated schematic, metric cards and warnings. OK?
- **Q7 — MP4 export from the GUI** renders on the GUI thread in timer chunks: the window stays
  responsive, but the 3D view is busy for ~15 s for one transit at 1280 × 720. OK?
- **Risk — size and time.** This is the largest phase: about 13 GUI modules plus 3 services.
  The pytest-qt run with off-screen VTK adds time. I will report the measured test-suite
  runtime.
- **Risk — Qt + VTK on Linux CI** (xvfb) is untested. The GUI tests skip with the reason if
  there is no display or GL context.
