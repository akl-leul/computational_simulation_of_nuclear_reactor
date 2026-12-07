# RADTHERM — Project Progress

> Single source of truth for project status (Hard Rule 7). Updated at every PLAN, REPORT and APPROVED step.

**Current phase:** Phase 01 — Configuration & Domain Model
**Current step:** EXECUTE

Legend: ⏳ not started · 🔄 in progress · 🟡 ready for review · ✅ approved & merged

| Phase | Name | Status | Plan |
|---|---|---|---|
| 00 | Repository Scaffold & Tooling | ✅ approved, tag `phase-00` | [phase-00-scaffold.md](phases/phase-00-scaffold.md) |
| 01 | Configuration & Domain Model | 🔄 EXECUTE | [phase-01-config-domain.md](phases/phase-01-config-domain.md) |
| 02 | Heat Generation | ⏳ | — |
| 03 | Steady Radial Conduction (Fuel + Gap + Cladding) | ⏳ | — |
| 04 | Coolant Hydraulics & Heat-Transfer Correlations | ⏳ | — |
| 05 | Coolant Energy & Coupled Steady-State Solver | ⏳ | — |
| 06 | Transient Solver | ⏳ | — |
| 07 | Verification Suite & Auto Report | ⏳ | — |
| 08 | 2D Engineering Visualization | ⏳ | — |
| 09 | Blueprint Engineering Drawings | ⏳ | — |
| 10 | Realistic 3D Scene | ⏳ | — |
| 11 | Flow Animation & "Ride the Flow" | ⏳ | — |
| 12 | Desktop GUI (PySide6) | ⏳ | — |
| 13 | Hardening & Polish | ⏳ | — |
| 14 | Packaging, Docs & Release v1.0.0 | ⏳ | — |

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
