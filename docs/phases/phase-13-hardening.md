# Phase 13 — Hardening & Polish

**Status:** 🟡 READY FOR REVIEW (plan approved 2026-12-07 with the proposed defaults; Q6 and Q7 included)
**Branch (on GO):** `phase/13-hardening`
**Owner (review):** Leul A. Kassahun (error reports, settings, theme, shortcuts, log viewer,
profiling) · Mulisa T. Chali (stress run, its strategies and checks) · Siyam S. Buzuneh (dark
theme for the views, schematic polish) · Geleta S. Jarso / Imran N. Abajebal (range-warning
wording and the parameter ranges the stress run draws from)

---

## 1. Objective

Master prompt, Phase 13 ("production robustness"). Exit criteria:

1. Friendly error dialogs for every `RadthermError`.
2. Input-range warnings surfaced in the UI.
3. A run-log viewer.
4. Settings persisted with `QSettings`: last preset and window layout.
5. A profiling pass: document the hotspots and any speedups.
6. A light / dark theme.
7. Keyboard shortcuts.
8. No unhandled exceptions in a 30-minute stress run: random valid parameters drawn with
   Hypothesis, run through the service layer.

No new physics, numerics or visual features. Phase 12 known issues that are plain polish are
listed in §5 (Q6, Q7) for you to include or leave.

## 2. Files

| Path | Change |
|---|---|
| `src/radtherm/services/errors.py` | **new**, Qt-free: `ErrorReport(title, summary, details, hints, kind)` and `describe(exc)` for every `RadthermError` subclass and for unexpected exceptions |
| `src/radtherm/services/parameters.py` | `validate()` also returns `advisories`: WARNING records logged by the config models while validating (captured on the calling thread only) |
| `src/radtherm/services/simulation_service.py` | runs inside a per-run log context, so every record of a run carries that run's ID |
| `src/radtherm/utils/logging_setup.py` | `run_context(run_id)`: thread-local run ID read by `RunIdFilter` (falls back to the process run ID); `log_file_path()` |
| `src/radtherm/services/logs.py` | **new**, Qt-free: `LogRecordLine` and `read_log(path, run_id=None, min_level=…)`: parse the rotating log files (current + backups) |
| `src/radtherm/interface/error_dialog.py` | **new**: `ErrorDialog` (title, summary, problem list, hints, "Show details" with the traceback text, "Open log folder") |
| `src/radtherm/interface/log_viewer.py` | **new**: `LogViewer` dialog: table of records, filter by run ID (default: last run) and level, text search, refresh, open folder |
| `src/radtherm/interface/settings.py` | **new**: `AppSettings` wrapper around `QSettings` (injectable path for tests): last preset or last case file, window geometry / state, theme, temperature unit, last export folder |
| `src/radtherm/interface/theme.py` | **new**: `Theme` (light / dark): Fusion palette + stylesheet per theme; applying it at runtime |
| `src/radtherm/interface/resources/app_dark.qss` | **new** (the light sheet stays `app.qss`) |
| `src/radtherm/interface/shortcuts.py` | **new**: one table of shortcuts (key, action, description) used by the window and by Help → Keyboard shortcuts |
| `src/radtherm/interface/main_window.py` | use the above: error dialogs on every error path, advisories banner, View → Theme, Help → Log viewer / Keyboard shortcuts, restore and save settings |
| `src/radtherm/interface/parameters.py` | advisory line (amber) under the validation status; Run stays enabled |
| `src/radtherm/interface/workers.py` | `failed` carries an `ErrorReport` (with the traceback text) instead of a bare string |
| `src/radtherm/app.py` | theme from settings at start; excepthook shows `ErrorDialog` |
| `scripts/stress_run.py` | **new**: time-boxed Hypothesis stress run through the services (`--minutes 30`, `--seed`); writes `artifacts/phase-13/stress.md` |
| `scripts/profile_hotspots.py` | **new**: cProfile of the steady solve, a transient, the results-folder export, a 3D scene build, a blueprint redraw and a flow frame; writes `artifacts/phase-13/profile/*.txt` |
| `docs/performance.md` | **new**: measured timings, top hotspots per task, speedups made (if any) with before / after |
| `tests/unit/services/test_errors.py`, `test_logs.py`, `test_advisories.py` | **new** |
| `tests/unit/test_logging_setup.py` | extend: run context |
| `tests/gui/test_error_dialogs.py`, `test_settings.py`, `test_theme_shortcuts.py`, `test_log_viewer.py` | **new** |
| `tests/stress/test_stress_short.py` | **new**: the same strategy and checks as the script, bounded to about 2 minutes (marked `slow`) |
| `CHANGELOG.md`, `docs/PROGRESS.md` | updated at REPORT |

## 3. Design

### 3.1 Error reports (exit 1)

