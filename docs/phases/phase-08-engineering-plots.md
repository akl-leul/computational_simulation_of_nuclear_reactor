# Phase 08 — 2D Engineering Visualization

**Status:** ✅ APPROVED 2026-12-07, merged and tagged `phase-08` (plan approved 2026-12-07 with default answers to Q1–Q9)
**Branch (on GO):** `phase/08-engineering-plots`
**Owner (review):** Siyam S. Buzuneh (all figures, style, gallery) · Mulisa T. Chali (data
selection from results, snapshot lookup) · Imran N. Abajebal (pressure and flow figures) ·
Geleta S. Jarso (radial profile, heat generation, r–z map)
**Date:** 2026-12-07

---

## 1. Objective

Turn steady and transient results into the standard 2D engineering plots that the GUI (Phase 12)
and the exports will show.

Exit criteria (master prompt, Phase 8):
- Pure figure-factory functions: a result object goes in, a matplotlib `Figure` comes out. They
  cover:
  - the radial fuel + clad T profile at a chosen z;
  - the axial T_b / T_w / T_clad,max / T_fuel,max;
  - the axial heat-generation profile;
  - the pressure along the channel;
  - a velocity/Re summary;
  - an r–z temperature heat map;
  - time histories for transients.
- A consistent style module, a colour-blind-safe palette, and labelled axes with units.
- A gallery of PNGs in `artifacts/phase-08/`.
- Image-smoke tests: each figure builds and has the expected axes and labels.

No physics or solver changes. The figures only read results (plus the axial shape function for
the reference curve).

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/visualization/style.py` | **new**: palette, colour roles, colormap, sizes, `TemperatureUnit`, `new_figure`, `style_axes`, `save_png` |
| `src/radtherm/visualization/snapshots.py` | **new**: `field_at(result, time_s=None)` → `FieldState` (steady field, or the nearest transient snapshot), `axial_index(mesh, z_m)` |
| `src/radtherm/visualization/engineering_plots.py` | implement (stub today): radial profile, axial temperatures, heat generation, pressure, flow summary, transient histories |
| `src/radtherm/visualization/temperature_map.py` | implement (stub today): r–z heat map |
| `src/radtherm/visualization/verification_figures.py` | use `style.save_png` and the shared palette (Q8); behaviour unchanged |
| `src/radtherm/utils/units.py` | add array-friendly `kelvin_to_celsius` overload (or a `K → °C` helper for arrays) |
| `scripts/phase08_plot_gallery.py` | **new**: writes the gallery to `artifacts/phase-08/` (steady reference + power-step and flow-step transients, in °C and K) |
| `tests/unit/visualization/test_style.py`, `test_snapshots.py`, `test_engineering_plots.py`, `test_temperature_map.py` | **new** |
| `tests/integration/test_plot_gallery.py` | **new**: runs the gallery script into `tmp_path` |
| `docs/PROGRESS.md`, `CHANGELOG.md` | status, report |

Layering: `visualization` imports core and matplotlib only (never Qt). The existing architecture
test enforces this. All figures use the object-oriented API (`matplotlib.figure.Figure`, no
`pyplot`, no global state), as in Phase 07.

---

## 3. Design

### 3.1 Style module

- **Palette (lines):** Okabe–Ito, a colour-blind-safe qualitative palette of 8 colours. Physical
  quantities get fixed colour roles, so the same quantity looks the same in every figure:

  | Role | Colour | Used for |
  |---|---|---|
  | `fuel` | vermillion `#D55E00` | fuel centreline, fuel profile |
  | `clad` | blue `#0072B2` | cladding inner (max) temperature, clad profile |
  | `wall` | bluish green `#009E73` | cladding outer wall |
  | `coolant` | sky blue `#56B4E9` | bulk coolant |
  | `saturation` | black, dashed | T_sat reference |
  | `power` | orange `#E69F00` | heat generation, power factor |
  | `flow` | reddish purple `#CC79A7` | velocity, ṁ |
  | `reference` | grey | analytical/reference curves |

  Line styles and markers differ too, so a plot is also readable in greyscale.
- **Colormap (heat map):** `inferno`. It is perceptually uniform and readable with common colour
  vision deficiencies, and it matches the thermal colormap planned for the 3D scene (master
  prompt §4B.1).
