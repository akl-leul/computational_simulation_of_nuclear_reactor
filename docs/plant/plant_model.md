# RADTHERM v2.0 — Plant model (equations P1–P12)

> **Educational model.** A generic, simplified 4-loop PWR with lumped parameters. Its purpose is
> teaching only. It is not a replica of any real plant. Do not use it for licensing, safety
> qualification or operational decisions. The checks below are *numerical verification* against
> analytical references. They are not experimental validation.

The source of truth is the code in `src/radtherm/plant/`, and each module's docstring repeats its
equations. Reference values are in `configs/plant/generic_4loop_pwr.toml`. Every value there has
a source comment. Values marked "illustrative" or "VERIFY" still need the team's check (PLAN §4.1).

All quantities are SI internally (K, Pa, kg/s, W). Conversion happens only at the UI boundary.

## 1. Scope

| In the model | Outside the model (rejected or reported, never simulated) |
|---|---|
| Point kinetics with 6 or 1 delayed groups | Spatial neutronics, xenon, boron, burnup |
| Rod-bank, Doppler and moderator reactivity | Boiling, CHF, two-phase flow in the RCS |
| Decay heat (Way–Wigner fit) | Severe accidents, LOCA, containment response |
| Lumped core, RCS nodes, 4 loops, pumps | CFD, plug flow, reverse flow |
| Pressurizer (saturated equilibrium) | Real-plant setpoints, logic trains, security details |
| SG secondary, turbine-generator, condenser, feedwater, steam dump | |
| Simplified control, protection and alarms | |
| The v1 hot rod driven by the plant (ADR-0002) | |

## 2. Reactor core

### P1–P2 Point kinetics (`plant/kinetics.py`)

    dn/dt   = ((ρ − β)/Λ) n + Σ λ_i c_i
    dc_i/dt = (β_i/Λ) n − λ_i c_i                      i = 1…G (G = 6, or 1 effective group)

Here n is the fission power relative to full power. The precursors are normalised so that
c_i = β_i/(Λ λ_i) at n = 1.

Numerics: one backward-Euler step with ρ held over the step. The c_i are eliminated, which
leaves one linear equation for n⁺. The step is L-stable, so the prompt mode (Λ/β ≈ 3 ms) is
damped. A growing mode needs ω Δt < 1: at Δt = 20 ms this holds up to ρ = 0.95 $, which is
tested.

Validity: n ≥ 0 and ρ < β (below prompt critical). A negative n⁺ is reported as a range error.

Data: Keepin U-235 six-group β_i and λ_i (β = 0.0065), and Λ = 2 × 10⁻⁵ s (illustrative).

### P3 Reactivity (`plant/reactivity.py`)

    ρ = ρ_rods + α_D (T_f − T_f,0) + α_M (T_m − T_m,0) + ρ_ext
    ρ_rods = −Σ_b W_b [S(x_b) − S(x_b,0)],     S(x) = x − sin(2πx)/(2π)

x_b is the inserted fraction of bank b. The full-power reference state is critical by
construction (ρ = 0); a real core reaches that with boron, which this model does not have.

Bank worths: shutdown banks SA and SB at 2 500 pcm each, control banks CA–CD at 1 000 pcm each.
CD is 20 % inserted at full power.

### P4 Decay heat (`plant/decay_heat.py`)

The Way–Wigner correlation:

    P_d(t)/P_0 = A t^−a                  (A = 0.0622, a = 0.2)

It is approximated by exponential groups whose amplitudes a_j ≥ 0 come from an NNLS fit with
fixed λ_j:

    dD_j/dt = λ_j (a_j n − D_j),      P_th/P_0 = (1 − Σ a_j) n + Σ D_j

The correlation itself is only good to about ±20 %. The group fit is checked over 10 s – 1 h
(PV5). The groups stay finite for t < 1 s, where t^−a diverges.

### P5–P6 Lumped core thermal (`plant/core_thermal.py`, `plant/rcs.py`)

    C_f dT_f/dt = P − (T_f − T_m)/R_fm                                    (P5)
    C_m dT_m/dt = (T_f − T_m)/R_fm − W_c c_p (T_out − T_in),  T_m = (T_in + T_out)/2   (P6)

C_f and C_m come from the core geometry and densities. R_fm is fitted to the full-power
temperatures.

Validity: single-phase coolant and W > 0. The plant model checks that T_out < T_sat(p).

### Hot rod (`plant/hot_channel.py`, ADR-0002)

One fuel rod of the average-flow subchannel, with an enthalpy-rise factor F_ΔH = 1.20:

    P_rod = P_core/N_rods · F_ΔH,     ṁ_rod = W_core/N_rods,     T_in = core inlet

This rod runs the unchanged v1 `TransientSolver` on a `tabulated` scenario, in chunks of 1 s of
plant time. If the rod leaves the single-phase model, its last valid state is frozen and the
reason is reported. The plant keeps running.

## 3. Reactor coolant system (`plant/rcs.py`)

The nodes are well-mixed, with constant mass and constant c_p:

- fuel;
- core moderator;
- upper plenum;
- downcomer (including the lower plenum);
- per loop: hot leg → SG inlet node → SG outlet node → cold leg.

Core bypass is b = 5.5 %, so W_c = (1 − b) W. Transport delays are represented as first-order
mixing with τ = M/W, not as plug flow; this is a documented simplification.

