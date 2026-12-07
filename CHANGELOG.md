# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-07

First release: an educational desktop application for the thermal-hydraulics of one simplified
PWR fuel channel. Numerically verified (V1–V10); not experimentally validated; not for
licensing, safety qualification or operational decisions.

### Added
- Phase 00: repository scaffold (`src/` layout), packaging metadata, ruff / mypy / pytest
  configuration, pre-commit hooks, CI workflow, logging setup with run IDs, exception hierarchy,
  `python -m radtherm --version`, layering architecture test, ADR-0001.
- Phase 01: validated, immutable case configuration (geometry with derived A / P_w / D_h,
  materials, operating conditions, numerics, transient scenarios), TOML load/save, presets
  `pwr_reference`, `low_flow`, `high_power`, IAPWS-IF97 saturation temperature for input
  validation, immutable domain result containers.
- Phase 02: heat generation q'''(z,t) = q'''₀ F(z) G(t) with sine, uniform and chopped-cosine
  axial shapes, exact cell averages, G(t) for all scenarios, power conversions; physics/solver
  ≥ 90 % coverage gate.
- Phase 03: steady radial conduction in fuel, gap and cladding (vertex-centred finite volumes,
  sparse block-diagonal solve over slices), analytical slice reference, V1/V2/V9 checks.
- Phase 04: coolant property providers (constant; optional CoolProp with fallback), u / Re / Pr
  and flow regimes, Dittus–Boelter / laminar Nu with transition blend, Colebrook friction factor,
  friction / local / elevation pressure drop with axial pressure profile, per-cell
  `channel_hydraulics`, V10 checks.
- Phase 05: steady upwind coolant energy march, Picard-coupled `SteadySolver` with
  under-relaxation and convergence history, full `SteadyResult` and summary metrics, CSV/JSON
  export, `SimulationService`, `radtherm run --mode steady`, V3/V4/V9 (coupled) checks.
- Phase 06: backward-Euler `TransientSolver` (all solid nodes + coolant in one sparse system, LU
  reuse), all four scenarios, steady initial condition, progress/cancel hooks, transient
  export and `radtherm run --mode transient`, V5/V7/V8 checks.
- Phase 07: verification suite V1–V10 as structured records (V6 mesh-refinement studies added),
  sensitivity helper (ṁ, q', h_gap, T_in), verification figures and the generated
  `docs/verification_report.md` (`scripts/generate_verification_report.py`).
- Phase 08: 2D engineering figures (radial, axial, heat generation, pressure, flow, r–z map,
  transient history), shared colour-blind-safe style with °C/K toggle, plot gallery script.
- Phase 09: blueprint engineering drawings generated live from the config (radial section with
  gap detail, broken-view longitudinal section with live T_b overlay and flow arrows,
  subchannel sheet with A / P_w / D_h, 17×17 lattice plan), three themes, title block,
  multi-page PDF / SVG / 300-dpi PNG export, blueprint gallery script.
- Phase 10: realistic 3D channel scene (PyVista): true-radius fuel / gap / clad / coolant
  meshes with the computed temperatures, pellet stack, plenum and spring; realistic, thermal and
  glow modes; quarter cutaway, exploded view, z-slice, Blueprint-3D; visual-only 17×17 assembly
  context; camera presets with eased transitions; transient playback with a time slider;
  HIGH / MEDIUM / LOW quality with GPU detection and fallback; render gallery script.
- Phase 11: flow animation of the 1D model (labelled "not CFD"): travel-time particles with an
  exact transit time, a visual 1/7-power-law / parabolic cross-section profile, T_b colouring,
  trails, optional labelled cosmetic jitter; near-wall T_w band, pressure band, velocity glyphs;
  playback 0.01–1× with scenario timeline events and flow state; "Ride the Flow" camera with a
  HUD of computed values, mini-map and T_b sparkline; fly-through camera; guided tour with
  captions from the results; MP4 / GIF recorder and scaled PNG; animated 2D flow schematic;
  flow demo script with an fps benchmark.
- Phase 12: PySide6 desktop GUI (`radtherm-gui`): parameter dock with presets and live
  validation, threaded runs with pause / cancel, Summary dashboard, 2D plots, live blueprint,
  interactive 3D view (static fallback without OpenGL), Flow tab with Ride the Flow HUD and
  timeline, Data Table, exports (CSV, JSON, Excel, PNG 1/2/4×, blueprint PDF, MP4, results
  folder), About dialog; Qt-free GUI services layer; `openpyxl` dependency.
- Phase 13: friendly error dialogs for every `RadthermError`, input-range advisories in the
  parameter panel, per-run log tagging and a run-log viewer, persisted settings (INI via
  QSettings), light / dark theme, keyboard shortcuts with an F1 list and a Simulation menu,
  Hypothesis stress harness (30-minute run: 0 unhandled exceptions), profiling script and
  `docs/performance.md`, unclipped schematic labels.
- Phase 14: Windows release. PyInstaller one-folder build (`RADTHERM.exe` GUI and
  `radtherm-cli.exe` CLI), Inno Setup installer `RADTHERM-Setup-1.0.0.exe` (Start-menu group,
  icon, uninstaller, per-user or all-users install), `RADTHERM.exe --self-test` end-to-end check
  of a frozen or installed build, `scripts/build_release.py` and `scripts/check_frozen_build.py`,
  release workflow publishing the installer on `v*` tags; `configs/` shipped in the wheel and the
  bundle; final README, user manual, theory manual, architecture document and regenerated
  verification report.

### Known limitations
- Single-phase coolant only: no boiling, CHF / DNB, two-phase flow, neutronics, kinetics, burnup,
  fuel-rod mechanics or accident analysis; one channel only. The flow animation is a
  visualization of the 1D model, not CFD.
- Exporting the full results folder of a long transient takes about 15–20 s on the GUI thread
  (mostly the Excel workbook); the window does not respond meanwhile.
- The Windows executables and installer are not code-signed (SmartScreen may warn).
- Without an OpenGL 3.2 driver (virtual machines, remote desktops) the 3D and Flow tabs use a
  static, non-interactive rendering.
- Preset values are of the kind tabulated in Todreas & Kazimi; exact table / page sources are
  still to be added (open action from Phase 01).
