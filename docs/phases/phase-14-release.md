# Phase 14 — Packaging, Docs & Release v1.0.0

**Status:** 🟡 READY FOR REVIEW (plan approved 2026-12-07 with the proposed defaults Q1–Q9)
**Branch (on GO):** `phase/14-release`
**Owner (review):** Leul A. Kassahun (resource paths, PyInstaller spec, self-test, installer,
release workflow) · Siyam S. Buzuneh (README, user manual, architecture, screenshots) · Mulisa
T. Chali (regenerated verification report) · Geleta S. Jarso / Imran N. Abajebal (theory manual:
the conduction / gap and the hydraulics sections, equations and references)

---

## 1. Objective

Master prompt, Phase 14 ("shippable product"). Exit criteria:

1. A PyInstaller **one-folder** build that launches on a clean Windows machine, with the VTK and
   Qt plugins bundled correctly and the hidden imports tested.
2. An Inno Setup installer `RADTHERM-Setup-1.0.0.exe` with a Start-menu shortcut, an icon and an
   uninstaller.
3. `.github/workflows/release.yml` builds the installer on a tag `v*` and attaches it to a
   GitHub Release.
4. Final docs: `README.md` (install, quick start, screenshots, disclaimer), `docs/user_manual.md`,
   `docs/theory.md`, `docs/architecture.md`, the regenerated verification report, and
   `CHANGELOG.md` with a 1.0.0 section.
5. The tag `v1.0.0`.
6. The report gives the installer size and the cold-start time.

No new physics, numerics or GUI features. The only code changes are the ones a frozen build
needs (§3.1–§3.3).

## 2. Files

| Path | Change |
|---|---|
| `src/radtherm/version.py` | `__version__ = "1.0.0"` |
| `pyproject.toml` | classifier `Development Status :: 5 - Production/Stable`; hatch `force-include` of `configs/` as `radtherm/_configs` in the wheel |
| `src/radtherm/utils/paths.py` | `configs_dir()` resolves, in this order: `RADTHERM_CONFIGS_DIR`, the PyInstaller bundle (`sys._MEIPASS/configs`), the package data (`radtherm/_configs`), the source checkout (`configs/`). New helper `is_frozen()` |
| `src/radtherm/utils/logging_setup.py` | no console handler when `sys.stderr is None` (a windowed frozen exe has no console); the rotating file handler stays |
| `src/radtherm/app.py` | hidden option `--self-test[=PATH]`: open the window, run the steady reference case, show each tab once (3D and Flow included), export a results folder to a temp dir, write a JSON report (version, frozen, timings: process start → window shown, run, export; interactive 3D available or static fallback; errors), close, exit 0 or 1. No dialogs |
| `scripts/make_icon.py` | **new**: renders `interface/resources/radtherm.svg` with `QSvgRenderer` into `packaging/assets/radtherm.ico` (16, 24, 32, 48, 64, 128, 256 px) |
| `packaging/assets/radtherm.ico` | **new** (generated, committed) |
| `packaging/radtherm.spec` | **new**: one-folder `dist/RADTHERM/` with two exes: `RADTHERM.exe` (windowed GUI) and `radtherm.exe` (console CLI) sharing one `_internal/`. Data: `configs/`, `interface/resources/`. Hidden imports and collections in §3.2. Excludes: tkinter, pytest, hypothesis, IPython, CoolProp, unused Qt modules |
| `packaging/installer.iss` | **new**: Inno Setup 6 script (§3.4) |
| `packaging/disclaimer.txt` | **new**: the educational-use disclaimer shown before installing (same text as the About dialog) |
| `scripts/build_release.py` | **new**: one command for the whole Windows build: icon → PyInstaller → frozen self-tests → Inno Setup (if `iscc` is found) → `artifacts/phase-14/build.md` (sizes, timings) |
| `scripts/check_frozen_build.py` | **new**: runs `RADTHERM.exe --self-test` and `radtherm.exe run --preset pwr_reference --mode steady` from the dist (or installed) folder with a stripped environment (§3.3), measures the cold start and five warm starts; used by `build_release.py` and the workflow |
| `.github/workflows/release.yml` | **replaces the placeholder** (§3.5) |
| `README.md` | final: what it is, disclaimer, install (installer, or from source), quick start (GUI and CLI), screenshots, features, docs links, team, license |
| `docs/user_manual.md` | **written** (§3.6) |
| `docs/theory.md` | **finalized**: Phase-14 note removed, equation numbering checked against §2.4, the assumptions / validity table, references |
| `docs/architecture.md` | **written**: layers and the enforced import rules, package map, data flow (case → solver → result → services → GUI), threading model, logging / run IDs, settings, packaging layout, ADR index |
| `docs/verification_report.md` + `docs/figures/verification/*` | regenerated with `scripts/generate_verification_report.py` (full, not `--quick`) |
| `docs/figures/gui/*.png` | **new**: about six GUI screenshots for the README and manual, downscaled to 1280 px wide (artifacts stay untracked) |
| `packaging/README.md` | how to build the folder and the installer locally; what the workflow does |
| `CHANGELOG.md` | `[Unreleased]` → `[1.0.0] - <date>` with Added / Known limitations |
| `tests/unit/test_paths.py`, `tests/unit/test_logging_setup.py` | resolution order, frozen simulation, no-console logging |
| `tests/gui/test_self_test.py` | **new**: `--self-test` in-process (offscreen) |
| `tests/unit/test_release_files.py` | **new**: version consistency, icon, spec, workflow and docs checks (§4) |
| `tests/packaging/test_wheel.py` | **new**, marked `slow`: build the wheel, check the configs are inside, install into a temp venv-free target and load a preset |