- `describe(exc) -> ErrorReport`, Qt-free so it is unit-tested without a GUI:

  | Exception | Title | Body | Hints |
  |---|---|---|---|
  | `ConfigError` | "Invalid parameters" | one line per `problems` entry | "Fix the highlighted fields" |
  | `PhysicsRangeError` | "Outside the model's range" | the message | reduce power / raise flow; single-phase only |
  | `ConvergenceError` | "The solver did not converge" | message, iterations, residual vs tolerance | lower under-relaxation, raise max iterations, finer mesh |
  | `ExportError` | "Export failed" | the message (path) | the file may be open in another program; choose another folder |
  | other `RadthermError` | "RADTHERM error" | the message | "details are in the log" |
  | anything else | "Unexpected error" | type and message | "please report it with the log file" |

- Every GUI error path uses it:
  - run failure (from the worker);
  - every export;
  - open / save case, load preset;
  - MP4 recording;
  - the excepthook.
- `ErrorDialog` is non-modal (`open()`), keeps the last report for tests, offers "Open log
  folder".

### 3.2 Input-range warnings (exit 2)

- Validation already logs WARNINGs it does not raise: today, the outlet within
  `SUBCOOLING_WARNING_MARGIN_K` of saturation, and the CoolProp fallback.
- `validate()` captures WARNING records from `radtherm.*` emitted **on the calling thread while
  validating**, and returns them as `advisories`. Correlation-choice lines logged during a solve
  are not involved: validation never runs the solver.
- The panel shows advisories on an amber line; Run stays enabled.
- After a run, result warnings (already in `ResultSummary.warnings`) also go to the status bar
  ("2 warnings: see Summary").

### 3.3 Run-log viewer (exit 3)

- `run_context(run_id)` puts the simulation's run ID on every log record of that run. It is a
  thread-local, so the worker thread's records carry it.
- `read_log` parses the file format `asctime level [run_id] name: message`. Continuation lines
  (tracebacks) attach to the record above. It reads the current file and its backups, oldest
  first.
- Viewer:
  - filters by run ID (default: the last run) and minimum level, with text search;
  - offers Refresh and Open folder;
  - colours WARNING amber and ERROR red.

### 3.4 Settings (exit 4)

- `AppSettings(QSettings)` keys:
  - `session/last_preset` or `session/last_case_file`;
  - `window/geometry`, `window/state` (dock position);
  - `view/theme`, `view/unit`;
  - `export/last_dir`.
- Saved on close; restored on start. A missing or invalid last case file falls back to
  `pwr_reference`, with a status-bar note.
- Tests use an INI file in `tmp_path`; the user's real settings are never touched.

### 3.5 Profiling (exit 5)

- `scripts/profile_hotspots.py` runs cProfile (cumulative and total time, top 25) on:
  - the steady solve and a 100 s transient (reference case);
  - the results-folder export;
  - a 3D scene build, a blueprint redraw and a flow frame (off-screen).
- `docs/performance.md` records the hotspots.
- A speedup is made only if:
  - every numerical test passes unchanged;
  - results are identical (max |Δ| = 0 on the reference arrays), or equal within the existing
    verification tolerances, with the difference reported.
- Candidates are decided after measuring and listed in the report. If none is worth it,
  "documented, no change" is an acceptable outcome.

### 3.6 Theme (exit 6)

- View → Theme → Light / Dark, applied at runtime and persisted.
- Qt chrome uses a Fusion palette plus a stylesheet per theme. The 3D views are already dark.
- The 2D plot canvases and blueprint sheets keep their own styles in both themes (Q3).

### 3.7 Keyboard shortcuts (exit 7)

One table, shown in Help → Keyboard shortcuts:

| Key | Action |
|---|---|
| Ctrl+R | Run |
| Ctrl+P | Pause / Resume |
| Ctrl+. | Cancel run |
| Ctrl+Shift+R | Reset |
| Ctrl+O / Ctrl+S | Open case / Save case as |
| Ctrl+E | Export full results folder |
| Ctrl+1 … Ctrl+6 | Result tabs |
| Ctrl+L | Run-log viewer |
| Ctrl+D | Toggle the Parameters dock |
| F1 | Keyboard shortcuts |
| F11 | Full screen |
| Ctrl+Q | Quit |
| Space (Flow tab focused) | Play / pause the animation |
| Ctrl+Shift+T | Toggle light / dark theme |

There are no single-letter global keys, so typing in the panel never triggers an action.

### 3.8 Stress run (exit 8)

- **Strategy (Hypothesis, through `services.parameters`).** Each parameter is drawn within a
  documented range around the presets:
  - geometry, keeping r_ci > R_f, r_co > r_ci, p > 2 r_co;
  - power 5–45 kW/m;
  - flow 0.05–0.6 kg/s;
  - T_in 250–320 °C;
  - pressure 7–16 MPa;
  - meshes 5–40 × 3–10 × 10–120;
  - scenario kind and its values.
- `validate()`:
  - an invalid draw (e.g. boiling) is a *handled* `ConfigError`, counted and skipped;
  - valid draws run steady, and a short transient when a scenario was drawn (end ≤ 20 s);
  - every fifth draw also exports CSV / JSON / Excel to a temporary folder.
