# Phase 11 — Flow Animation & "Ride the Flow"

**Status:** READY FOR REVIEW (plan approved 2026-12-07 with default answers to Q1–Q10; report in docs/PROGRESS.md)
**Branch (on GO):** `phase/11-flow-animation`
**Owner (review):** Siyam S. Buzuneh (particles, cameras, HUD, recording) · Imran N. Abajebal
(velocity profiles, u(z), Re, pressure on the HUD) · Mulisa T. Chali (transit-time and HUD
tests) · Leul A. Kassahun (API for the Phase 12 Flow tab, timeline, recording) · Geleta S.
Jarso (fuel values on the HUD and in the tour captions)

---

## 1. Objective

Master prompt §4B.3–4B.5 and the Phase 11 exit criteria:

- Animate the coolant with tracer particles that move at the **computed** axial velocity u(z, t)
  times a **prescribed** radial profile chosen from the computed Re. Label it "Flow visualization
  from 1D model — not CFD".
- Show flow state and events for transients (status indicator, mass-flow gauge, event timeline).
- Add three camera modes on top of the Phase 10 scene:
  - **Ride the Flow**, with a HUD of local computed values, a mini-map and a T_b sparkline;
  - **fly-through**, a free camera kept inside the coolant;
  - **guided tour**, with captions built from the results.
- Record MP4 / GIF and save PNGs at 1×, 2× and 4×.
- Add the animated 2D P&ID-style flow schematic for the Phase 12 dashboard.
- Measure fps at each quality level and put the numbers in the report.

