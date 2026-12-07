# Phase 10 — Realistic 3D Scene

**Status:** 🟡 READY FOR REVIEW (plan approved 2026-12-07 with default answers to Q1–Q8; see the report in `docs/PROGRESS.md` for deviations)
**Branch (on GO):** `phase/10-3d-scene`
**Owner (review):** Siyam S. Buzuneh (scene, materials, lighting, quality, cameras) · Geleta S.
Jarso (fuel/clad temperature mapping, pellet stack) · Imran N. Abajebal (coolant volume and
T_b mapping) · Leul A. Kassahun (scene API for the 3D tab, playback hooks) · Mulisa T. Chali
(mapping-equals-result tests)
**Date:** 2026-12-07

---

## 1. Objective

Build a realistic 3D view of the simulated fuel channel. Every colour in it comes from the
computed result (master prompt §4B.1; proposal §10.3, which is not in the repository, so this
plan follows §4B.1 and the Phase 10 roadmap entry).

Exit criteria (master prompt, Phase 10):
- PyVista builders for the pellet stack, gap, cladding and coolant subchannel, with true radii and
  an axial-exaggeration option.
- PBR materials, environment lighting, shadows, SSAO and anti-aliasing.
- Temperature fields mapped as scalars: fuel and clad from T(r, z), coolant from T_b(z). Three
  modes: realistic, thermal and glow.
- Cutaway, slice and exploded views.
- An optional 17×17 assembly context with the simulated rod highlighted.
- A blueprint-wireframe 3D toggle.
- Camera presets with smooth transitions.
- Automatic quality fallback.
- Transient playback with a time slider.
- No Qt imports in `visualization/`.
- Off-screen renders at each quality level in `artifacts/phase-10/`.
- An on-screen label: "computed 1.5D results, not CFD".

Out of this phase:
- Tracer particles, flow animation, "Ride the Flow", fly-through, guided tour and recording
  (Phase 11).
- The Qt 3D tab (`interface/viewer_3d.py`, Phase 12). This phase delivers a scene API that works
  on any `pyvista.Plotter`. pyvistaqt's `QtInteractor` is a `Plotter`, so the GUI reuses it
  unchanged.

