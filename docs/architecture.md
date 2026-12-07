# RADTHERM Architecture

RADTHERM 1.0.0. This document describes how the program is built: the layers and their import
rules, the packages, the data flow from a case to the pictures, threading, logging, settings and
packaging. The physics is in the [theory manual](theory.md); decisions are recorded as ADRs
(below).

## 1. Layers

```mermaid
flowchart LR
  interface["interface (PySide6 GUI)"] --> services
  interface --> visualization
  cli["cli (argparse)"] --> services
  services --> solver
  services --> io
  services --> visualization
  io --> validation
  visualization --> validation
  validation --> solver
  solver --> physics
  physics --> domain
  domain --> config
```

The arrows show the main dependencies (an arrow means "imports"); lower layers are also imported
directly where needed (for example `services` uses `config` to load cases and `domain` for result
types; `visualization` uses `physics` for regime limits and the axial power shape).
Nothing points back up: no module of the core imports `visualization`, `services` or
`interface`.

- **Core** (`config`, `domain`, `physics`, `solver`, `validation`): Python + NumPy / SciPy /
  pydantic only. It never imports Qt, PyVista, VTK, matplotlib, `visualization`, `services` or
  `interface`, so the physics can be tested and numerically verified without a display.
- **`visualization`**: matplotlib figures and PyVista scenes built from result objects. It never
  imports Qt, so plots, drawings and off-screen renders are testable headless.
- **`services`**: the Qt-free facade the GUI and the CLI use (loading, validating, running,
  exporting, error reports, logs). The GUI reaches the core **only** through `services`.
- **`interface`**: the only Qt code (`radtherm-gui`).
- **`utils`** (exceptions, logging, units, paths) may be used by every layer.

These rules are enforced by `tests/unit/test_architecture.py`, which parses every module's
imports ([ADR-0001](adr/0001-src-layout-and-layering.md)). The one documented exception:
`config` imports the leaf module `physics/saturation.py` (IAPWS-IF97 T_sat) to reject
non-physical inputs.

## 2. Packages

| Package | Contents |
|---|---|
| `config/` | Frozen pydantic models of a case (`RadthermCase`: geometry with derived A / P_w / D_h, materials, operating conditions, numerics, transient scenario); TOML load / save; presets; input validation (e.g. ṁ = 0 and saturated coolant are rejected). |
| `domain/` | Immutable mesh (`build_mesh`), fields and result containers (`SteadyResult`, `TransientResult`, `ResultSummary`). |
| `physics/` | Pure functions, each documented with its equation number, units and validity range: heat generation, fuel / gap / cladding conduction, coolant properties, flow regimes, heat-transfer and friction correlations, pressure drop, coolant energy, saturation. |
| `solver/` | Radial finite-volume assembly and sparse solves, the steady Picard coupling (`SteadySolver`), backward-Euler `TransientSolver` (one sparse system for all solid nodes and the coolant, LU reuse), convergence records. |
| `validation/` | Analytical references, conservation checks, the V1–V10 verification suite and sensitivity sweeps. |
| `io/` | CSV / JSON writers and the verification-report renderer. |
| `visualization/` | 2D engineering plots, blueprint drawings, the 3D channel scene, flow particles, camera paths (Ride the Flow, fly-through, guided tour), HUD, recording (MP4). |
| `services/` | `SimulationService`, `PresetService`, parameter specs and validation (`parameters.py`), the figure catalogue, `ExportService`, error reports (`errors.py`), log reading and advisory capture (`logs.py`). |
| `interface/` | Main window and its tabs, parameter panel, run controls and worker thread, dialogs (errors, log viewer, shortcuts, About), settings, themes, self-test. |
| `utils/` | Exception hierarchy (`RadthermError` → `ConfigError`, `PhysicsRangeError`, `ConvergenceError`, `ExportError`), logging with run IDs, unit conversion, file locations. |
| `app.py`, `cli.py` | Entry points `radtherm-gui` and `radtherm`. |

## 3. Data flow

```mermaid
flowchart LR
  toml["TOML file / preset"] --> case["RadthermCase (frozen)"]
  panel["Parameter panel values"] -->|services.parameters.validate| case
  case -->|SimulationService.run| solver["SteadySolver / TransientSolver"]
  solver --> result["SteadyResult / TransientResult (frozen)"]
  result --> views["Summary · 2D plots · Blueprint · 3D · Flow · Data Table"]
  result -->|ExportService| files["CSV · JSON · Excel · PNG · PDF · MP4"]
```

