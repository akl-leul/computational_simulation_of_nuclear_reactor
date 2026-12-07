# RADTHERM Theory Manual

RADTHERM 1.0.0 · Group 3, Department of Nuclear Engineering, Shaggar Institute of Technology

> ⚠️ **Educational use only:** not for licensing, safety qualification or operational
> decisions. The models below are **numerically verified** against analytical solutions (see the
> [verification report](verification_report.md)); they are **not** experimentally validated.

Equation numbers (eq. 1–12) are those of the project specification; each physics function in
`src/radtherm/physics/` cites the equation it implements, with its units and validity range. The
[user manual](user_manual.md) explains how to use the program; the
[architecture document](architecture.md) how it is built.

## 1. Scope and coordinate system

A single vertical PWR fuel channel: UO₂ pellet (radius R_f), gap, Zircaloy cladding
(r_ci … r_co), and a single-phase 1D coolant subchannel flowing upward. z is measured upward from
the bottom of the heated length, 0 ≤ z ≤ L. SI units throughout; temperatures in K.

## 2. Heat generation (equations 1–2)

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

## 3. Steady radial conduction: fuel, gap, cladding (equations 3–5)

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

## 4. Coolant hydraulics and heat-transfer correlations (equations 6, 8–11)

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
= 75.29 kPa (regenerate with `scripts/phase04_hydraulics_reference.py`).

## 5. Coolant energy and the coupled steady state (equation 7)

### 5.1 Coolant energy (steady eq. 7)

In steady state, with flow in +z, eq. 7 becomes ṁ c_p dT_b/dz = h P_w (T_w − T_b) = q'_wall. A
first-order upwind (donor-cell) finite volume over cell i gives:

    ṁ c_p,i (T_{i+½} − T_{i−½}) = Q_i = 2π r_co h_i (T_w,i − T_b,i) Δz_i,   T_{½} = T_in,
    T_b,i = T_{i+½}

- **Wall heat Q_i:** it comes from the radial solution of slice i. In steady state it equals the
  exact heat generated in the cell to round-off, because the radial scheme conserves energy (§3.3).
  So the **face** temperatures match the analytical solution (V3) to round-off.
- **Cell values:** each cell carries its outlet-face temperature, so at the cell centres it is
  first-order accurate. With N_z = 50 and the sine profile the offset is about 1.6 % of the
  coolant rise (0.62 K at the power peak). The observed order is ≈ 1.
- **Specific heat:** c_p,i is the cell value at the previous Picard iterate. A full enthalpy
  formulation is not used (eq. 7 is written with c_p).
- **Saturation:** T_b ≥ T_sat(P) raises `PhysicsRangeError`.

### 5.2 Picard coupling

1. **Initial guess:** march the generated heat with the inlet properties. Each solid starts at its
   slice's bulk temperature.
2. **Iteration:** hydraulics(T_b) → radial solve of all slices (one sparse solve) → wall heat →
   coolant march → under-relaxed T_b (ω applies to T_b only).
3. **Stopping rule:** stop when max |ΔT| over the fuel, cladding and bulk temperatures is below
   `picard_tolerance_K` (default 10⁻⁶ K). After `picard_max_iterations` (default 100), a
   `ConvergenceError` reports the last residuals.

Convergence speed:
- **Constant properties: 2 iterations.** h does not depend on T_b, and the steady wall heat does
  not depend on h.
- **T-dependent properties: a few more.** About 7 for a linear test property model.

### 5.3 Results

- **Fields:** T_fuel(r,z), T_clad(r,z), T_b at cells and faces, T_w, h, q'', q', u, Re, Pr, Nu, f,
  the flow regime and the face pressures.
- **Summary:** the maximum and fuel-volume-weighted average fuel temperature, the maximum clad
  temperature, T_in and T_out, Q_gen, ṁ, Re (inlet, outlet, average), ΔP and the energy-balance
  error |Q_gen − Σ ṁ c_p,i ΔT_i| / Q_gen.
- **Warnings:** the correlation report, plus a warning when the cladding wall reaches T_sat
  (subcooled boiling is possible but not modelled).

At the reference point the hottest wall cell (z ≈ 2.5 m) is about 1 K above T_sat, so this warning
appears for the reference case.

### 5.4 Assumptions

- Axial conduction in the solids is neglected (1.5D): slices couple only through the coolant.
- Single-phase liquid only. A wall temperature above T_sat is reported, not modelled.
- Properties are evaluated at the system (inlet-plenum) pressure.