- **Temperature unit:** `TemperatureUnit` (`CELSIUS` default, `KELVIN`). The master prompt §2.4
  says K internally and °C for display. The conversion happens at this boundary through
  `radtherm.utils.units`. Axis labels carry the unit, e.g. "T (°C)".
- **Other units shown:** r in mm, z in m, q' in kW/m, q'' in MW/m², p in MPa, ΔP terms in kPa,
  velocity in m/s, time in s.
- **Fixed sizes and fonts:** `new_figure(kind)` uses fixed figure sizes, dpi, font sizes,
  constrained layout and a light grid. `save_png` writes metadata-free PNGs; it moves here from
  `verification_figures`, which keeps re-exporting it.

### 3.2 Snapshot selection

- `field_at(result, time_s=None)`:
  - a steady result → `result.field`;
  - a transient result → the snapshot nearest to `time_s` (default: the last one). The figure
    title states the actual snapshot time.
  - `time_s` outside [t₀, t_end] → `ValueError`.
- `axial_index(mesh, z_m)` → the nearest cell centre. `z_m` outside [0, L] → `ValueError`.
- The default z is the slice with the highest fuel centreline temperature. No interpolation is
  done: the figure shows a computed slice and states its z.

### 3.3 Figures

| Function | Input | Content |
|---|---|---|
| `radial_profile_figure(result, *, z_m=None, time_s=None, unit)` | steady or transient | T(r) in the fuel and cladding nodes at one slice. The gap is a shaded band with its ΔT annotated; the coolant T_b is a horizontal line beyond r_co; the regions are labelled. x = r (mm). |
| `axial_temperature_figure(result, *, time_s=None, unit)` | steady or transient | T_fuel,max (centreline), T_clad,max (inner clad node, the clad maximum in each slice), T_w and T_b against z, plus the T_sat line. Peaks are marked with their values. |
| `heat_generation_figure(steady, *, unit)` | steady | q'(z) per cell as a step (kW/m); the continuous q'_avg·F(z) reference; and the wall heat flux q''(z) (MW/m²) on a second axis. Total Q_gen and the peaking factor go in the title. |
| `pressure_figure(steady)` | steady | Left: p(z) at the faces (MPa), with the inlet loss shown as a drop at z = 0. Right: a bar chart of the ΔP terms (friction, local, elevation, total) in kPa. |
| `flow_summary_figure(steady)` | steady | Left: u(z) (m/s). Right: Re(z), with the regime boundaries (2 300, 4 000, 10 000) as lines and the regime bands shaded. The text box gives ṁ, Re at inlet/outlet/average, and Pr. |
| `rz_temperature_map(result, *, time_s=None, unit, contours=True)` | steady or transient | `pcolormesh` over r (mm) × z (m) for the fuel and clad nodes. The gap is left blank (masked). It has a colorbar with the unit, optional isotherms, and the hottest point marked. The axes are not equal aspect (r is millimetres, z is metres), and the figure says so. |
| `transient_history_figure(transient, *, unit)` | transient | Three panels sharing t: (a) peak centreline T, max clad T and T_out; (b) the drivers: P/P₀, ṁ/ṁ₀ and T_in (on a second axis); (c) the per-step energy-balance error (log scale). |

- **Inputs:** every function takes only the result plus keyword options and returns a `Figure`.
- **No side effects:** nothing is shown or saved.
- **Unsupported inputs:** passing a transient result to a steady-only figure raises `TypeError`
  with a clear message. Transient results do not store pressure, velocity or Re (Q6).

### 3.4 Gallery script

`python scripts/phase08_plot_gallery.py [--out artifacts/phase-08]` writes:
- `steady_*.png` for all 6 steady figures (°C), plus `steady_axial_K.png` to show the unit
  toggle;
- for the power step (×1.2) and the flow step (−15 %):
  - `transient_<scenario>_history.png`;
  - `_radial_t<..>.png`, `_axial_t<..>.png` and `_map_t<..>.png` at t = 0 and the end.

It prints the list of files.

---

## 4. Test plan

