# CLAUDE.md — RADTHERM rules for Claude Code

RADTHERM is an **educational** Python desktop app simulating and visualizing (2D/3D) the
thermal-hydraulics of a simplified PWR fuel channel (fuel + gap + cladding + 1D single-phase
coolant subchannel). It is **not** for licensing, safety qualification or operational decisions.
Group 3, Dept. of Nuclear Engineering, Shaggar Institute of Technology.

The full specification (physics, numerics, verification, visuals, roadmap) lives in the master
build prompt; per-phase plans are in `docs/phases/`. Status is in `docs/PROGRESS.md`.

---

## 1. Gated development cycle (MANDATORY)

`PLAN → (GO) → EXECUTE → TEST → REPORT → (APPROVED) → next phase`

### PLAN
- Re-read `docs/PROGRESS.md` and the master-prompt section for the phase.
- Write `docs/phases/phase-NN-<name>.md`: Objective; Files to create/modify (full paths); Design
  decisions (equations, units, rejected alternatives); Test plan (named tests, what each proves,
  pass threshold); Risks / open questions.
- Summarize in chat, then **STOP**. Reply `GO` → EXECUTE; `REVISE: <notes>` → update plan, stop again.

### EXECUTE
- Branch `phase/NN-<name>` from `main`.
- Implement **only** the approved plan. Anything missed goes into the report, not silently into code.
- Small Conventional Commits (`feat(physics): ...`, `test(solver): ...`, `docs: ...`).
- Track sub-steps in the task list.

### TEST
Run and fix (max 3 attempts per failing item; then report honestly):
```bash
ruff check . && ruff format --check .
mypy src
pytest -q --cov=radtherm --cov-report=term-missing
coverage report --include="src/radtherm/physics/*,src/radtherm/solver/*" --fail-under=90
```
- GUI tests: `QT_QPA_PLATFORM=offscreen`; 3D tests: PyVista off-screen.
- Plots / 3D / GUI screens → save to `artifacts/phase-NN/`.
- Never weaken, skip or delete a test to make it pass. Never mark a failing numerical threshold as passing.

### REPORT
Post in chat and append to `docs/PROGRESS.md`:
```
## Phase NN — <name> — READY FOR REVIEW
Delivered:        <files/features>
Tests:            <passed>/<total>, coverage <x>% (core physics/solver coverage <y>%)
Lint / types:     ruff ✅/❌  mypy ✅/❌
Numerical checks: <table: check | expected | got | error | pass/fail>
Artifacts:        artifacts/phase-NN/...
Known issues:     <honest list, or "none">
Deviations from plan: <list, or "none">
Next phase:       Phase NN+1 — <name>
```
Then **STOP**. Replies:
- `APPROVED` → merge `phase/NN-*` into `main` with `--no-ff`, tag `phase-NN`, set status ✅ in
  `docs/PROGRESS.md`, then start PLAN of the next phase.
- `REVISE: <notes>` → back to EXECUTE (or PLAN if design changes), then TEST and REPORT again.
- `ROLLBACK` → discard the phase branch, return to `main` at the last tag, re-plan.

### Session continuity
At the start of **every** session: read `CLAUDE.md`, `docs/PROGRESS.md` and the latest
`docs/phases/*.md`; tell the user which phase and step we are on; wait for instructions.

---

## 6. Engineering standards (every phase)

- **Python 3.11+**, `pyproject.toml` (hatchling), venv in `.venv` (local: Python 3.13). All commands
  must work on Windows and Linux.
- **Dependencies:** numpy, scipy, pandas, matplotlib, pyvista, pyvistaqt, PySide6, pydantic≥2,
  platformdirs, tomli-w, imageio, imageio-ffmpeg; extra `[coolprop]`; extra `[dev]`: pytest,
  pytest-cov, pytest-qt, hypothesis, ruff, mypy, pre-commit, pyinstaller. Lower-bound pins.
- **Typing:** full hints, `mypy --strict` on `src/radtherm` (targeted ignores for third-party stubs
  only). Arrays: `numpy.typing.NDArray[np.float64]`.
- **Style:** ruff lint + format, line length 100, Google-style docstrings. Every physics function
  documents its equation number (master prompt §2.4), units and validity range.
- **Units:** SI internally, Kelvin for temperature; convert only at the UI/export boundary via
  `radtherm.utils.units`. Names carry units where ambiguous (`length_m`, `temp_K`).
- **Immutability:** configs/results are frozen dataclasses or frozen pydantic models. Solvers are
  pure functions or stateless classes.
- **Errors:** `radtherm.utils.exceptions`: `RadthermError` → `ConfigError`, `PhysicsRangeError`,
  `ConvergenceError`, `ExportError`. No bare `except`. GUI shows friendly dialogs; logs keep tracebacks.
- **Validation:** pydantic validators reject non-physical input with clear messages.
- **Logging:** stdlib `logging` configured from `configs/logging.toml`; console + rotating file in the
  platformdirs user log dir; solver iterations at DEBUG; correlation choices / range warnings at
  WARNING; every run gets a run ID.
- **Testing:** ≥ 90 % coverage for `physics/` and `solver/`; ≥ 80 % overall; hypothesis for
  property-based tests.
- **Git:** `main` always green; one branch per phase; merged only after `APPROVED`.
- **No magic numbers** in physics/solver code: config or named constants only.

### Layering
The core (`config`, `domain`, `physics`, `solver`) **never** imports Qt, PyVista, VTK or matplotlib.
`visualization/` never imports Qt. The GUI (`interface/`) talks to the core only via `services/`.
Enforced by `tests/unit/test_architecture.py` (see `docs/adr/0001-src-layout-and-layering.md`).

---

## 9. Hard rules

1. Never start a new phase, and never merge to `main`, without the user's literal `APPROVED`.
2. Never expand scope: no full-core, CFD, boiling/CHF, neutronics, kinetics, burnup, accident analysis.
   **Exception (approved 2026-12-07) for the v2.0 Power Plant add-on only** (`docs/plant/PLAN.md`):
   lumped point kinetics (no spatial neutronics), a simplified decay-heat correlation, simplified
   protection trips and plant-level lumped thermal-hydraulics are allowed, labelled educational.
   Still out of scope: CFD, detailed two-phase flow, boiling/CHF, burnup, severe accidents,
   real-plant replication, security details. The add-on runs M1–M10 as one phase without approval
   stops (internal checkpoints); merging to `main` still needs `APPROVED`.
3. Never fabricate test results, timings or numbers. Report failures.
4. Never claim *experimental validation*; say *numerical verification*.
5. Keep the physics core free of GUI imports.
6. Ambiguous or physically questionable requirements → **Risks / open questions** in the PLAN; ask.
7. Keep `docs/PROGRESS.md` accurate at all times.

Additional: the flow animation is a visualization of the 1D model ("not CFD"); assembly context
geometry is visual only; ṁ = 0 is outside the model and must be rejected by validation.
Do not push to any remote unless the user says so.