No physics, solver or config-schema changes.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/visualization/scene/materials.py` | implement: frozen `MaterialLook` (colour, metallic, roughness, opacity, specular for non-PBR); presets `ZIRCALOY` (metallic 0.9, roughness 0.35), `UO2` (dark ceramic, metallic 0, roughness 0.7), `WATER` (light blue, opacity ≈ 0.25), `HELIUM_GAP`, `STEEL` (assembly parts); `apply_kwargs(look, quality)` → `add_mesh` kwargs (PBR or Phong) |
| `src/radtherm/visualization/scene/lighting.py` | implement: three-point lights (key, fill, rim) placed from the scene bounds; a procedural environment cubemap (sky-to-ground gradient generated with NumPy, no download, see Q1) |
| `src/radtherm/visualization/scene/quality.py` | implement: `QualityLevel` (HIGH / MEDIUM / LOW) with a frozen `QualitySettings` (PBR, environment map, shadows, SSAO, anti-aliasing mode, smooth shading, angular resolution, pellet segmentation); `GLCapabilities.from_render_window(...)` (parses the OpenGL version and renderer); `choose_quality(requested, caps)`; `apply_quality(plotter, settings)`, which steps down and logs a WARNING if a feature fails to enable |
| `src/radtherm/visualization/scene/assembly_context.py` | implement: visual-only 17×17 context: rods (merged into one mesh for speed), guide tubes, the instrument tube, the simulated rod highlighted, spacer grids, and top/bottom nozzles. Shares `lattice_pattern` with the blueprint sheets |
| `src/radtherm/visualization/reactor_3d.py` | implement: geometry builders and temperature mapping (§3.1–3.3); `ChannelScene` (§3.5) |
| `src/radtherm/visualization/camera/presets.py` | implement: `CameraPreset` (ISOMETRIC, TOP, SIDE, GAP_CLOSE_UP, ASSEMBLY); `CameraState` (position, focal point, view-up, view angle); `preset_state(preset, bounds, ...)`; `interpolate(a, b, t)` with ease-in-out; `transition(a, b, n_frames)` |
| `src/radtherm/visualization/lattice.py` | **new**: `lattice_pattern`, `LatticeCell` and the guide-tube table moved out of `blueprint/sheets.py`, so 2D and 3D share one source (`blueprint` re-exports them; no behaviour change) |
| `scripts/phase10_render_gallery.py` | **new**: off-screen renders of every view × quality level to `artifacts/phase-10/` (`--quick` for tests) |
| `tests/unit/visualization/scene/test_*.py`, `tests/unit/visualization/test_reactor_3d.py`, `tests/unit/visualization/test_camera_presets.py` | **new** (see §4) |
| `tests/integration/test_render_gallery.py` | **new** |
| `docs/PROGRESS.md`, `CHANGELOG.md` | status, report |

Layering: `visualization/` imports core, matplotlib (colormaps only), PyVista and VTK, never Qt.
This is guarded by `tests/unit/test_architecture.py`.

---

## 3. Design

### 3.1 Geometry builders (true radii)

- **Scene units:** metres (SI), the same as the model. The radial coordinates are the true
  config radii; only z is scaled.
- **Axial scale (Q2):** display z = z · `axial_scale`. The default is **0.05**: 3.66 m is drawn
  as 0.183 m, so the rod looks 19:1 instead of 385:1. The range is 0.01–1.0, and 1.0 is true
  scale. The scale is shown on screen ("axial scale 1:20"). Radii are never scaled.
- **Volumetric fields (thermal and glow modes, cutaway, slice):** cylindrical
  `pyvista.StructuredGrid`s:
  - **fuel:** r ∈ {0, fuel radial nodes};
  - **gap:** an annulus R_f…r_ci with no temperature (drawn transparent, or hidden);
  - **clad:** r ∈ clad radial nodes (r_ci…r_co);
  - **coolant:** the square subchannel p × p with the rod hole removed, built as a structured
    "square-to-circle" grid between r_co and the square boundary.

  The angular resolution comes from the quality level. The angular span is 360°, or 270° for
  the quarter cutaway (§3.4).
- **Pellet stack (realistic mode):** individual pellets of `ILLUSTRATIVE_PELLET_HEIGHT_M`
  (9.8 mm, shared with Phase 09), with chamfers at High quality. There are about 373 pellets for
  L = 3.66 m. Medium draws segmented pellets without chamfers; Low draws one cylinder. End caps
  and the plenum are the same illustrative constants as on sheet 2.

### 3.2 Temperature mapping

- **Fuel and clad:** point data `temperature_K` on the volumetric grids.
  - **Radially,** the grid nodes are the solver's radial nodes, so the values are copied exactly.
    (The fuel centreline node is r = 0, which is already a node.)
  - **Axially,** the grid nodes are [z_faces[0], z_m…, z_faces[-1]]. At the cell centres the
    values equal the field exactly. At the two ends the end-cell value is held (documented; no
    extrapolation).
- **Coolant:** T_b at the faces (`T_bulk_faces_K`), constant over each cross-section (it is a 1D
  model). Cells are not used.
- **Display:** the scalars are converted to °C at the display boundary (`TemperatureUnit`,
  default °C, as in Phase 08). The scalar bar title is "T (°C)".
- **Shared scale:** fuel and clad share one scalar range (min over clad … max over fuel), as in
  the Phase 08 r–z map. The coolant has its own range and a second, small bar.
- **Modes (`ColorMode`):**
  - `REALISTIC`: PBR materials; no scalars.
  - `THERMAL`: `inferno` on fuel and clad; the coolant is translucent and coloured by T_b on its
    own bar.
  - `GLOW` (Q4): realistic materials, but each fuel/clad point colour blends from the material
    colour to the blackbody colour of its temperature. The weight is
    w = clip((T − T_glow,start)/(T_max − T_glow,start), 0, 1), with T_glow,start = 600 °C
    (named constant), and the result is shown with raised ambient. It is a visual cue driven by
    the computed T; it is not true emission or bloom.

### 3.3 Transient playback

- `ChannelScene.set_time(t)` takes the nearest snapshot (`snapshots.field_at`, Phase 08) and
  **replaces the point-data arrays in place**. Meshes and actors are not rebuilt.
- The scalar ranges are fixed over the whole transient, so the colours can be compared between
  times.
- `add_time_slider(scene)` adds a PyVista (VTK) slider widget, not a Qt one, over [0, t_end].
  The Phase 12 GUI may use its own Qt slider that calls `set_time` instead.
- A text actor shows "t = … s".

### 3.4 Views

- **Quarter cutaway:** the grids are built with a 270° span, so the cut faces show T(r, z)
  inside the fuel and clad. This is cleaner than clipping and keeps exact node values.
- **Axial slice:** `set_slice(z_m | None)` shows a z-normal cut through the fuel, clad and
  coolant grids, coloured by T. Repeated calls (the GUI animates by stepping z) update one slice
  actor.
- **Exploded view (Q3):** with the quarter cut, the layers (pellets, gap, clad, coolant) are
  moved outward along the bisector of the removed quarter. The spacing is chosen so that their
  bounding boxes do not overlap, and each layer gets a leader label.
- **Assembly context:** a toggle that adds the 17×17 lattice around the simulated rod (the rod
  at the configured lattice position). Spacer grids are drawn at the config's
  `spacer_grid_positions_m` if any are given; otherwise 8 illustrative grids are used (Q6). Top
  and bottom nozzles are illustrative boxes. The label reads "assembly context: visual only".
- **Blueprint 3D:** a toggle with the background `#0B3D91`, feature edges and wireframe in
  white/cyan (from the Phase 09 `BLUEPRINT` theme), and a grid floor. Lighting and scalars are
  off. Toggling back restores the previous mode.