## 3. Design

### 3.1 Resources in installed and frozen builds

Today `configs_dir()` is `<repo>/configs`, found from the source file's location. That breaks in
a wheel install and in a PyInstaller bundle. The new resolution order (first existing wins):

1. `RADTHERM_CONFIGS_DIR`: explicit override (tests, advanced users);
2. frozen: `Path(sys._MEIPASS) / "configs"` (the spec copies `configs/` there);
3. package data: `importlib.resources.files("radtherm") / "_configs"` (the wheel);
4. source checkout: `<repo>/configs` (development, unchanged behaviour).

Nothing found → `ConfigError` naming the four places. GUI resources (`interface/resources`) are
already found next to their module, so the spec only copies the folder.

*Rejected:* moving `configs/` into `src/radtherm/`, which would mean a large diff, and CLAUDE.md and
the docs name `configs/logging.toml`.

### 3.2 PyInstaller spec

- Python 3.13 from `.venv`, PyInstaller ≥ 6.3 (6.22 installed), with `pyinstaller-hooks-contrib`.
- **Hidden imports / collections** (each one checked by the frozen self-test, not assumed):
  - `vtkmodules`: `collect_submodules("vtkmodules")` limited to the modules PyVista loads
    (`vtkRenderingOpenGL2`, `vtkInteractionStyle`, `vtkRenderingFreeType`, `vtkIOImage`, …),
    plus `vtkmodules.qt`;
  - `pyvista` data (themes, fonts), `pyvistaqt`;
  - PySide6 plugins `platforms`, `styles`, `imageformats` (svg, ico), `iconengines` (svg icon);
  - matplotlib backends `qtagg`, `agg`, `pdf`;
  - `scipy.sparse.linalg`, `scipy.special`;
  - `openpyxl`, `imageio_ffmpeg` with its ffmpeg binary (MP4 export);
  - `platformdirs` Windows backend.
- **Excludes**: tkinter, pytest, hypothesis, IPython, CoolProp (optional extra), and Qt modules
  RADTHERM does not use (WebEngine, Quick / QML, 3D, Multimedia, Charts, DataVisualization).