## 6. Transient solver (equations 3, 5, 7, 12)

### 6.1 Discretization (backward Euler)

Each axial slice i has N_f fuel nodes, then N_c cladding nodes, then its coolant cell, so the
system has N_z (N_f + N_c + 1) unknowns. Every step solves one sparse linear system. Equations are
per unit length:

    solids:  ρc V_j (T_j^{n+1} − T_j^n)/Δt + Σ G (T_j − T_nb) + [outer] 2π r_co h (T_co − T_b,i)
             = q'''_i(t^{n+1}) V_j [fuel]
    coolant: ρ A c_p (T_b,i^{n+1} − T_b,i^n)/Δt + ṁ c_p (T_b,i − T_b,i−1)/Δz
             = 2π r_co h (T_co,i − T_b,i),       T_b,0 = T_in(t^{n+1})

All spatial terms are taken at t^{n+1}.
- **Heat capacities:** they are lumped on the radial control volumes (the gap has none).
- **Steady limit:** without the time derivatives, the operators are exactly those of Phases 03
  and 05. The converged steady state is therefore a fixed point of the time stepping (V8).
- **Linear solve:** an LU factorization (`splu`) is reused while Δt, ṁ, h and the properties are
  unchanged. With constant properties, one factorization serves a whole run segment.

### 6.2 Lagging and boundary data

- Coolant properties, and therefore h, are evaluated at T_b^n (lagged by one step).
- The power factor G, ṁ and T_in are evaluated at t^{n+1}. Steps in them are right-continuous.
- Event times and the end time are inserted into the step grid.
- The initial condition is the steady state at nominal conditions, so an event at t = 0 acts from
  the first step.

### 6.3 Energy conservation (V5)

Sum all discrete equations, weighted by Δz. The conduction links and the wall-coolant exchange
cancel, leaving exactly:

    Q_gen(t^{n+1}) = Σ ṁ c_p,i (T_b,i − T_b,i−1) + dU/dt

So the per-step balance holds to round-off, about 10⁻¹³ in practice.

### 6.4 Accuracy and cost

- **Accuracy:** backward Euler is unconditionally stable and first order in time. The observed
  order (V7) is 0.95–1.04 for Δt = 0.2 → 0.025 s. At Δt = 0.4 s the response to a step at t = 0
  is still pre-asymptotic (order ≈ 0.83–0.92), because Δt is then about half the coolant transit
  time L/u ≈ 0.78 s.
- **Time scales:** the fuel thermal time constant is about 5 s.
- **Cost:** a 100 s run at Δt = 0.1 s (1 000 steps, 1 950 unknowns) takes about 1 s.

### 6.5 Assumptions

The Phase 05 assumptions also apply. In addition:
- the coolant heat capacity ρ A c_p is lagged;
- the coolant is incompressible, so there is no momentum transient (ṁ(t) is imposed);
- the steady pressure-drop correlations are applied at each step.

## 7. Numerical verification method

This is **numerical verification**: it checks that the discrete equations are solved correctly,
by comparing them with analytical solutions, conservation laws and limiting cases of the *same*
model. It does not compare the model with experiments. The checks V1–V10 (master prompt §4) are
implemented in `radtherm.validation.suite`, tested in `tests/`, and listed in
`docs/verification_report.md`, which `scripts/generate_verification_report.py` regenerates.

### 7.1 Observed order of accuracy

For a sequence of runs with step sizes h₁ > h₂ > … and errors e_i:

    p_i = ln(e_i / e_{i+1}) / ln(h_i / h_{i+1})

- **Exact reference:** e_i = |f_i − f_exact|.
- **No exact reference:** e_i = |f_i − f_{i+1}|, the difference between successive grids. For
  f_h = f + C h^p + …, these differences shrink at the same order p.
- **Richardson estimate** of the limit from the three finest runs (refinement ratio r):

      f_∞ ≈ f_finest + (f_finest − f_previous) / (r^p − 1)

### 7.2 What the mesh study (V6) shows

| Quantity | Reference | Result |
|---|---|---|
| Clad ΔT vs N_c | analytical log profile | order 2.000 (second-order flux in cylindrical FV) |
| Fuel profile vs N_f | analytical parabola | **exact** to round-off |
| Coolant T_b at cell centres vs N_z | analytical sine solution | order 1.000 (donor-cell upwind) |
| Coupled average fuel T vs N_z | successive differences | order 1.000, monotone |

- **Fuel profile:** with uniform q''' and constant k the solution is quadratic in r. The
  vertex-centred volumes integrate it exactly, so the error is zero apart from round-off and no
  order can be measured.
