# RADTHERM Theory Manual

> Educational tool. The models below are **numerically verified** against analytical solutions;
> they are not experimentally validated. Sections are added phase by phase and finalized in
> Phase 14.

## 1. Scope and coordinate system

A single vertical PWR fuel channel: UO₂ pellet (radius R_f), gap, Zircaloy cladding
(r_ci … r_co), and a single-phase 1D coolant subchannel flowing upward. z is measured upward from
the bottom of the heated length, 0 ≤ z ≤ L. SI units throughout; temperatures in K.

## 2. Heat generation (equations 1–2) — Phase 02

### 2.1 Model

    q'''(z, t) = q'''₀ · F(z) · G(t)                       (eq. 1)

- **F(z)** is the axial shape, normalized to unit average: (1/L) ∫₀ᴸ F(z) dz = 1.
- **q'''₀** is therefore the axially averaged volumetric heat rate at G = 1.
- **G(t)** is the fission-power factor relative to the initial steady state.

Heat is generated only in the pellet, uniformly over its cross-section, so the local linear heat
rate is q'(z,t) = π R_f² q'''(z,t), and

    q'''₀ = q'_avg / (π R_f²),        Q(t) = q'_avg · L · G(t).

Reference case: q'_avg = 17.8 kW/m, R_f = 4.096 mm → q'''₀ = 3.377 × 10⁸ W/m³, Q = 65.148 kW.

### 2.2 Axial shapes (eq. 2)

| Shape | F(z) | Peak |
|---|---|---|
| uniform | 1 | 1 |
| sine (default) | (π/2) sin(πz/L) | π/2 |
| chopped cosine | C cos(π(z − L/2)/L_e), L_e = L + 2λ, C = x / sin x, x = πL/(2L_e) | C |

λ is the extrapolation length added at **each** end. The amplitude C follows from the
unit-average condition: ∫₀ᴸ cos(π(z − L/2)/L_e) dz = (2L_e/π) sin x. For λ = 0 the chopped
cosine equals the sine shape; for λ → ∞ it tends to the uniform shape.

### 2.3 Discretization

The axial finite-volume solver needs the source averaged over each cell [z_a, z_b]. RADTHERM uses
the **exact** cell average F̄ = [Φ(z_b) − Φ(z_a)]/(z_b − z_a), with the closed-form integral

- uniform: Φ(z) = z
- sine: Φ(z) = (L/2)(1 − cos(πz/L))
- chopped cosine: Φ(z) = (C L_e/π)[sin(π(z − L/2)/L_e) + sin x]

so Σ F̄ᵢ Δzᵢ = L to round-off on any grid. The discrete source therefore deposits exactly
q'_avg·L·G, which the global energy-balance check (V4) relies on. Sampling F at cell centres
would instead give an O(Δz²) power error.

### 2.4 Time factor G(t)

| Scenario | G(t) |
|---|---|
| none, mass-flow step, inlet-temperature step | 1 |
| power step (t_s, f) | 1 for t < t_s, f for t ≥ t_s |
| power ramp (t₁, t₂, f) | 1 for t ≤ t₁; linear to f on (t₁, t₂); f for t ≥ t₂ |

With backward Euler (Phase 06), the step from tⁿ to tⁿ⁺¹ uses G(tⁿ⁺¹).

### 2.5 Assumptions and limitations

- No radial flux depression in the pellet (uniform q''' across the pellet).
- Shape F(z) is fixed in time; only the amplitude G(t) changes.
- **No decay heat:** G(t) is the fission power only. Reactor kinetics and decay heat are outside
  RADTHERM's scope, so a ramp to G = 0 is an idealized case.
- No heat is deposited directly in the cladding or coolant (gamma heating neglected).