- Version resource (file / product version 1.0.0, company "RADTHERM Group 3, Shaggar Institute of
  Technology", description "RADTHERM — educational PWR fuel-channel thermal-hydraulics") and the
  icon on both exes.
- UPX off (fewer antivirus false positives, faster start).

### 3.3 Self-test and the "clean machine" check

`RADTHERM.exe --self-test=<json>` exercises everything a hidden import can break: Qt platform and
style plugins, the SVG icon, the logging config, the presets, both solvers' imports, matplotlib
figures, the blueprint PDF, VTK rendering (interactive if OpenGL is available, else the static
fallback, which still renders through VTK), the Excel and MP4 writers (a 10-frame MP4), and the
settings file (pointed at a temp file).

`check_frozen_build.py` runs it with a **stripped environment**: `PATH` = System32 only, no
`PYTHON*`, `QT_*` or `VIRTUAL_ENV` variables, the working directory a fresh temp folder, and
`RADTHERM_SETTINGS_FILE` pointing to a temp file. That approximates a machine without Python or
Qt.

A truly clean machine is not available here; see Q2.

**Cold start:** wall time from `CreateProcess` (`time.perf_counter_ns` in the parent just before
`Popen`) to the window's first `show`, which the exe reports in its JSON on the same machine
clock (`time.time()`). Reported values:
- the first launch after a fresh build or install (the "cold" value: OS file cache partly warm,
  which is stated in the report);
- the median of five more launches (warm).

### 3.4 Installer (Inno Setup 6)

- `AppId` fixed GUID; `AppName` RADTHERM; `AppVersion` 1.0.0, read from the same version by
  `build_release.py` (`/DAppVersion=…`); publisher "RADTHERM Group 3, Shaggar Institute of
  Technology".
- Default dir `{autopf}\RADTHERM`; `PrivilegesRequiredOverridesAllowed=dialog`, so a user can
  install per-user without admin.
- Pages: welcome, license (MIT `LICENSE`), information before install
  (`packaging/disclaimer.txt`), directory, Start-menu group, optional desktop icon, install.
- Start-menu group: **RADTHERM** (GUI), **RADTHERM command line** (opens `cmd` in the install
  folder), **Uninstall RADTHERM**. Icon `radtherm.ico`. "Launch RADTHERM" checkbox at the end.
- Uninstaller: Inno's standard one; it removes the program folder. The user's logs and settings
  (platformdirs folders) are kept and the uninstall page says where they are.
- `Compression=lzma2/ultra64`, `SolidCompression=yes`, `ArchitecturesInstallIn64BitMode=x64compatible`,
  `MinVersion=10.0`.
- Output `dist/installer/RADTHERM-Setup-1.0.0.exe`.
- **Local installer test** (if Q1 allows): a silent per-user install into a temp folder
  (`/VERYSILENT /SUPPRESSMSGBOXES /CURRENTUSER /DIR=…`), then `check_frozen_build.py` on the
  installed folder, then a silent uninstall. Check the Start-menu shortcuts before and after
  (they exist, then they're gone) and that the folder was removed.

### 3.5 Release workflow (`release.yml`)

On push of a tag `v*`, `windows-latest`, Python 3.13:

1. Check out; check that the tag equals `v` + `radtherm.__version__`, else fail.
2. `pip install -e .[dev]`; run the full test gates (ruff, mypy, pytest with
   `QT_QPA_PLATFORM=offscreen`, core coverage ≥ 90 %).
3. `python scripts/build_release.py --ci`: the GUI self-test runs with
   `QT_QPA_PLATFORM=offscreen`, because the runners have no GPU session.
4. Inno Setup: use `iscc` if it is on the runner image, else `choco install innosetup -y`.
5. Upload `RADTHERM-Setup-<v>.exe` and `build.md` as workflow artifacts.
6. `gh release create <tag> <installer> --title "RADTHERM <v>" --notes-file <CHANGELOG section>`
   with `permissions: contents: write` and `GITHUB_TOKEN`. No third-party release action.

This workflow can only run once the repository is pushed to GitHub with the tag (Q3). Locally it
is checked by a parse test (§4) and by running the same `build_release.py` it calls.

### 3.6 User manual (outline)

1. What RADTHERM is and is not (disclaimer, "not CFD", numerical verification only).
2. Installing: the installer, an unsigned-exe SmartScreen note, or from source. Uninstalling, and
   where logs and settings live.
3. First run: the window tour (dock, tabs, menus, status bar), with screenshots.
4. Parameters: one table generated from the `FieldSpec`s (label, unit, default, valid range), so
   it cannot drift from the code. Presets; open / save a case.
5. Running: steady and transient (the five scenarios), pause / cancel, the time cursor.
6. Results: Summary, 2D plots, Blueprint, 3D View, Flow / Ride the Flow, Data Table, the °C / K
   switch.
7. Exporting (each format, the results folder, MP4).
8. Errors, warnings and the run log (what each dialog means, what to try).
9. Settings, themes and keyboard shortcuts (the table generated from `SHORTCUTS`).
10. Command line (`radtherm run …`).
11. Limitations and validity ranges (single-phase, no boiling / CHF, no neutronics), with links
    to the theory manual and the verification report.
12. Troubleshooting: no OpenGL / static 3D, slow export of long transients, where to send logs.

The two generated tables come from a small `scripts/docs_tables.py`, and a test checks that they
are current.

## 4. Test plan

| Test | Proves | Pass threshold |
|---|---|---|
| `test_configs_dir_resolution` | env override, frozen (`sys.frozen` / `_MEIPASS` monkeypatched to a temp tree), package data and source checkout are tried in order; none found → `ConfigError` naming the four places | exact |
| `test_logging_without_console` | with `sys.stderr = None`, setup succeeds, records reach the file, no console handler | exact |
| `test_self_test_offscreen` (GUI) | `main(["--self-test=<tmp>.json"])` returns 0; the JSON has version 1.0.0, all steps ok, timings > 0, a results folder with CSV / JSON / XLSX / PNG / PDF, and an MP4 with ≥ 10 frames | exact |
| `test_self_test_reports_failure` (GUI) | a step forced to fail (monkeypatched export) → exit 1 and the error recorded, no dialog left open | exact |
| `test_version_consistency` | `version.py`, the CHANGELOG top section, the `installer.iss` default and the README badge all say 1.0.0 | exact |
| `test_icon` | `radtherm.ico` holds the 7 sizes, 16–256 px | exact |
| `test_release_workflow` | YAML parses; triggers only on `v*` tags; runs on Windows; has the tag / version check, the test gates, the build script, Inno Setup, and `gh release create` with `contents: write` | exact |
| `test_spec_and_installer_files` | the spec lists the data folders and the two exes; the `.iss` has the Start-menu entries, icon, uninstall entry, disclaimer page and output name | exact |
| `test_docs` | every relative link in README / docs resolves; README, manual and theory carry the disclaimer; no doc claims experimental validation; the generated tables are current | exact |
| `test_wheel_contains_configs` (slow) | the built wheel contains `radtherm/_configs/logging.toml` and the three presets, and a preset loads from an installed copy | exact |
| Frozen build (`check_frozen_build.py`) | the GUI self-test and the CLI steady run succeed from `dist/RADTHERM` with the stripped environment | exit 0 |
| Installed build (if Q1) | the same checks on the silently installed folder; the uninstall removes the folder and the shortcuts | exit 0 |
| Existing suite | no regressions; physics / solver coverage | all pass; ≥ 90 % |

Artifacts in `artifacts/phase-14/`:
- `build.md` (dist folder size, installer size, cold and warm start, self-test JSON);
- `selftest.json`;
- installer screenshots (wizard pages: widget grabs are not possible for another process, so
  only if Q1 allows an interactive install; otherwise none);
- the final README / manual screenshots (also in `docs/figures/gui/`).

## 5. Risks / open questions

- **Q1 — Inno Setup is not installed on this machine.** Without it the installer can only be
  built in CI.
  - *Proposed:* you install Inno Setup 6 yourself (e.g. `winget install JRSoftware.InnoSetup`,
    or from jrsoftware.org), so I can build and test the installer locally, including the silent
    install / uninstall test of §3.4.
  - *Alternative:* the installer is built in CI only. Then the report gives the dist folder size
    and the CI-built installer size only after the first tag push.
- **Q2 — "Clean Windows machine".** I have no clean machine. *Proposed:* the stripped-environment
  check (§3.3) here, plus the same self-test on the GitHub `windows-latest` runner (clean VM)
  once pushed. Optional: if you enable Windows Sandbox (a Windows feature, your call), I give you
  a `.wsb` file that maps the installer in, and you run it there. The report will say exactly
  which of these were done.
- **Q3 — No Git remote is configured, and you asked me never to push.** `release.yml` can be
  written and parse-tested but not run, and the tag `v1.0.0` will be local only. *Proposed:* on
  `APPROVED` I tag `phase-14` and `v1.0.0` locally; the GitHub Release happens when you add a
  remote and push the tag (or tell me to).
- **Q4 — Code signing.** The exes and the installer will be **unsigned** (no certificate).
  Windows SmartScreen and some antivirus tools may warn. *Proposed:* unsigned for 1.0.0,
  documented in the README and manual (UPX off to reduce false positives).
- **Q5 — Bundle contents.** CoolProp (optional extra) is left out of the bundle, so the frozen
  app uses the default property provider. The ffmpeg binary (~80 MB on disk) is included so MP4
  export works. *Proposed:* as stated. The expected size is 500–900 MB unpacked and 200–350 MB
  for the installer, but these are guesses until measured: the real numbers go in the report.
- **Q6 — Screenshots in the repository.** Artifacts are untracked, but README / manual
  screenshots must be in git. *Proposed:* about six PNGs downscaled to 1280 px wide (about 1–2 MB
  in total) in `docs/figures/gui/`.
- **Q7 — OpenGL on machines without a GPU driver** (VMs, Sandbox, CI runners). VTK needs OpenGL
  ≥ 3.2. The GUI already has a static fallback when there is no interactive GL. On a real desktop
  with a broken driver, the interactive view may fail to create. *Proposed:* the self-test
  records which mode was used, and the manual's troubleshooting section covers it. No bundled
  Mesa (scope / size).
- **Q8 — Development status classifier.** *Proposed:* `5 - Production/Stable` for the 1.0.0
  package, with the README disclaimer making clear it is an educational tool. Alternative:
  `4 - Beta`.
- **Q9 — Phase 13 known issue (17 s export of long transients on the GUI thread).** *Proposed:*
  leave it for after 1.0.0 (no new features in this phase) and list it under Known limitations
  in the CHANGELOG and manual. Alternative: move that export to the worker thread in this phase.
- **Linux:** the master prompt asks for a Windows installer only. Linux users install from source
  (`pip install .`), and the wheel test covers that path.
