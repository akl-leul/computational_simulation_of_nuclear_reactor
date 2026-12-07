# ADR-0001: `src/` layout and layered architecture

- **Status:** Accepted (Phase 00)
- **Date:** 2026-12-07

## Context

RADTHERM combines a numerical core (physics models and solvers that must be verifiable and
fast to test) with heavy presentation technology (PySide6, PyVista/VTK, matplotlib). Students
with different roles work on different parts in parallel, and the final product is packaged
with PyInstaller.

## Decision

1. **`src/` layout.** The package lives in `src/radtherm/` and is installed in editable mode.
   Tests therefore import the *installed* package, not files that happen to be on the current
   directory, which catches packaging mistakes early.
2. **Layers and allowed dependency direction** (an arrow means "may import"):

   ```mermaid
   flowchart LR
     interface["interface (PySide6)"] --> services
     interface --> visualization
     services --> solver
     services --> io
     services --> visualization
     visualization --> domain
     io --> domain
     solver --> physics
     solver --> domain
     physics --> config
     solver --> config
     domain --> config
     utils:::x
     classDef x fill:#eee
   ```

   - **Core** = `config`, `domain`, `physics`, `solver`: pure Python + NumPy/SciPy/pydantic.
     **Never** imports PySide6, PyVista, VTK, matplotlib, `interface`, `visualization` or
     `services`.
   - **`visualization`** builds matplotlib figures and PyVista meshes from result objects and
     **never** imports Qt. This lets figures and off-screen renders be tested headlessly.
   - **`interface`** (the only Qt code) talks to the core only through **`services`**.
   - **`utils`** (exceptions, logging, units, paths) may be imported by any layer.
   - **Exception (Phase 01):** `config` may import the **leaf** module
     `radtherm.physics.saturation` (IAPWS-IF97 T_sat(P)), which is needed to reject inlet and
     estimated outlet temperatures at or above saturation. That module imports nothing from
     radtherm except `utils`, so no import cycle is possible. No other `physics` module may be
     imported by `config`.
3. **Enforcement.** `tests/unit/test_architecture.py` parses every module with `ast` and fails
   on a forbidden import, and checks that `physics/saturation.py` stays a leaf and is the only
   physics module imported by `config`.
4. **Naming note.** The sub-package `radtherm.io` does not shadow the standard library `io`
   because all imports are absolute; modules inside `src/radtherm/` must never be executed as
   scripts (use `python -m radtherm`).

## Consequences

- The physics and solver code can be verified (V1–V10) without a display or GPU.
- The GUI can be replaced or run headless (CLI) without touching the core.
- Slight overhead: the GUI must go through service facades rather than calling solvers directly.
