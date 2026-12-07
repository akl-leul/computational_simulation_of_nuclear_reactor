# Phase 00 — Repository Scaffold & Tooling

**Status:** ✅ APPROVED 2026-12-07 — merged to `main`, tag `phase-00`
**Owner (review):** Leul A. Kassahun (repo structure, CI) · Siyam S. Buzuneh (docs) · Mulisa T. Chali (test config)
**Date:** 2026-12-07

---

## 1. Objective

Create an empty but production-shaped RADTHERM repository: the full `src/` layout from the master
prompt §5 with stub modules, packaging/tool configuration, quality gates (ruff, mypy --strict,
pytest + coverage), pre-commit, CI, logging setup, the exception hierarchy, a working
`python -m radtherm --version`, one smoke test, and ADR-0001. **No physics, solver, GUI or
visualization logic is written in this phase.**

---

## 2. Current state of the workspace (observed)

| Item | Observed |
|---|---|
| Folder `D:\computational_simulation_of_nuclear_reactor` | empty, **not** a git repository |
| Python | 3.13.9 (default), 3.14 also installed |
| git | 2.51.0 |
| ruff / mypy | not installed globally (will be installed into `.venv`) |

Repository root = this folder (the files go directly here, not into a nested `radtherm/` subfolder;
the tree in §5 of the master prompt is shown relative to the repo root).

---

## 3. Files to create