- **Coolant T_b at the faces:** these are exact to round-off too, because the march conserves
  energy and the cell heat inputs are exact integrals (V3).
- **Peak fuel temperature:** this is a maximum over cells, so it depends on where the cell faces
  fall relative to the hot spot. For example, N_z = 25 and N_z = 50 give the same peak cell value,
  because both peak cells end at z = 0.52 L and the sine is symmetric about L/2. The peak is
  therefore reported, not used for an order.

### 7.3 Sensitivity coefficient

`radtherm.validation.sensitivity` changes one input at a time (ṁ, q', h_gap, T_in), solves the
steady state and records the peak fuel temperature, the peak clad temperature and T_out.

The normalised coefficient at the nominal value x₀ (central difference) is:

    S = (x₀ / (y₀ − T_in)) · ∂y/∂x

It gives the percentage change of the temperature rise above the inlet per percent change of the
input. For T_in itself the slope ∂y/∂T_in is reported.

With constant properties, three responses are exact and are tested:
- the peak fuel T is linear in 1/h_gap, with slope q'_peak / (2π R_f);
- every temperature shifts one-for-one with T_in;
- every temperature rise scales with q'.

A point the model cannot represent is recorded as invalid or out of range, not silently dropped.
This covers an estimated outlet at or above T_sat, or a solver range error.

## 8. Validity range and assumptions (summary)

| Item | Range / assumption | What RADTHERM does outside it |
|---|---|---|
| Coolant phase | single-phase liquid: T_in and the estimated outlet below T_sat(P) | the case is rejected (validation) |
| Wall temperature | below T_sat(P) | result warning: subcooled boiling possible, not modelled |
| Mass flow | ṁ > 0 (minimum 0.01 kg/s) | rejected; ṁ = 0 is outside the model |
| System pressure | 0.1 MPa ≤ P < 22.064 MPa (critical pressure, IAPWS-IF97) | rejected |
| Heat transfer | Dittus–Boelter: Re > 10⁴, 0.7 ≤ Pr ≤ 160, L/D_h ≥ 10 | blends below Re = 10⁴; a warning for each violated range |
| Friction | Colebrook: ε/D_h < 0.05, Re ≤ 10⁸ | ε/D_h rejected; warning above Re = 10⁸ |
| Solid properties, gap conductance | constant (per material) | — (no temperature dependence, no gap closure) |
| Geometry | one rod and its square-lattice subchannel; no cross-flow | assembly context in the 3D view is visual only |
| Power | prescribed shape × prescribed G(t) | no neutronics, kinetics or feedback |
| Not modelled | boiling, CHF / DNB, two-phase flow, burnup, fuel-rod mechanics, accidents, full core, CFD | outside the scope |

## 9. References

1. N. E. Todreas and M. S. Kazimi, *Nuclear Systems, Volume I: Thermal Hydraulic Fundamentals*,
   CRC Press. Source of the kind of PWR values used in the presets and of the subchannel and
   fuel-rod relations.
2. IAPWS, *Revised Release on the IAPWS Industrial Formulation 1997 for the Thermodynamic
   Properties of Water and Steam* (IAPWS-IF97), 2007: saturation-temperature equation.
3. F. W. Dittus and L. M. K. Boelter, *Heat transfer in automobile radiators of the tubular
   type*, University of California Publications in Engineering 2, 1930.
4. C. F. Colebrook, *Turbulent flow in pipes, with particular reference to the transition region
   between the smooth and rough pipe laws*, Journal of the Institution of Civil Engineers 11,
   1939.
5. S. E. Haaland, *Simple and explicit formulas for the friction factor in turbulent pipe
   flow*, Journal of Fluids Engineering 105, 1983.
6. F. P. Incropera, D. P. DeWitt, T. L. Bergman and A. S. Lavine, *Fundamentals of Heat and Mass
   Transfer*, Wiley: laminar fully developed Nu = 4.36, conduction with heat generation.
7. S. V. Patankar, *Numerical Heat Transfer and Fluid Flow*, Hemisphere, 1980: finite-volume
   discretization.
8. P. J. Roache, *Verification and Validation in Computational Science and Engineering*,
   Hermosa, 1998: observed order of accuracy and mesh-refinement studies.