- **Labels:** "computed 1.5D results, not CFD" (always on), the axial-scale note, the scalar bars
  and the time text.

### 3.5 Scene API (no Qt)

`ChannelScene(plotter, result, *, quality=..., mode=..., axial_scale=..., unit=...)` is a
stateful view object that owns its actors on the given plotter. It is the only stateful class in
this phase; the builders and mappings are pure functions.

Methods:
- `set_mode(ColorMode)`;
- `set_cutaway(bool)`;
- `set_slice(z_m | None)`;
- `set_exploded(bool)`;
- `set_assembly(bool)`;
- `set_blueprint(bool)`;
- `set_axial_scale(float)` (rebuilds the geometry);
- `set_time(t)`;
- `camera_to(preset, *, frames=0)` (`frames > 0` returns the interpolated `CameraState`s for the
  caller's timer; `frames = 0` jumps);
- `screenshot(path, scale=1)`.

`SteadyResult` and `TransientResult` are both accepted.

### 3.6 Camera presets and transitions

- **Presets:** computed from the scene bounds, so they follow `axial_scale` and the assembly
  toggle:
  - **isometric:** 30° elevation, 45° azimuth;
  - **top-down cross-section:** looking −z at the hottest slice;
  - **side elevation;**
  - **gap close-up:** looking at the cut face near the hottest slice, framed on R_f…r_co;
  - **assembly overview.**
- **Transitions:** position, focal point and view-up are interpolated with smoothstep easing
  (3t² − 2t³). The view-up is re-normalised. The default is 30 frames.

### 3.7 Quality levels and fallback

| Level | PBR + environment | Shadows | SSAO | Anti-aliasing | Angular resolution | Pellets |
|---|---|---|---|---|---|---|
| HIGH | yes | yes | yes | SSAA | 96 | segmented, chamfered |
| MEDIUM | yes | no | yes | FXAA | 64 | segmented |
| LOW | no (Phong) | no | no | FXAA | 32 | one cylinder |

- **Detection at startup:** `GLCapabilities` reads the renderer's OpenGL version and renderer
  string.
  - Software renderers (llvmpipe, softpipe, "GDI Generic", SwiftShader) or OpenGL < 3.2 → LOW.
  - Anything else → the requested level (default MEDIUM).
- **Fallback at enable time:** if enabling a feature raises, or VTK reports an error through the
  output window, `apply_quality` steps down one level and logs a WARNING. The tests drive this
  with fake capabilities and a plotter stub that raises.

---

## 4. Test plan

All rendering tests use PyVista off-screen; most build meshes without rendering.

| Test | Proves | Pass threshold |
|---|---|---|
| `test_true_radii` | pellet, gap, clad and coolant grids: max/min radial distance = R_f, r_ci, r_co; coolant boundary = ±p/2 | rel. 1e-12 |
| `test_axial_scale` | z extent = L · axial_scale for 0.01, 0.05 and 1.0; radii unchanged | rel. 1e-12 |
| `test_fuel_clad_mapping_equals_field` | grid point T at (r_i, z_k) equals T_fuel/T_clad at the cell centres; end rows equal the end cells | 1e-12 K |
| `test_coolant_mapping_equals_faces` | coolant point T at each face plane equals `T_bulk_faces_K` | 1e-12 K |
| `test_shared_scalar_range` | fuel and clad share one range; °C arrays = K − 273.15 | exact |
| `test_color_modes` | realistic: no scalars; thermal: scalars + `inferno`; glow: RGB blend weights 0 below T_glow,start and 1 at T_max | exact |
| `test_cutaway_span` | no grid point lies strictly inside the removed quarter; cut faces carry T | structural |
| `test_slice` | slice at z: T values equal the interpolated field at that z | 1e-10 K |
| `test_exploded_no_overlap` | layer bounding boxes are pairwise disjoint when exploded, nested when not | structural |
| `test_pellet_stack` | pellet count = ceil(L / pellet height) at High/Medium; one body at Low; total length = L · axial_scale | exact |
| `test_assembly_context` | 289 positions (264 fuel incl. the simulated rod, 24 guide, 1 instrument); the simulated rod highlighted at the chosen position; spacer grids at the config positions when given; "visual only" label | exact |
| `test_shared_lattice` | blueprint and 3D use the same `lattice_pattern` (module move, no change) | identity |
| `test_blueprint_3d_toggle` | background = `#0B3D91`, wireframe/edges on, scalars off; toggling back restores the mode | exact |
| `test_set_time_updates_in_place` | the arrays change to the snapshot values; actor count and mesh ids unchanged; ranges fixed | exact |
| `test_time_slider` | the slider range is [0, t_end] and its callback calls `set_time` | exact |
| `test_camera_presets` | each preset looks at the scene (focal point inside the bounds; view-up ⟂ view direction) | 1e-9 |
| `test_camera_transition` | endpoints exact; easing monotone; n frames; unit view-up | 1e-12 |
| `test_quality_choice` | software renderer → LOW; GL 3.1 → LOW; GL 4.5 Intel → requested | exact |
| `test_quality_fallback` | a raising feature steps down one level with a WARNING log | exact |
| `test_not_cfd_label` | the label text is present in every mode | string |
| `test_render_smoke` (off-screen, LOW and MEDIUM) | screenshot has the expected size; realistic and thermal images differ | non-empty / differ |
| `test_render_gallery` (integration, `--quick`) | the gallery writes the expected PNG names | names exist |
| architecture (existing) | no Qt in `visualization/` | passes |

Target ≥ 90 % coverage on the new 3D modules. All CLAUDE.md gates must pass.

---

## 5. Risks / open questions

- **Q1 — Environment map.** PyVista's sample HDRIs are downloaded from the internet at run time,
  and bundling a third-party HDRI adds a licence question. I propose a **procedural cubemap**
  (sky-to-ground gradient generated in code), which needs no download and no new asset. The
  reflections are plausible but not photographic. OK?
- **Q2 — Axial scale.** I propose a default display scale of **0.05** (1:20 axially; radii
  true), adjustable 0.01–1.0, with the factor always shown on screen. OK, or another default?
- **Q3 — "Exploded view, separated radially".** Concentric shells cannot be pulled apart
  radially without overlapping each other, so I propose moving the quarter-cut layers outward
  along the cut bisector until they clear each other, with leader labels. The alternative is an
  axial "telescope" (pellet stack pulled out of the clad). Which do you prefer?
- **Q4 — Glow mode.** VTK has no simple bloom. I propose per-point colour blending to the
  blackbody colour above 600 °C, with raised ambient: a visual cue driven by the computed T, not
  real emission. OK?
- **Q5 — Pellet segmentation.** About 373 pellets for 3.66 m. I propose chamfered pellets at
  High, plain segmented pellets at Medium and one cylinder at Low. The temperature modes use the
  continuous volumetric grid, not the pellet meshes. OK?
- **Q6 — Spacer grids and nozzles.** The reference case has no spacer-grid positions. I propose
  the config positions when given, otherwise 8 evenly spaced illustrative grids, with
  illustrative nozzle boxes. All of it is labelled visual-only. OK?
- **Q7 — Time slider.** I propose a VTK slider widget inside the scene (works off-screen and in
  any Plotter), plus `set_time` for the Phase 12 Qt slider. OK?
- **Q8 — Default quality.** I propose MEDIUM by default, with HIGH chosen by the user. Detection
  only ever lowers the level. OK?
- **Risk — GPU features on this laptop.** On the dev machine (Intel Iris Xe, OpenGL 4.5,
  PyVista 0.49.3, VTK 9.7.2) an off-screen PBR + SSAO + SSAA + shadows render works (about
  2.5 s for the first frame). It prints VTK "framebuffer not bound" warnings when shadows and
  SSAO are combined. If that combination renders wrongly, HIGH will drop shadows; I'll report
  what I see.
- **Risk — CI without a GPU.** The CI runs on ubuntu-latest and windows-latest with no
  OpenGL setup. The mesh and mapping tests need no rendering. The few render tests need an
  OpenGL context. I propose a virtual display on Linux CI: an
  `apt-get install xvfb libgl1-mesa-dri` step in `ci.yml` plus `pyvista.start_xvfb()` in the test
  fixture. If no context can be created, the render tests are **skipped with a stated
  reason**, never silently passed. OK to change `ci.yml`?
- **Risk — test time.** Each PBR render costs about 1–3 s. The unit tests render only at LOW and
  MEDIUM at a small window size. The full gallery runs in the integration test only with
  `--quick`.
- **Risk — moving `lattice_pattern`.** This is a small refactor of Phase 09 code, so 2D and 3D
  cannot disagree. The blueprint public API stays the same (re-export), and the Phase 09 tests
  must still pass unchanged.