All paths relative to `D:\computational_simulation_of_nuclear_reactor\`.

### 3.1 Root
| File | Content |
|---|---|
| `pyproject.toml` | hatchling build; project metadata; deps with lower bounds; extras `coolprop`, `dev`; `radtherm` console script → `radtherm.cli:main`; GUI script `radtherm-gui` → `radtherm.app:main`; ruff, mypy, pytest, coverage config |
| `README.md` | short description, educational-use disclaimer, dev setup (Windows + Linux), status |
| `CHANGELOG.md` | Keep a Changelog, `[Unreleased]` section |
| `CONTRIBUTING.md` | gated phase workflow, branch naming, Conventional Commits, quality commands |
| `LICENSE` | MIT (see open question Q1) |
| `CLAUDE.md` | master prompt §1 (gated cycle) + §6 (standards) + §9 (hard rules) + session-continuity rule |
| `.gitignore` | Python, `.venv`, caches, `artifacts/**` except `.gitkeep`, `reports/**` except `.gitkeep`, build/dist |
| `.editorconfig` | utf-8, LF, 4-space Python, 2-space YAML/TOML |
| `.pre-commit-config.yaml` | ruff (lint + format), mypy (local hook using the venv), trailing whitespace, end-of-file, check-toml/yaml, large files |

### 3.2 GitHub
| File | Content |
|---|---|
| `.github/workflows/ci.yml` | on push + PR: matrix {ubuntu-latest, windows-latest} × {3.11, 3.12}; install `.[dev]`; `ruff check`, `ruff format --check`, `mypy src`, `pytest --cov`; Linux sets `QT_QPA_PLATFORM=offscreen` (GUI/3D system libs added in later phases) |
| `.github/workflows/release.yml` | **placeholder** with a single job that echoes "implemented in Phase 14" and triggers only on tag `v*` |
| `.github/CODEOWNERS` | folder → role mapping from §8 (GitHub handles unknown → placeholders, see Q2) |
| `.github/PULL_REQUEST_TEMPLATE.md` | phase, checklist (tests, lint, mypy, PROGRESS.md updated, reviewers per §8) |

### 3.3 Configs
- `configs/logging.toml` — dictConfig in TOML: console handler (INFO), rotating file handler (DEBUG, 1 MB × 5); file path filled at runtime from platformdirs.
- `configs/presets/.gitkeep` (presets themselves come in Phase 1).

### 3.4 Package `src/radtherm/`
Implemented in this phase (real code, typed, tested):
- `__init__.py` — exports `__version__`.
- `version.py` — `__version__ = "0.0.1"` (single source; hatch reads it dynamically).
- `__main__.py` — delegates to `cli.main()`.
- `cli.py` — `argparse` CLI: `--version` and a `run` sub-command **stub** that exits with "not implemented until Phase 5" (exit code 2). Returns int exit codes.
- `app.py` — stub `main()` that prints "GUI arrives in Phase 12" (no Qt import yet).
- `utils/exceptions.py` — `RadthermError` → `ConfigError`, `PhysicsRangeError`, `ConvergenceError` (carries `iterations`, `residual` diagnostics), `ExportError`.
- `utils/logging_setup.py` — `configure_logging(config_path: Path | None = None, level: str | None = None) -> str` loads `configs/logging.toml` (falls back to a built-in default if missing), resolves the log dir via `platformdirs.user_log_dir("radtherm")`, creates it, and returns a new **run ID** (`YYYYmmdd-HHMMSS-<6 hex>`) injected into every record via a `logging.Filter`.
- `utils/paths.py` — `project_root()`, `configs_dir()`, `user_log_dir()`, `user_data_dir()`.
- `utils/units.py` — only `celsius_to_kelvin` / `kelvin_to_celsius` (+ named constant `ZERO_CELSIUS_K = 273.15`); further conversions added when needed.

Stubs only (module docstring stating purpose + owning member + the phase that implements it; no logic):
`config/{geometry,materials,operating,numerics,scenarios,loader}.py`, `domain/`, `physics/*` (9 modules), `solver/*` (7), `services/`, `io/`, `visualization/` incl. `scene/`, `blueprint/`, `flow/`, `camera/`, `recording.py`, `engineering_plots.py`, `temperature_map.py`, `flow_visualization.py`, `reactor_3d.py`; `interface/*` (12 modules) + `interface/resources/.gitkeep`; `validation/{analytical,conservation,sensitivity}.py`; `utils/__init__.py`. Every package directory gets `__init__.py`.

> **Note on `io/`:** a sub-package named `radtherm.io` is fine (absolute imports never shadow the stdlib `io`), but **module files inside `radtherm/` must never be run as scripts**. Documented in ADR-0001.

> **Note on `interface/` stubs:** stub modules do **not** import PySide6 in Phase 0, so mypy and tests pass without a display. Real Qt code starts in Phase 12.

### 3.5 Tests
- `tests/conftest.py` — sets `QT_QPA_PLATFORM=offscreen` and `PYVISTA_OFF_SCREEN=true` env defaults; `tmp_log_dir` fixture.
- `tests/unit/test_smoke.py` — package imports; `__version__` matches PEP 440.
- `tests/unit/test_cli.py` — `python -m radtherm --version` via subprocess prints the version, exit 0; `run` stub returns 2.
- `tests/unit/test_exceptions.py` — hierarchy (`issubclass`), `ConvergenceError` carries diagnostics.
- `tests/unit/test_logging_setup.py` — creates the log file in a temp dir, run ID format, run ID appears in log records; fallback when config file is missing.
- `tests/unit/test_units.py` — °C↔K round-trip (hypothesis).
- `tests/unit/test_architecture.py` — **layering guard**: AST-scans `config/`, `domain/`, `physics/`, `solver/` and fails if any imports `PySide6`, `pyvista`, `pyvistaqt`, `vtk`, `matplotlib`, or `radtherm.interface` / `radtherm.visualization`. Also fails if `visualization/` imports `PySide6`. This enforces Hard Rule 5 from day one.
- Empty `tests/integration/`, `tests/verification/`, `tests/gui/` with `__init__.py`/`.gitkeep`.

### 3.6 Docs
- `docs/PROGRESS.md` — table of Phases 0–14, all ⏳ except Phase 0 = 🔄 PLAN; "Current phase / step" header; log section for reports.
- `docs/phases/phase-00-scaffold.md` — this file (report appended at REPORT step).
- `docs/adr/0001-src-layout-and-layering.md` — context, decision (src layout; layers core → services → interface; visualization has no Qt; dependency direction), consequences, enforcement (architecture test).
- `docs/architecture.md`, `docs/theory.md`, `docs/user_manual.md`, `docs/verification_report.md` — headed placeholders stating which phase fills them.

### 3.7 Other folders
`packaging/assets/.gitkeep`, `packaging/README.md` (filled Phase 14), `scripts/.gitkeep`, `artifacts/.gitkeep`, `reports/.gitkeep`.

---

## 4. Design decisions

| # | Decision | Rationale / rejected alternatives |
|---|---|---|
| D1 | **Build backend: hatchling**, dynamic version from `src/radtherm/version.py` | Simpler config than setuptools for src layout. setuptools rejected only for verbosity. |
| D2 | **Python support: 3.11–3.13** (`requires-python = ">=3.11"`); local `.venv` built with **Python 3.13** | 3.13 is what is installed. 3.14 rejected for the venv: PySide6/VTK wheels for 3.14 are not guaranteed. CI matrix stays 3.11/3.12 per the prompt (see Q3 about adding 3.13). |
| D3 | **Install all runtime deps now** (numpy, scipy, pandas, matplotlib, pyvista, pyvistaqt, PySide6, pydantic≥2, platformdirs, tomli-w, imageio, imageio-ffmpeg) | Catches wheel/install problems on Windows on day one. Only the lightweight ones are imported in Phase 0. |
| D4 | **Lower-bound pins**, e.g. `numpy>=1.26`, `scipy>=1.11`, `pydantic>=2.6`, `PySide6>=6.6`, `pyvista>=0.43`, `pyvistaqt>=0.11`, `matplotlib>=3.8`, `pandas>=2.1` (final numbers checked against what resolves on 3.13 at EXECUTE time and reported) | Per §6. No upper caps (avoids resolver pain); a `requirements-lock.txt` is out of scope for now. |
| D5 | **mypy `strict = true`** on `src/radtherm`; per-module `ignore_missing_imports` only for third-party packages lacking stubs (`pyvista`, `pyvistaqt`, `vtk`, `CoolProp`, `imageio`) | §6. |
| D6 | **ruff**: line length 100, target py311, rule sets `E,F,W,I,N,UP,B,SIM,RUF,D` with `pydocstyle convention = "google"`; `D` relaxed in `tests/` | §6 Google-style docstrings. |
| D7 | **Coverage gates**: `fail_under = 80` overall configured now; the ≥ 90 % `physics/`+`solver/` gate is added in Phase 2+ (in Phase 0 those packages are empty stubs, so the gate would be meaningless) | Honest: avoids a vacuous pass. |
| D8 | **CLI: argparse** (stdlib), not click/typer | No extra dependency; enough for `run --config --mode --out`. |
| D9 | **Logging config in TOML** parsed with stdlib `tomllib` → `logging.config.dictConfig` | §6 requires `configs/logging.toml`. |
| D10 | **Run ID** = timestamp + 6 hex chars from `secrets.token_hex(3)` | Human-sortable and unique enough per machine. |
| D11 | **Git bootstrap**: `git init -b main`; first commit on `main` = this plan + `docs/PROGRESS.md` + `.gitignore` (so `main` exists); then branch `phase/00-scaffold` for everything else | The gated cycle requires branching from `main`, which does not exist yet. |
| D12 | **Architecture test** (§3.5) instead of only a convention | Hard Rule 5 is checked automatically. |

No physics equations are implemented in this phase.

---

## 5. Test plan

| Test | Proves | Pass threshold |
|---|---|---|
| `test_smoke::test_import_package` | package installs and imports from `src/` | no exception |
| `test_smoke::test_version_pep440` | version string is valid | regex match |
| `test_cli::test_module_version` | `python -m radtherm --version` works | exit 0, stdout contains `__version__` |
| `test_cli::test_run_not_implemented` | stub sub-command is explicit, not silent | exit 2, message mentions Phase 5 |
| `test_exceptions::test_hierarchy` | all 4 errors derive from `RadthermError` | all True |
| `test_exceptions::test_convergence_diagnostics` | diagnostics kept | attributes equal inputs |
| `test_logging_setup::test_creates_rotating_file` | file handler writes into the given dir | file exists, non-empty after a log call |
| `test_logging_setup::test_run_id_in_records` | run ID injected | ID string present in log line |
| `test_logging_setup::test_fallback_without_config` | missing TOML doesn't crash | logging works, WARNING emitted |
| `test_units::test_round_trip` (hypothesis) | °C↔K inverse | abs error < 1e-9 |
| `test_architecture::test_core_has_no_gui_imports` | Hard Rule 5 | zero forbidden imports |
| `test_architecture::test_visualization_has_no_qt` | §5 layering | zero PySide6 imports |

Gates run at TEST step: `ruff check .`, `ruff format --check .`, `mypy src`, `pytest -q --cov=radtherm --cov-report=term-missing` (target ≥ 80 % overall; stubs are docstring-only so they don't dilute coverage).

CI: `ci.yml` is validated by YAML lint locally. **It can only actually run once the repo is pushed to GitHub** (see Q4) — I will not claim CI passes until it has run.

---

## 6. Risks / open questions for you

- **Q1 — License.** No license was specified. I propose **MIT** with the copyright "RADTHERM Group 3, Shaggar Institute of Technology". OK, or do you need a different one (or "All rights reserved" for a course submission)?
- **Q2 — CODEOWNERS handles.** I don't have the GitHub usernames of the five members. I'll use placeholders like `@leul-kassahun-TODO` (commented so GitHub doesn't error). Send me the real handles whenever you have them.
- **Q3 — Python 3.13.** Your machine has 3.13 (and 3.14) but no 3.11/3.12. CI per spec tests 3.11/3.12; I'd like to **add 3.13 to the CI matrix** so the version you actually develop on is also tested. OK?
- **Q4 — GitHub remote.** Is there a GitHub repository to push to? Without one, CI and (later) `release.yml` can't run. I will not create a remote or push anything unless you tell me to.
- **Q5 — Dependency install size.** Installing PySide6 + VTK/PyVista now is ~600–800 MB in `.venv` and needs internet. Fine to do in Phase 0, or should heavy GUI/3D deps be deferred until Phase 10/12 (they would then still be listed in `pyproject.toml`)?
- **Q6 — Repo root.** I'm treating `D:\computational_simulation_of_nuclear_reactor` itself as the repo root (no nested `radtherm/` folder). Confirm.
- **Risk — Windows paths with OneDrive/antivirus** can slow pip/VTK installs; not blocking.
- **Risk — §5 lists `interface/viewer_3d.py` etc. as stubs**: harmless now, but empty stubs count as files with 0 statements for coverage, so they don't affect the 80 % gate.

## Report — Phase 00 — Repository Scaffold & Tooling — READY FOR REVIEW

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