- **Checks on each run:**
  - no exception other than a `RadthermError` (a `RadthermError` is counted by type and
    reported);
  - every temperature is finite;
  - T_out > T_in when q′ > 0;
  - the steady energy-balance error is ≤ 1e-8.
- **Run:**
  - `scripts/stress_run.py --minutes 30` (fixed seed, recorded);
  - output: `artifacts/phase-13/stress.md` with draws, valid / invalid counts, errors by type,
    the slowest case and wall time;
  - `tests/stress/test_stress_short.py` runs the same code for a bounded number of examples in
    the normal suite.

## 4. Test plan

| Test | Proves | Pass threshold |
|---|---|---|
| `test_describe_every_radtherm_error` | each `RadthermError` subclass (found by recursive `__subclasses__`) gets a specific title and at least one hint; `ConfigError` lists all problems; `ConvergenceError` shows iterations / residual / tolerance | exact |
| `test_describe_unexpected` | non-RADTHERM exceptions get "Unexpected error" with type and message | exact |
| `test_error_paths_show_dialog` (GUI) | run failure, export failure, open-case failure, preset failure, MP4 failure and the excepthook each open an `ErrorDialog` with the expected title | exact |
| `test_validate_advisories` | outlet within the margin of T_sat gives one advisory naming saturation; the reference case gives none; advisories from another thread are not captured | exact |
| `test_panel_shows_advisory` (GUI) | the amber line shows the advisory; Run stays enabled | exact |
| `test_run_context_tags_records` | records inside `run_context` carry that ID, outside the process ID, other threads unaffected | exact |
| `test_read_log` | parses records, attaches traceback lines, reads backups in order, filters by run ID and level | exact |
| `test_log_viewer_shows_last_run` (GUI) | after a run, the viewer lists that run's records only (count equals `read_log`) | exact |
| `test_settings_round_trip` (GUI) | preset, theme, unit, geometry and dock state persist across two windows (INI in `tmp_path`); a bad last case file falls back to `pwr_reference` | exact |
| `test_theme_switch` (GUI) | dark / light change the palette window colour and stylesheet; persisted | exact |
| `test_shortcuts` (GUI) | every table entry is bound to an action; Ctrl+R runs, Ctrl+2 selects 2D Plots, Ctrl+. cancels a transient; no duplicate key sequences | exact |
| `test_stress_short` | about 50 Hypothesis draws: no unhandled exception, all checks above hold | 0 failures |
| Stress run, 30 min (script) | as above | 0 unhandled exceptions; checks hold on every valid draw |
| Existing suite | no regressions; physics/solver coverage | all pass; ≥ 90 % |

Artifacts: `artifacts/phase-13/`:
- `stress.md`;
- `profile/*.txt`;
- screenshots of the dark theme, an error dialog, the log viewer and the shortcuts dialog
  (native, widget grabs only).

## 5. Risks / open questions

- **Q1 — Stress run length.** The 30-minute run is a script, run once for the report. The test
  suite only gets the short version (about 2 min, `slow`). OK?
- **Q2 — "Valid parameters".** I read this as *draws that pass validation*. Draws that fail
  validation are counted as handled `ConfigError`s, not as failures. A `ConvergenceError` on a
  valid draw is also handled (dialog) but listed in the report with its parameters. OK?
- **Q3 — Dark theme scope.** I propose Qt chrome only. 2D plots and blueprint sheets keep their
  current styles, which are also their export styles; the blueprint tab already offers a dark
  sheet theme. Alternative: dark matplotlib styling on screen only, which needs a second style
  for every Phase 08 plot. OK with chrome only?
- **Q4 — Speedups.** I will only make changes with identical results (or within the existing
  tolerances, reported), decided after profiling. A speedup that changes numerics (e.g. fewer
  Picard iterations) is out of scope. OK?
- **Q5 — Settings location.** `QSettings` uses the Windows registry
  (`HKCU\Software\Shaggar Institute of Technology\RADTHERM`) by default. I propose an INI file in
  the platformdirs config folder instead: portable, readable and easy to delete. OK?
- **Q6 — Phase 12 polish.** Include the clipped Summary schematic labels (wider margin / smaller
  font)? It is small and fits "polish".
- **Q7 — Worker-thread coverage.** `SimulationWorker.run` executes on a QThread that coverage does
  not trace. I can add a two-line hook (`sys.settrace(threading.gettrace())` at the start of
  `run`, a no-op when no tracer is set) so it is measured. Include it, or leave it as a known
  issue?
- **Risk — stress findings.** The stress run may find real failures (e.g. a non-`RadthermError`
  from an extreme geometry). Each one is fixed with a regression test where it is a bug.
  Physics questions (e.g. whether a range should be rejected) go to you before changing
  validation.
- **Risk — log parsing.** The log format is fixed by `configs/logging.toml`. A user-edited
  config could break parsing; lines that do not match are shown as raw text.
