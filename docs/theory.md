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

## 3. Steady radial conduction: fuel, gap, cladding (equations 3–5) — Phase 03

### 3.1 Model

Per axial slice, with T_b and h given (Phase 05 couples the slices through the coolant):

    (1/r) d/dr (k_f r dT/dr) + q''' = 0      0 ≤ r ≤ R_f,   dT/dr(0) = 0        (eq. 3)
    q' = 2π R_f h_gap (T_fs − T_ci)                                            (eq. 4)
    (1/r) d/dr (k_c r dT/dr) = 0            r_ci ≤ r ≤ r_co                   (eq. 5)
    −k_c dT/dr (r_co) = h (T_co − T_b)                                         (eq. 6)

Analytical solution (uniform q''', constant k; used for V1/V2), with q' = π R_f² q''':

    T_co = T_b + q'/(2π r_co h)
    T_ci = T_co + q' ln(r_co/r_ci)/(2π k_c)
    T_fs = T_ci + q'/(2π R_f h_gap)
    T(r) = T_fs + q''' R_f²/(4k_f) (1 − r²/R_f²)

### 3.2 Discretization (vertex-centred finite volumes)

- Fuel nodes are uniform on [0, R_f], cladding nodes uniform on [r_ci, r_co]; faces sit midway
  between nodes and the end nodes own half cells. Per unit length the control volume is
  π(r₊² − r₋²); the volumes tile each region exactly.
- Face conductance per unit length: G = 2π r_face k/Δr. Gap link: G_gap = 2π R_f h_gap.
  Convective link: G_conv = 2π r_co h.
- Node balance: Σ G (T_i − T_nb) + G_conv (T_co − T_b)·[outer node] = q''' V_i·[fuel nodes].
- r = 0: the first control volume has zero face area at the axis, so the symmetry condition is
  built in (no L'Hôpital special case).
- n slices form a block-diagonal system of symmetric positive-definite tridiagonal blocks,
  assembled in CSR format and solved with one sparse direct solve.

### 3.3 Accuracy

- **Fuel, uniform q''':** the scheme is exact at the nodes (the midpoint face gradient of a
  quadratic is exact, and the source integrals are exact). The V1 error is at round-off level.
- **Cladding:** second order; ΔT_clad error ∝ Δr² (observed order 2.000, see
  `artifacts/phase-03/mesh_convergence.md`).
- **Conservation:** the wall heat flow equals q' to round-off.

### 3.4 Assumptions

- Axial conduction in the solids is neglected ("1.5D" model). Slices couple only through the
  coolant.
- Constant k_f, k_c and h_gap (no temperature, burnup or gap-closure dependence).
- The gap has no heat capacity. Its heat flux is referred to R_f.

## 4. Coolant hydraulics and heat-transfer correlations (equations 6, 8–11) — Phase 04

### 4.1 Properties

The coolant properties ρ, c_p, k and μ come from a *property provider*:
- `ConstantProperties` (default): the configured constants.
- `CoolPropProperties` (optional `coolprop` extra): IAPWS water through `CoolProp.PropsSI` at each
  (T, p). It accepts only subcooled liquid (T < T_sat(p)).

If CoolProp is requested but not installed, a WARNING is logged and the constants are used. The
properties are evaluated at the configured system pressure.

### 4.2 Flow numbers (eqs. 8, 10)

    u = ṁ / (ρ A),   Re = ρ u D_h / μ = ṁ D_h / (A μ),   Pr = c_p μ / k

| Regime | Re range | Nu | f (Darcy) |
|---|---|---|---|
| laminar | Re < 2 300 | 4.36 (circular tube, uniform q''; approximation for a subchannel) | 64/Re |
| transitional | 2 300 ≤ Re < 10⁴ | linear blend 4.36 → Nu_DB(10⁴) | 64/Re → Colebrook blend for 2 300 ≤ Re < 4 000, Colebrook above |
| turbulent | Re ≥ 10⁴ | Dittus–Boelter 0.023 Re^0.8 Pr^0.4 | Colebrook |

The blends make Nu, h and f continuous in Re. That helps the coupling iteration, and V10b checks
it. A blend is not a physical correlation, so every transitional cell triggers a warning. With
the minimum allowed flow of 0.01 kg/s, Re stays near 1.5 × 10⁴ or above at reference
properties, so in practice only the turbulent branch is reached.

### 4.3 Heat transfer (eq. 6)

h = Nu k / D_h. Dittus–Boelter validity: Re > 10⁴, 0.7 ≤ Pr ≤ 160, L/D_h ≥ 10 (≈ 311 here). A
violated range adds a line to the run's correlation report. Physics code does not log; the caller
logs each distinct line once per run at WARNING.

### 4.4 Friction factor

Colebrook, 1/√f = −2 log₁₀(ε/(3.7 D_h) + 2.51/(Re √f)), is solved by fixed-point iteration on
x = 1/√f. The start is the explicit Haaland value, 1/√f = −1.8 log₁₀[(ε/D_h/3.7)^1.11 + 6.9/Re]
(within about 2 % of Colebrook). The iteration contracts strongly (factor ≈ 0.1–0.2), and the
relative tolerance 10⁻¹² is met in a few iterations. If it is not met in 50, a `ConvergenceError`
is raised. Validity: ε/D_h < 0.05 (checked in the configuration) and Re ≤ 10⁸ (warning above).

### 4.5 Pressure drop (eqs. 9, 11)

All terms are positive for a pressure decrease in upward flow:

    ΔP_fric = Σ_cells f Δz / D_h · ρu²/2
    ΔP_local = K_in ρ₀u₀²/2 + K_out ρ_N u_N²/2 + Σ_grids K_grid ρ_c u_c²/2
    ΔP_elev = Σ_cells ρ g Δz

- **Pressure convention:** the system pressure P is the *inlet plenum* pressure.
  - p(0) = P − ΔP_in.
  - Each face pressure drops by the cell's friction, elevation and grid terms.
  - The outlet-plenum pressure is p(L) − ΔP_out.
- **Spacer grids:** if no positions are configured, the grids are placed evenly at (i + ½)L/n.
  Each grid uses the ρu² of the cell that contains it.
- **Hydrostatic head:** included in ΔP_total as specified. It is not a frictional loss.

Reference case (constant properties): u = 4.702 m/s, Re = 4.47 × 10⁵, Nu = 725.0,
h = 34 472 W/(m²·K), f = 0.01491, and ΔP = 37.19 (friction) + 12.04 (local) + 26.06 (elevation)
= 75.29 kPa. See `artifacts/phase-04/hydraulics_reference.md`.