| Test | Proves | Pass threshold |
|---|---|---|
| `test_palette_is_okabe_ito` | the roles map to the 8 Okabe–Ito colours and are all distinct | exact hex values |
| `test_temperature_unit_conversion` | °C/K conversion and labels | exact (273.15 offset) |
| `test_field_at_steady_and_transient` | nearest snapshot, default last, out-of-range error | exact index; `ValueError` |
| `test_axial_index` | nearest cell centre; z outside [0, L] rejected | exact; `ValueError` |
| `test_radial_profile_*` | builds; x label "r (mm)", y label with unit; fuel/clad data equal the result slice (converted); the gap band and T_b line are present; default z is the hottest slice; the title states z (and t) | data equal to 1e-12 |
| `test_axial_temperature_*` | four temperature lines + T_sat; the line data equal the result arrays; K vs °C differ by exactly 273.15 | 1e-12 |
| `test_heat_generation_figure` | step data equal `linear_heat_rate_W_m`/1000; the twin axis has the q'' label; the title Q_gen equals the summary | 1e-12 / string |
| `test_pressure_figure` | the profile equals `pressure_Pa`/1e6; the bar heights equal the ΔP terms/1e3 | 1e-12 |
| `test_flow_summary_figure` | u and Re lines equal the result; the regime lines are at 2 300 / 4 000 / 10 000 | exact |
| `test_rz_map_*` | the mesh shape covers fuel + clad; the gap is masked; the colorbar label has the unit; the hottest point marker sits at the max | exact |
| `test_transient_history_figure` | 3 panels, shared x; the peak line equals max over z of the centreline T per snapshot | 1e-12 |
| `test_steady_only_figures_reject_transient` | clear `TypeError` | raises |
| `test_figures_have_titles_and_labels` (parametrised over all factories) | every visible axes has x and y labels with units in parentheses | string check |
| `test_no_pyplot_state` | the factories do not register figures with pyplot | `plt.get_fignums()` unchanged |
| `test_plot_gallery_script` (integration) | the gallery runs end to end on a small mesh | expected PNG names exist, > 0 bytes |

All quality gates per CLAUDE.md. Visualization is outside the 90 % core gate but counts toward the
80 % overall gate. I aim for ≥ 95 % on the new modules.

---

## 5. Risks / open questions

- **Q1 — Display unit.** I propose °C as the default display unit, with a K option on every
  temperature figure (master prompt §2.4: "Kelvin internally, °C for display"). OK?
- **Q2 — Palette and colormap.** I propose Okabe–Ito for lines, with fixed colour roles per
  quantity, and `inferno` for the heat map. The alternative for the heat map is `cividis`
  (designed for colour vision deficiency, but less "thermal" looking). OK with `inferno`?
- **Q3 — Meaning of "T_clad,max" and "T_fuel,max" on the axial plot.** I take them per slice: the
  cladding maximum is the inner clad node (heat flows outward), and the fuel maximum is the
  centreline. Their maxima over z are marked as peaks. OK?
- **Q4 — "Chosen z".** I propose the nearest computed slice, with no interpolation, defaulting to
  the hottest slice. The figure states the z actually used.
- **Q5 — Heat-generation figure.** I propose q'(z) per cell (kW/m), the continuous q'_avg·F(z)
  reference, and the wall heat flux q'' on a second axis. q''' (W/m³) would be the alternative
  quantity, but q' is the one students usually compare with the 17.8 kW/m average.
- **Q6 — Transient coverage.** Transient results store temperatures, h, ṁ, power and T_in, but no
  pressure, velocity or Re per step. So pressure, flow and heat generation are steady-only, and
  temperature-based figures accept a transient snapshot time. Adding p/u/Re histories would mean
  changing `TransientResult`, which is out of this phase's scope. OK?
- **Q7 — Gallery location.** The gallery goes in `artifacts/phase-08/` (git-ignored, per the spec).
  I don't plan to commit it, unlike the verification figures, which the report links to.
- **Q8 — Reuse in Phase 07 code.** I propose to move `save_png` into `style.py` and switch the
  verification figures to the shared palette. This changes colours only; the report figures would
  be regenerated and recommitted. The alternative is to leave Phase 07 untouched.
- **Q9 — The Phase 06 history script** (`scripts/phase06_transient_histories.py`) keeps its own
  quick plots. I won't refactor it; the new `transient_history_figure` supersedes it for the GUI.
- **Risk — readability at small sizes in the GUI.** The fixed sizes are tuned for PNG export. The
  GUI (Phase 12) may need its own size; the factories take an optional `size_in` argument for
  this.