Everything stays in `visualization/` (no Qt). The Qt Flow tab, HUD overlay widget and clickable
timeline bar come in Phase 12 and reuse the data models built here.

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/visualization/flow/velocity_profile.py` | implement: wall coordinate η over the subchannel cross-section; `profile(η, regime)` (1/7 power law if turbulent, parabola if laminar), normalised so its area mean over the subchannel is 1 |
| `src/radtherm/visualization/flow/field.py` | **new**: `FlowField`, built from a steady or transient result: per-snapshot u(z), T_b(z), T_w(z), regimes, ṁ(t), plus the cumulative travel time τ(z) used by the particles; interpolation helpers |
| `src/radtherm/visualization/flow/particles.py` | implement: `ParticleSystem` (seeding, vectorized advection, recycling, cosmetic jitter, trails), state in NumPy arrays updated in place |
| `src/radtherm/visualization/flow/glyphs.py` | implement: velocity arrows on a z-slice; near-wall T_w band; pressure band on the subchannel boundary (optional extra) |
| `src/radtherm/visualization/flow/schematic_2d.py` | implement: matplotlib P&ID channel diagram; `draw_frame(phase)` moves the dashes at a speed set by u; colour runs from T_in to T_out |
| `src/radtherm/visualization/flow_visualization.py` | implement: `FlowAnimation`, which owns the particle actors on a `ChannelScene` (Phase 10). Play / Pause / Step, playback speed 0.01–1× (default 0.05×) with the "Slow motion 20×" indicator, flow-state indicator, mass-flow gauge, event timeline |
| `src/radtherm/visualization/hud.py` | **new**: pure `HudState` at a z and time (every HUD value from §4B.4) and the HUD text / mini-map / sparkline drawn in the PyVista view |
| `src/radtherm/visualization/timeline.py` | **new**: `TimelineEvent` list from the scenario (power step, ramp start/end, flow step, inlet-T step), `FlowState` (FLOWING / REDUCED / STARTING / STOPPED) from ṁ(t) |
| `src/radtherm/visualization/camera/ride_the_flow.py` | implement: `RideTheFlow` camera: attaches to a particle, looks up the channel, mouse look-around offsets, release, jump-to-z |
| `src/radtherm/visualization/camera/fly_through.py` | implement: `FlyThroughCamera` (W/S along z, yaw/pitch), position clamped to the coolant domain |
| `src/radtherm/visualization/camera/guided_tour.py` | implement: `guided_tour(result)` → keyframes inlet → hottest slice → gap close-up → outlet, with captions formatted from result values |
| `src/radtherm/visualization/recording.py` | implement: `Recorder` (MP4 via imageio-ffmpeg, GIF via imageio), `save_png(scale ∈ {1, 2, 4})` |
| `src/radtherm/visualization/reactor_3d.py` | small additions only: hooks for extra actors and a coolant-opacity setter; no behaviour change for Phase 10 |
| `scripts/phase11_flow_demo.py` | **new**: sample ride video (MP4), a GIF, tour stills and the fps benchmark → `artifacts/phase-11/` (`--quick` for tests) |
| `tests/unit/visualization/flow/test_*.py`, `tests/unit/visualization/test_hud.py`, `test_timeline.py`, `test_cameras_flow.py`, `test_recording.py` | **new** (see §4) |
| `tests/integration/test_flow_demo.py` | **new** |
| `docs/PROGRESS.md`, `CHANGELOG.md` | status, report |

Layering: `visualization/` may use `physics/` (for density and `channel_hydraulics`) and never imports
Qt. `tests/unit/test_architecture.py` guards this.

## 3. Design

### 3.1 Velocity

- **Steady:** u_i = `result.velocity_m_s[i]`, constant over cell i.
- **Transient:** u_i(t) = ṁ(t) / (ρ(T_b,i(t)) · A). ρ comes from the case's own property provider
  (`make_property_provider`), the same one the solver used. The value is constant over cell i
  and taken from the snapshot nearest the animation time.
- **Travel time.** For the mean particle (profile factor φ = 1) τ(z) = ∫₀ᶻ dz′/u(z′). With
  cell-wise constant u this is exactly piecewise linear. A particle with factor φ moves as
  τ ← τ + φ·Δt. Its position is z = τ⁻¹(τ mod τ_L), using `np.interp` on the cumulative arrays.
  - This is exact for the piecewise-constant u. There is no integration error, so the
    transit-time test is not limited by the frame rate.
  - The modulo recycles particles at the inlet.
  - When a transient snapshot changes, each particle keeps its z, and τ is re-evaluated on the
    new τ(z).

### 3.2 Prescribed radial profile (visual only)

- **Wall coordinate:** η = (r − r_co) / (r_box(θ) − r_co) ∈ [0, 1]. r_box(θ) is the distance
  to the square subchannel boundary (a symmetry line, where velocity is largest).
- **Shape:**
  - turbulent: φ = c_t · η^(1/7);
  - laminar: φ = c_l · (2η − η²).
- **Normalisation:** c_t and c_l are chosen so that the area-weighted mean of φ over the
  subchannel is 1. They are computed once by quadrature on the true geometry. The mean particle
  then moves at u(z), and the ensemble carries the computed flow rate.
- **Regime:** chosen per cell from the regime the solver reports for that cell (see Q1 for
  transitional). Particles carry (r, θ) and look up φ for their current cell.
- **Jitter:** small lateral jitter in (r, θ), only where the regime is turbulent. Its amplitude
  is a cosmetic setting, labelled "cosmetic turbulence (not computed)". Jitter is clamped to
  the coolant domain.

### 3.3 Particles

- **Count and seeding:**
  - default 2 000 particles, adjustable 200–10 000 (validated);
  - seeded uniformly over the subchannel cross-section (rejection sampling in the square minus
    the clad circle) with a fixed RNG seed, so runs are reproducible;
  - start uniformly distributed in τ, so the channel is already full (Q2).
- **Rendering:** one `PolyData` of points (spheres at High/Medium, plain points at Low)
  coloured by T_b at each particle's z. T_b is interpolated linearly in z: faces for a steady
  result, [T_in, cells…] for a transient one.
- **Per frame:** the point coordinates and the scalars are updated in place. No mesh is rebuilt.
- **Trails (optional):** the last k positions as line segments in one `PolyData`, updated in
  place.
- **Display coordinates:** z is scaled by the scene's axial scale (Phase 10), and the
  cross-section uses true radii.

### 3.4 Flow-state awareness

- **`FlowState` from ṁ(t)/ṁ_nominal:**
  - FLOWING if ≥ 0.95;
  - STARTING if below and rising;
  - REDUCED if below and not rising;
  - STOPPED if below `MIN_MASS_FLOW_KG_S`. Validation already rejects such runs, so STOPPED is
    only a reachable enum value for completeness.
- **On screen:**
  - status indicator;
  - mass-flow gauge (text + bar: "ṁ = 0.300 kg/s (100 %)");
  - "Flow visualization from 1D model — not CFD" label;
  - timeline markers from the scenario's event times;
  - `jump_to_event(k)`, plus next / previous-event keys.
- In a transient run the particles, colours and the Phase 10 solid colours all follow the
  animation time. A flow step therefore slows the particles and the fuel colours heat up.

### 3.5 HUD (`HudState`, pure)

- **Values at the particle's z and the animation time:**
  - z (m and % L) and time in channel (the particle's age since the inlet);
  - T_b, T_w, T_clad,max (largest clad radial node);
  - T_fuel,centreline;
  - q″ = h (T_w − T_b);
  - h, Re, local pressure p(z), and accumulated ΔP = p(0) − p(z).
- **Interpolation:** each value is interpolated linearly in z between the solver's own nodes
  (cell centres, or faces for p and steady T_b).
- **Sources:**
  - steady: the stored arrays;
  - transient: the snapshot arrays, with Re and p computed by `physics.channel_hydraulics`
    from that snapshot's T_b and ṁ (the solver's function; transient results do not store
    them — see Q5).
- **Drawing in PyVista:** a text block; a mini-map (channel outline + particle marker) in a
  small 2D chart; and a sparkline of T_b travelled so far. The Qt overlay in Phase 12 reuses
  `HudState`.

### 3.6 Cameras

- **Ride the Flow:**
  - camera at the ridden particle (display coordinates), looking +z up the channel and tilted
    slightly toward the rod;
  - yaw/pitch look-around offsets from the mouse (VTK observers); a release key;
    `jump_to(z_m)`;
  - the ridden particle is one particle of the system and keeps its own φ.
- **Fly-through:**
  - pure state (position, yaw, pitch); W/S along the view direction, keys/mouse for yaw and
    pitch;
  - every move is clamped to the coolant domain: r ≥ r_co + margin, |x|, |y| ≤ p/2 − margin,
    0 ≤ z ≤ L (display).
- **Guided tour:**
  - four keyframes: inlet → hottest fuel slice → gap close-up (Phase 10 preset) → outlet;
  - linked by the Phase 10 eased transitions;
  - captions are templates filled from the result, e.g. "Peak centreline temperature here:
    {T_fc_max:.0f} °C at z = {z:.2f} m", "Coolant leaves at {T_out:.1f} °C (+{ΔT:.1f} K)";
  - no number is hard-coded.

### 3.7 Time control, recording, performance

- **Playback:** sim Δt = wall Δt × speed (0.01–1, default 0.05). The indicator reads
  "Slow motion 20×", or "Real time" at 1×.
- **Controls:** `play()`, `pause()`, `step(n_frames=1)`, and `advance(dt_wall)` for the GUI timer.
- **Transients:** the animation clock runs over [0, t_end] and loops or stops at the end
  (setting).
- **Recording:**
  - MP4 (H.264, 30 fps, imageio-ffmpeg) and GIF (imageio), driven frame by frame (deterministic,
    not wall-clock);
  - PNG at 1×/2×/4× via the Phase 10 screenshot.
- **fps benchmark:** off-screen, 2 000 particles, the median frame time over ≥ 100 frames
  (update + render) at each quality level. Reported as measured; target ≥ 30 fps at Medium.

### 3.8 2D schematic

- **Figure:** a matplotlib Figure (OO API) with a vertical channel, inlet and outlet labels
  (T_in / T_out from the result), and a pump symbol with the flow state.
- **Animation:** dashes offset by `phase`. The dash speed in figure units per second is
  proportional to the mean u. The colour gradient goes from T_in to T_out.
- **API:** `draw_frame(phase)` updates artists only.

## 4. Test plan

| Test | Proves | Pass threshold |
|---|---|---|
| `test_transit_time_steady` | at 1×, the time for a φ = 1 particle from z = 0 to L equals Σ Δz_i / u_i (= ∫dz/u) | rel. 1 % (expected ~1e-12) |
| `test_transit_time_profile` | a particle with factor φ takes (∫dz/u)/φ | rel. 1 % |
| `test_particles_stay_in_domain` | after many frames (with jitter on, Hypothesis on seeds / speeds): r ≥ r_co, \|x\|, \|y\| ≤ p/2, 0 ≤ z ≤ L | structural |
| `test_recycling` | particles leaving at L re-enter at the inlet; the count is constant | exact |
| `test_profile_normalisation` | the area mean of φ over the subchannel = 1 for both shapes; φ(0) = 0 (wall); φ is largest at the boundary | 1e-6 |
| `test_profile_regime` | turbulent cells use 1/7, laminar cells the parabola; no jitter in laminar cells | exact |
| `test_flow_step_slows_particles` | after a mass-flow step of factor f, the particle speed ratio equals ṁ ratio × ρ ratio from the snapshots | rel. 1e-9 |
| `test_particle_colours` | particle scalar = T_b interpolated at its z (steady faces; transient nodes) | 1e-9 K |
| `test_hud_equals_solver` | every HUD value equals the solver value at the same z (interpolated), steady and transient; transient Re / p equal `channel_hydraulics` on the snapshot | rel. 1e-9 |
| `test_hud_accumulated_dp` | ΔP(z) = p(0) − p(z) from the solver's face pressures; ΔP at z = L equals `pressure_Pa[0] − pressure_Pa[-1]`; ΔP grows monotonically with z | rel. 1e-9 |
| `test_flow_state` | FLOWING / REDUCED / STARTING from ṁ(t) ratios and trend | exact |
| `test_timeline_events` | events and times for each scenario kind; `jump_to_event` sets the time | exact |
| `test_playback_speed` | speed range validated; indicator text "Slow motion 20×" at 0.05; step advances exactly speed × frame Δt | exact |
| `test_update_in_place` | frames update the same `PolyData` objects; actor count constant | exact |
| `test_ride_camera` | camera position = the ridden particle (display); view direction has +z; jump-to-z moves it; release restores the free camera | 1e-12 |
| `test_fly_through_bounds` | random moves (Hypothesis) never leave the coolant region | structural |
| `test_guided_tour` | 4 keyframes in order; hottest slice at argmax of T_fc; captions contain the computed values; changing the power changes the captions | string / exact |
| `test_not_cfd_label` | "Flow visualization from 1D model — not CFD" shown while the animation runs; jitter labelled cosmetic | string |
| `test_schematic_2d` | dash offset ∝ phase × speed; colours at the ends = T_in / T_out colours; no pyplot | exact |
| `test_recording` | MP4 and GIF written with the expected frame count and size; PNG at 2× is twice the window size | exact |
| `test_flow_demo` (integration, `--quick`) | the demo writes the expected files, including the fps table | names exist |
| architecture (existing) | no Qt in `visualization/` | passes |

Render tests use the Phase 10 `render_plotter` fixture: they are skipped with the reason when
there is no GL context. Target ≥ 90 % coverage on the new modules; all CLAUDE.md gates must pass.
The report gets the measured fps per quality level and the sample ride video
`artifacts/phase-11/ride_the_flow.mp4`.

## 5. Risks / open questions

- **Q1 — Profile in the transitional regime.** The solver tags cells laminar / transitional /
  turbulent. I propose the turbulent 1/7 profile for transitional cells, labelled, with no jitter
  there. The alternative is a blend weighted like the solver's Nu blend. Which?
- **Q2 — Initial fill.** I propose the channel already full of particles at t = 0 (uniform in
  travel time, i.e. a developed stream). The alternative is an empty channel filling from the
  inlet. OK?
- **Q3 — Flow-state thresholds.** FLOWING ≥ 95 % of nominal ṁ; otherwise STARTING if ṁ is
  rising, else REDUCED. STOPPED is defined but unreachable, because ṁ < 0.01 kg/s is rejected by
  validation. OK?
- **Q4 — HUD inside the 3D view.** I propose VTK text plus small PyVista 2D charts (mini-map,
  sparkline) now, and a Qt overlay in Phase 12 using the same `HudState`. If PyVista charts do
  not render off-screen on this machine, I would draw the mini-map and sparkline as 2D line
  actors instead (same data). OK?
- **Q5 — Re and p in transients.** Transient results do not store Re or pressure. I propose
  computing them for the HUD with the solver's own `channel_hydraulics` on each snapshot's T_b
  and ṁ. This is post-processing with the existing physics function, not new physics. OK?
- **Q6 — Performance target.** ≥ 30 fps with 2 000 particles at Medium is a target. Off-screen
  timing on this laptop (Intel Iris Xe) will be reported as measured. If Medium is below 30 fps,
  I will use cheaper point sprites at Medium and report both numbers. I will not tune the test
  to pass.
- **Q7 — Recording settings.** Sample ride: 1280 × 720, 30 fps, about 10 s at 0.05×, MP4
  (H.264) plus a short GIF. OK?
- **Q8 — Timeline clicking.** Clicking a marker needs the Qt timeline bar (Phase 12). Here I
  provide `jump_to_event` and next/previous-event keys in the PyVista view. OK?
- **Q9 — Scope.** The master prompt allows moving the guided tour and fly-through to v1.1 if time
  is short. I propose doing them now, as specified. Defer?
- **Q10 — 2D schematic in Phase 11.** §4B.3 lists it, and the dashboard that shows it is Phase 12.
  I propose building it now as a pure matplotlib figure with `draw_frame`. OK?
- **Risk — honesty labels.** Particles, the near-wall band and the jitter are visual cues. Each
  carries its label ("not CFD", "visual cue", "cosmetic"), and the tests check the labels.
- **Risk — time scales.** At 1× a particle crosses 3.66 m in ~0.8 s, and at 1:20 display scale
  that is 0.18 m. The exact travel-time march (§3.1) keeps the physics right at any frame rate.