All values are SI internally (temperatures in kelvin); conversion to °C or display units happens
only at the UI and export boundary (`utils.units`, `services.parameters.FieldSpec`). Cases and
results are immutable, and the solvers are stateless, so a result can be shared by every view and
exported at any time.

## 4. Threading

- A run executes on a `QThread` (`interface/workers.py`, `RunController` / `SimulationWorker`).
  The solver reports progress through a callback; **Pause** blocks inside that callback on a
  `threading.Event`, **Cancel** makes the transient return its partial result.
- Results come back to the GUI thread through Qt signals; a failure comes back as an
  `ErrorReport` (`services/errors.py`) and is shown in a non-modal dialog.
- Everything else (plots, 3D, exports, MP4 recording in timer-driven chunks) runs on the GUI
  thread. A long transient's results-folder export blocks the window for ~15–20 s
  (see [performance notes](performance.md)).

## 5. Logging and run IDs

`utils/logging_setup.py` configures the `radtherm` logger from `configs/logging.toml`: a console
handler (dropped when the process has no console, as in the windowed exe) and a rotating file
(`radtherm.log`, 1 MB × 5 backups) in the per-user log folder. Every run gets a run ID
(`YYYYmmdd-HHMMSS-abcdef`); `run_context(run_id)` tags every record emitted on the run's thread,
so the log viewer can filter one run. Solver iterations are logged at DEBUG, correlation choices
and range warnings at WARNING. Warnings raised while validating the panel's values are captured
and shown as advisories.

## 6. Settings and resources

- **GUI settings:** a `QSettings` INI file `<user config dir>/radtherm-gui.ini` (window
  geometry and dock state, theme, unit, export folder, last preset or case file). The
  environment variable `RADTHERM_SETTINGS_FILE` overrides it (tests, the self-test).
- **`configs/`** (logging config and presets) is found by `utils.paths.configs_dir()` in this
  order: `RADTHERM_CONFIGS_DIR`, the PyInstaller bundle, the installed package
  (`radtherm/_configs`, added to the wheel), the source checkout.
- **GUI resources** (`interface/resources/`: stylesheets, SVG icon) sit next to their module.

## 7. Packaging and release

| Piece | File |
|---|---|
| One-folder Windows build (`RADTHERM.exe` windowed GUI, `radtherm-cli.exe` console CLI, shared `_internal/`) | `packaging/radtherm.spec` |
| Installer (Start-menu group, icon, uninstaller, disclaimer page, per-user or all-users) | `packaging/installer.iss` |
| End-to-end build check of a frozen or installed folder (`RADTHERM.exe --self-test`) | `src/radtherm/interface/self_test.py`, `scripts/check_frozen_build.py` |
| Local build of everything + report | `scripts/build_release.py` |
| CI: tests on Windows / Linux × Python 3.11–3.13 | `.github/workflows/ci.yml` |
| Release on a `v*` tag: tests, build, checks, installer, GitHub Release | `.github/workflows/release.yml` |

See [packaging/README.md](../packaging/README.md) for the build commands.

## 8. Testing

- `tests/unit/` (physics, solver, config, services, architecture), `tests/verification/` (V1–V10),
  `tests/integration/`, `tests/gui/` (pytest-qt, `QT_QPA_PLATFORM=offscreen`, static 3D fallback),
  `tests/stress/` (Hypothesis draws through the services).
- Gates: ruff (lint + format), `mypy --strict` on `src/radtherm`, ≥ 80 % overall and ≥ 90 %
  physics / solver coverage.

## 9. Decision records

| ADR | Title |
|---|---|
| [ADR-0001](adr/0001-src-layout-and-layering.md) | `src/` layout and layered architecture |
| [ADR-0002](adr/0002-tabulated-scenario.md) | `tabulated` transient scenario kind (v2.0) |
| [ADR-0003](adr/0003-power-plant-tab.md) | Seventh "Power Plant" tab and `Ctrl+7` (v2.0) |
| [ADR-0004](adr/0004-panda3d-embedding.md) | Panda3D for the plant world, embedded in Qt (v2.0, proposed) |

Phase-by-phase design decisions are in [`docs/phases/`](phases/) and the decisions log of
[`docs/PROGRESS.md`](PROGRESS.md).
