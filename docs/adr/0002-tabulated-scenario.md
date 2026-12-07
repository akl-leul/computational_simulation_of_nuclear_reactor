# ADR-0002: `tabulated` transient scenario kind

- **Status:** Accepted (v2.0 Power Plant add-on, GO 2026-12-07)
- **Date:** 2026-12-07

## Context

The transient solver takes its time-dependent boundary conditions (power factor G(t),
mass-flow factor, inlet temperature) only from the scenario of the case:
`none`, `power_step`, `power_ramp`, `mass_flow_step`, `inlet_temperature_step`.

The Power Plant add-on drives a single "hot rod" from the plant model. The core power, the core
flow and the inlet temperature change continuously, and they are known only as the plant runs.
The rod is advanced in chunks of about 1 s of simulated time. Each chunk restarts from the last
`FieldState` (`TransientSolver.solve(initial_state=...)` already supports this). No existing
kind can express an arbitrary history.

## Decision

Add a sixth member to the `Scenario` discriminated union, `kind = "tabulated"`:

- `times_s`: strictly increasing, starting at 0, at least 2 points;
- `power_factor`, `flow_factor`: values > 0 at each time (power factor ≥ 0);
- `inlet_temperature_K`: optional; when given, one value per time, above the triple point.

The value at any time is a piecewise-linear interpolation, held constant after the last point.
`physics.heat_generation.power_factor` and `physics.boundary_conditions` gain one branch each for
this kind. The case-level queries (`event_times_s`, `max_power_factor`, `min_flow_factor`,
`inlet_temperatures_K`) return the table's breakpoints and extremes, so the existing validation
(saturation estimate, minimum flow) applies unchanged.

## Consequences

- Additive only: the existing kinds, their TOML form and their behaviour are unchanged. The v1
  tests stay as they are.
- A test checks that a `tabulated` scenario holding the same data as a `power_step` /
  `power_ramp` / `mass_flow_step` / `inlet_temperature_step` gives the same transient result.
  Tolerance: 1e-10 K, except at step discontinuities, which a table can only approximate.
- The plant's hot-channel adapter builds `tabulated` cases. No solver code is copied.