One backward-Euler step is a single linear system of 4 + 4 N_loops equations. Summing its rows
gives Σ C_i ΔT_i/Δt = P − Σ Q_SG exactly, so the step conserves energy (PV10).

### P7–P8 Reactor coolant pumps

    τ dW/dt = W_n s² − W|W|/W_n                                            (P7)
    stopped pump (s = 0):  W(t) = W_0 / (1 + t/τ)                          (P8, PV6)

τ = 12 s (illustrative). A stopped loop never drops below a natural-circulation floor of 4 % of
nominal flow. This floor is simplified; the model has no reverse flow.

## 4. Pressurizer — P9 (`plant/pressurizer.py`)

A lumped volume of saturated liquid and steam on hot leg 1, at T = T_sat(p) (IAPWS-IF97 eq. 31).

The surge comes from the thermal expansion of the fixed-volume RCS nodes:

    ṁ_surge Δt = Σ_i M_i β ΔT_i

The pressure follows from the liquid's energy balance and the steam compression:

    Δp = (Q_net Δt + h_fg ρ_g ΔV_l) / (M_l c_l · dT_sat/dp)

Q_net = heaters − heat loss − spray condensation − in-surge cooling.

Validity: the level must stay between empty and solid; the model checks this. The mass condensed
or flashed (a fraction ρ_g/ρ_l of the volume) is left out of the level.

## 5. Secondary side (`plant/secondary.py`)

### P10 Steam generators

Per loop, a lumped saturated inventory at T_s = T_sat(p_s):

    (M_w c_w + C_metal) dT_s/dt = Q_SG − ṁ_out h_fg − ṁ_fw c_w (T_s − T_fw)
    dM_w/dt = ṁ_fw − ṁ_out,        Q_SG = Σ_nodes UA_node (T_node − T_s)

The two primary nodes per SG approximate the log-mean ΔT. The narrow-range level includes a
swell term: it lags the steam-flow fraction with τ_sw = 10 s.

### P11 Turbine-generator

    ṁ_turbine = k_v v p_s                      (choked control valve, opening v)
    P_in = Σ ṁ_turbine (h_fg + c_w (T_s − T_fw)),   P_e = η P_in     (η = 0.337)

- The load reference ramps at no more than 5 %/min.
- The valve moves at governor_gain × (reference − P_e/P_e,100).
- A turbine trip closes the valves in 0.3 s.

### P12 Condenser

    Q_rej = P_in − P_e + (energy of the dumped steam)

Feedwater is per SG. In auto it equals the steam flow plus a PI correction on the level error;
in manual it is a fixed flow. Steam dump opens proportionally above its set pressure and
discharges to the condenser.

Numerics: explicit Euler. The secondary time constants are much longer than Δt, so this is
stable for the configured values.

## 6. Control, protection, alarms

**Rod control** (`plant/control.py`). The T_avg program sets T_ref. With e = T_avg − T_ref:

    v = v_max · clip((|e| − deadband)/(e_full − deadband), 0, 1)

The control banks move as one overlapped position: the last bank goes in first.

**Pressurizer pressure control.** Proportional heaters about the setpoint, and proportional
spray above it.

**Protection** (`plant/protection.py`). The trip signals are:

- high flux, 109 %;
- high pressure;
- low pressure;
- low flow, 90 % of loop flow;
- high T_avg;
- overtemperature ΔT (simplified K1–K3 form);
- turbine trip.

A manual trip is a command. Each signal must persist for 0.5 s before it trips; the turbine-trip
signal has no delay. The
first signal to trip is recorded as the first-out cause. One "at power" permissive (10 %) blocks
the low-p, low-flow and turbine-trip signals. After a trip, the rods drop linearly in 2 s. The
setpoints are illustrative, not real-plant values.

**Alarms** (`plant/annunciator.py`). When its condition comes true, an alarm window
latches and flashes until it is acknowledged; after acknowledgement it is steady. Once the
condition clears, the window stays latched ("cleared") until reset. Reset is accepted only while
the condition is clear. The first trip alarm of a trip is marked first-out.

## 7. Integrator (`plant/model.py`)

A fixed step of Δt = 20 ms with linearly implicit backward Euler and operator splitting. Within a
step:

1. Rods move.
2. Reactivity is computed. Feedback uses the start-of-step temperatures, so it lags one step.
3. Kinetics, then the decay-heat groups.
4. Thermal power: P = P_0 [(1 − Σ a_j) n + Σ D_j].
5. Pump flows.
6. One implicit solve for all primary nodes.
7. Pressurizer.
8. SGs, feedwater, steam dump, turbine and condenser.

The scheme is first order in time (PV7).

## 8. Numerical verification (PV1–PV10)

The tests are in `tests/plant/verification/test_pv_plant.py`. The report is generated by
`scripts/generate_verification_report.py` and written to `docs/plant/verification_report.md`.
Thresholds come from PLAN §4.7:

- **PV1:** heat balance at 100, 75 and 50 % (< 0.5 %).
- **PV2:** prompt jump (< 1 %).
- **PV3:** stable period vs the inhour equation (< 2 %).
- **PV4:** ρ = 0 holds steady for 1 h (< 0.1 %).
- **PV5:** decay-heat fit (< 1 %).
- **PV6:** pump coastdown (< 1 %).
- **PV7:** time-step convergence (first order).
- **PV8:** hot rod through the adapter vs a standalone v1 run (< 0.1 K).
- **PV9:** scenario trends.
- **PV10:** mass and energy conservation (< 0.5 %).
