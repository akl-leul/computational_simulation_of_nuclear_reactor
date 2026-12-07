# Phase 04 — Coolant Hydraulics & Heat-Transfer Correlations

**Status:** ✅ APPROVED 2026-12-07, merged and tagged `phase-04` (plan approved 2026-12-07 with default answers to Q1–Q6)
**Branch (on GO):** `phase/04-hydraulics`
**Owner (review):** Imran N. Abajebal (all physics in this phase) · Mulisa T. Chali (tests)
**Date:** 2026-12-07

---

## 1. Objective

Implement equations 6 and 8–11 plus the coolant property providers:
- velocity, mass flow, Re, Pr and flow-regime detection;
- the Nusselt correlation and h;
- the Darcy friction factor (laminar / Colebrook with a Haaland start);
- the pressure drop split into friction, local and elevation terms, plus an axial pressure
  profile;
- `ConstantProperties` and an optional `CoolPropProperties`, with a graceful fallback.

Every correlation choice and every out-of-range use is recorded in a report object, so results
can show it (§2.4). These are pure functions, vectorized over axial cells.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/physics/properties.py` | `CoolantState`, `PropertyProvider` protocol, `ConstantProperties`, `CoolPropProperties`, `make_property_provider()` |
| `src/radtherm/physics/fluid_dynamics.py` | u, ṁ, Re, Pr, `FlowRegime`, `classify_regime()` |
| `src/radtherm/physics/heat_transfer.py` | Nu (Dittus–Boelter, laminar, transition blend), h, `CorrelationReport` |
| `src/radtherm/physics/pressure_drop.py` | f_D (laminar / transition / Colebrook + Haaland), ΔP terms, axial pressure profile |
| `src/radtherm/physics/hydraulics.py` **(new, see Q5)** | `channel_hydraulics(case, T_bulk_K, z_faces_m, provider)` → per-cell u, Re, Pr, regime, Nu, h, f + ΔP and pressure profile |
| `tests/unit/physics/test_properties.py`, `test_fluid_dynamics.py`, `test_heat_transfer.py`, `test_pressure_drop.py`, `test_hydraulics.py`; `tests/verification/test_v10_hydraulics.py` | tests (§5) |
| `docs/theory.md` §4 | correlations, validity ranges, regime logic, pressure convention |
| `CHANGELOG.md`, `docs/PROGRESS.md` | update |

---

## 3. Equations and design (SI)

### 3.1 Properties (§2.6)

`CoolantState`: arrays ρ, c_p, k, μ (n,). `PropertyProvider.coolant(T_K, p_Pa) -> CoolantState`.

- `ConstantProperties`: the config's constant values, broadcast to n (default).
- `CoolPropProperties`: `CoolProp.PropsSI` for "Water" at each (T, p) (D, C, L, V). Raises
  `PhysicsRangeError` if a state is not subcooled liquid (T ≥ T_sat(p)).
- `make_property_provider(coolant_cfg)`: if `model = "coolprop"` but CoolProp is not importable,
  it logs a WARNING and returns `ConstantProperties`. The returned `ProviderInfo` records which
  provider is in use and whether a fallback happened.

CoolProp is not installed in the dev environment. Its code path is tested with a small fake
`CoolProp` module injected into `sys.modules`; real-CoolProp tests are skipped unless it is
installed (`pytest.importorskip`).

### 3.2 Flow (eqs. 8, 10)

- u = ṁ / (ρ A) (eq. 8); ṁ = ρ A u (inverse).
- Re = ρ u D_h / μ = ṁ D_h / (A μ) (eq. 10); Pr = c_p μ / k.
- Regime (named constants): **laminar** Re < 2 300; **transitional** 2 300 ≤ Re < 10⁴;
  **turbulent** Re ≥ 10⁴.

### 3.3 Heat transfer (eq. 6)

- Turbulent: Dittus–Boelter Nu = 0.023 Re^0.8 Pr^0.4 (heating). Validity: Re > 10⁴,
  0.7 ≤ Pr ≤ 160 (plus L/D_h ≥ 10, which is always true here; L/D_h ≈ 311).
- Laminar: Nu = 4.36 (fully developed, uniform heat flux, circular tube; applied to the subchannel
  through D_h, an approximation that is noted in the report).
- **Transitional (Q1):** linear blend in Re between Nu_lam = 4.36 at Re = 2 300 and Nu_DB(10⁴),
  so Nu (and h) is continuous. A WARNING is added to the report.
- h = Nu k / D_h (eq. 6). Every evaluation returns a `CorrelationReport`: names used, regime per
  cell, and one warning line per violated validity range (Pr outside [0.7, 160], transitional Re,
  laminar approximation). Physics functions **do not log**. The caller logs each distinct warning
  once per run (`log_correlation_report`), at WARNING as the spec requires, so a 100-iteration
  Picard loop does not produce 100 identical log lines.

### 3.4 Friction (Darcy) and pressure drop (eqs. 9, 11)

- Laminar (Re < 2 300): f = 64/Re.
- Turbulent (Re ≥ 4 000): Colebrook 1/√f = −2 log₁₀(ε/(3.7D_h) + 2.51/(Re√f)), solved by
  fixed-point iteration on x = 1/√f from the Haaland start
  1/√f = −1.8 log₁₀[(ε/D_h/3.7)^1.11 + 6.9/Re]. Tolerance 1e-12 on x, at most 50 iterations,
  otherwise `ConvergenceError`. Vectorized.
- **Transition band 2 300 ≤ Re < 4 000 (Q1):** linear blend between 64/2300 and Colebrook(4000),
  so f is continuous (V10). A WARNING is added.
- Colebrook validity: ε/D_h < 0.05 (already enforced in config); 4 000 ≤ Re ≤ 10⁸ (warn above).

Pressure drop (positive = pressure loss, inlet minus outlet):
- Friction per cell: f Δz/D_h · ρu²/2. Total ΔP_f = Σ cells, which equals f(L/D_h)ρu²/2 for uniform
  properties.
- Local: ΔP_local = ΣK ρu²/2: K_in with inlet-cell ρu², K_out with outlet-cell ρu², and each spacer
  grid with the ρu² of the cell containing it.
- Elevation (eq. 9 gravity term, upward flow): ΔP_elev = Σ ρ g Δz.
- `PressureDrop(friction, local, elevation, total)` from Phase 01 (total = sum, enforced).
- **Pressure convention (Q2):** the configured system pressure is the **inlet plenum** pressure.
  The face pressures are p(0) = P − ΔP_inlet, then decrease by the cell friction, elevation and
  grid losses; the outlet loss is applied after the last face (p_outlet-plenum = p(L) − ΔP_out).
- **Spacer grids without positions (Q3):** if `spacer_grid_count > 0` and no positions are
  given, the grids are placed evenly at z_i = (i + ½) L / n.

### 3.5 Reference values (hand-calculated, independently in the tests; reference preset)

| Quantity | Value |
|---|---|
| u | 4.702246374 m/s |
| Re | 4.467507174 × 10⁵ (turbulent) |
| Pr | 0.883928571 |
| Nu (Dittus–Boelter) | 725.014866 |
| h | 34 472.2136 W/(m²·K) |
| ε/D_h | 1.273578 × 10⁻⁴ |
| f (Colebrook, by `scipy.optimize.brentq` in the test) | 0.014911506 (Haaland start 0.014740866) |
| ρu²/2 | 8 026.3369 Pa |
| ΔP friction / local (ΣK = 1.5) / elevation | 37 192.40 / 12 039.51 / 26 057.84 Pa |
| ΔP total | 75 289.74 Pa (≈ 0.075 MPa) |

---

## 4. API summary

```python
# properties.py
CoolantState(density_kg_m3, specific_heat_J_kgK, conductivity_W_mK, viscosity_Pa_s)  # arrays
class PropertyProvider(Protocol): name: str; def coolant(T_K, p_Pa) -> CoolantState
ConstantProperties(cfg); CoolPropProperties(); make_property_provider(cfg) -> ProviderInfo
# fluid_dynamics.py
velocity_m_s(m_dot, rho, area); mass_flow_kg_s(u, rho, area); reynolds(m_dot, d_h, area, mu)
prandtl(cp, mu, k); classify_regime(re) -> NDArray[str]; FlowRegime (LAMINAR/TRANSITIONAL/TURBULENT)
# heat_transfer.py
nusselt(re, pr) -> (Nu, CorrelationReport); heat_transfer_coefficient(nu, k, d_h)
# pressure_drop.py
darcy_friction_factor(re, rel_roughness) -> (f, CorrelationReport)
colebrook(re, rel_roughness) ; haaland(re, rel_roughness)
pressure_drop(...) -> (PressureDrop, p_faces)
# hydraulics.py
channel_hydraulics(case, T_bulk_K, z_faces_m, provider) -> HydraulicState
```

---

## 5. Test plan

| Test | Proves | Threshold |
|---|---|---|
| `test_reference_values` | u, Re, Pr, Nu, h, f, ΔP terms match §3.5 (independent hand formulas / brentq in the test) | rel < 1e-6 |
| `test_colebrook_vs_brentq` (hypothesis: Re ∈ [4e3, 1e8], ε/D ∈ [0, 0.05]) | iterative Colebrook equals a bracketed root solve | rel < 1e-10 |
| `test_haaland_close_to_colebrook` | Haaland within its published ~2 % of Colebrook | < 2 % |
| `test_colebrook_nonconvergence` | forced max_iter = 1 raises `ConvergenceError` with diagnostics | raises |
| **V10a** `test_mass_flow_consistency` | ṁ = ρ A u round-trip (hypothesis) | rel < 1e-14 |
| **V10b** `test_friction_continuous` | f just below / above Re = 2 300 and 4 000 | jump < 1e-9 rel |
| **V10c** `test_transition_warning` | Re in the band → warning in the report; none at the reference point | present / absent |
| **V10d** `test_dp_terms_sum` | total = friction + local + elevation; profile p(0) − p(L) + outlet loss + inlet loss = total | rel < 1e-12 |
| `test_nusselt_continuity` | Nu continuous at 2 300 and 10⁴ | jump < 1e-9 rel |
| `test_validity_warnings` | Pr = 0.5 and Pr = 200 → warning; laminar → laminar-approximation note | present |
| `test_regime_classification` | boundaries 2 299.9 / 2 300 / 9 999 / 10 000 | exact |
| `test_uniform_vs_cellwise_dp` | constant properties: Σ cell friction = f(L/D_h)ρu²/2 | rel < 1e-12 |
| `test_spacer_grids` | n grids with K add n K ρu²/2; even placement (i + ½)L/n; explicit positions respected | rel < 1e-12 |
| `test_constant_provider` | returns config values, broadcast to n | exact |
| `test_coolprop_fallback` | `model="coolprop"` without CoolProp → WARNING + `ConstantProperties`, `fell_back=True` | as stated |
| `test_coolprop_provider_with_fake_module` | calls PropsSI with the right keys and units; two-phase state → `PhysicsRangeError` | as stated |
| `test_coolprop_real` (skipped if not installed) | ρ(565 K, 15.5 MPa) ≈ 740 kg/m³ (sanity) | ±5 % |
| `test_invalid_inputs` | ṁ ≤ 0, ρ ≤ 0, μ ≤ 0, Re ≤ 0, non-finite → `PhysicsRangeError` | raises |
| `test_channel_hydraulics_reference` | per-cell arrays for the reference case equal the scalar values (constant properties) | rel < 1e-12 |

Coverage: physics ≥ 90 % (gate). No artifacts are required by the exit criteria. I will add a
small table of the reference hydraulic values to `artifacts/phase-04/hydraulics_reference.md`
(generated by a script) for review.

---

## 6. Risks / open questions

- **Q1 — Transitional regime treatment.** The spec says "warn in a transitional regime" but does
  not say which value to use. I propose **linear blends**: Nu between 4.36 (Re = 2 300) and
  Dittus–Boelter(10⁴); f between 64/Re (2 300) and Colebrook (4 000). This makes h and f
  continuous (V10 requires f continuity; Picard convergence benefits from continuous h). The
  alternative of using Gnielinski in the transition is more accurate but is not in the spec.
  OK to blend?
- **Q2 — Where is the system pressure defined?** I propose the **inlet plenum**, so the profile
  decreases from P. The alternative is to define it at the outlet. The choice changes nothing
  for constant properties, and only slightly changes CoolProp evaluations.
- **Q3 — Spacer grids without explicit positions:** place them evenly at (i + ½)L/n. (Default
  K_grid = 0, so the reference case is unaffected.)
- **Q4 — Laminar Nu = 4.36** is the circular-tube value. For a rod-bundle subchannel the laminar
  value depends on p/D (roughly 5–9 for p/D ≈ 1.33). Since the reference Re is 4.5 × 10⁵ this
  only matters for very low flows (Re < 2 300 needs ṁ < 0.0016 kg/s, below the minimum allowed
  flow of 0.01 kg/s). **So the laminar branch is unreachable with the current minimum flow**
  (Re_min ≈ 1.5 × 10⁴, still turbulent), and the transitional branch is too. They are still
  implemented and tested as the spec requires. Note: the minimum allowed flow therefore always
  stays in Dittus–Boelter's range.
- **Q5 — New module `physics/hydraulics.py`** that combines properties, flow, h and ΔP per axial
  cell for a case (owner Imran). It keeps the Phase 05 solver simple. Alternatively this goes in
  `solver/coupling.py`. I recommend physics, since it contains no iteration.
- **Q6 — Logging policy:** physics returns reports and does not log. The solver/service logs each
  distinct correlation choice and warning once per run, at WARNING (spec §6). OK?
- Hydrostatic head (26 kPa) is reported in ΔP_total as the spec requires. Note that it is not a
  loss in the pump-work sense.
