# Phase 09 — Blueprint Engineering Drawings

**Status:** ✅ APPROVED 2026-12-07, merged and tagged `phase-09` (plan approved 2026-12-07 with default answers to Q1–Q7)
**Branch (on GO):** `phase/09-blueprint-drawings`
**Owner (review):** Siyam S. Buzuneh (drawings, themes, conventions, export) · Geleta S. Jarso
(radial section and pellet stack dimensions) · Imran N. Abajebal (subchannel sheet: A, P_w, D_h;
flow overlay) · Leul A. Kassahun (sheet API for the GUI tab, export) · Mulisa T. Chali
(dimension-equals-config tests)
**Date:** 2026-12-07

---

## 1. Objective

Produce engineering drawings of the simulated fuel channel, generated live from the current
configuration (master prompt §4B.2).

Exit criteria (master prompt, Phase 9):
- All four sheets are generated live from the config, with dimensions, hatching, centre lines,
  section markers and the title block.
- Three themes.
- The live flow overlay on the longitudinal section.
- Multi-sheet PDF, SVG and 300-dpi PNG export.
- Tests that the dimension labels equal the config values (change a radius → the label changes).
- Blueprint sheets saved to `artifacts/phase-09/`.

Out of this phase:
- **The "Blueprint 3D" toggle** belongs to the 3D view and comes in Phase 10.
- **The Blueprint GUI tab** comes in Phase 12. This phase delivers the figure API it will call.
- **Animation of the overlay** is driven by the GUI (Phase 11/12) by redrawing with a
  phase parameter (Q4).

No physics, solver or config-schema changes.

---

## 2. Files

| Path | Action |
|---|---|
| `src/radtherm/visualization/blueprint/themes.py` | implement: `BlueprintTheme` (frozen): background, line, accent, dimension, hatch and grid colours, plus a grid flag. Three themes: `BLUEPRINT` (#0B3D91, white/cyan, fine grid), `PAPER` (white, black), `DARK` |
| `src/radtherm/visualization/blueprint/hatching.py` | implement: material → ISO-style hatch (UO₂ `//`, Zircaloy `xx`, water `..`, gap blank with a note) and the `hatched_patch` helper |
| `src/radtherm/visualization/blueprint/dimensions.py` | implement: `linear_dimension`, `diameter_dimension`, `radial_dimension`, `leader_callout`, `centre_line`, `section_marker`, `scale_bar`, `break_lines`; `format_mm(value_m)` gives the label text |
| `src/radtherm/visualization/blueprint/title_block.py` | implement: `TitleBlockInfo` (frozen: drawing no., sheet x of n, scale, units, date, revision, title) and `draw_title_block` with the fixed texts (RADTHERM, Shaggar Institute of Technology, Dept. of Nuclear Engineering, "Drawn by: Group 3", "EDUCATIONAL — NOT FOR CONSTRUCTION") |
| `src/radtherm/visualization/blueprint/sheets.py` | implement: `radial_section_sheet`, `longitudinal_section_sheet`, `subchannel_sheet`, `lattice_sheet`, `all_sheets(case, *, theme, result=None, flow_phase=0.0, issued=None)`, `export_sheets(figures, out_dir, *, formats)` |
| `src/radtherm/visualization/blueprint/__init__.py` | public API re-exports |
| `scripts/phase09_blueprints.py` | **new**: writes all sheets × 3 themes to `artifacts/phase-09/` (PNG 300 dpi, SVG, one multi-sheet PDF per theme), plus the longitudinal sheet with the flow overlay |
| `tests/unit/visualization/blueprint/test_*.py` | **new** (see §4) |
| `tests/integration/test_blueprint_export.py` | **new** |
| `docs/PROGRESS.md`, `CHANGELOG.md` | status, report |

Layering: `visualization` imports core and matplotlib only, never Qt (guarded). Object-oriented
API; no pyplot.

---

## 3. Design

### 3.1 Sheet format and scale

- **Format:** A3 landscape (420 × 297 mm). The figure size is exactly A3 in inches.
- **Border and title block:** a 10 mm border, and the title block at the bottom right
  (180 × 56 mm).
- **Drawing area:** one axes object in drawing units of **millimetres**, placed so that 1 mm of
  drawing equals `scale` mm of paper. A printed sheet is therefore at the stated scale. A test
  checks the axes extent against the scale.
- **Default scales:**

  | Sheet | Default scale | Reason |
  |---|---|---|
  | Radial section | 10:1 | The pin (Ø9.5 mm) becomes 95 mm on paper. |
  | Subchannel | 10:1 | The 12.6 mm cell becomes 126 mm. |
  | Lattice | 1:1 | The assembly is 214 mm. |
  | Longitudinal section | 2:1 with a broken view | Q2 |

  If the configured geometry does not fit the drawing area at the default scale, the next
  standard scale down is used (10:1, 5:1, 2:1, 1:1, 1:2, 1:5). The title block shows the scale
  actually used.
- **Dimension text:** in mm, with 2 decimals for the pitch, diameters and lengths, and 3 for the
  gap and clad thicknesses (the gap is only 0.084 mm). Labels are always produced by
  `format_mm(config value)`, so they cannot drift from the config.

### 3.2 Sheets

1. **Radial cross-section (A–A).**
   - **Regions:** the fuel disc (UO₂ hatch), the gap annulus (blank, labelled "He gap"), the
     cladding annulus (Zircaloy hatch), and water (water hatch) inside the square subchannel
     boundary at pitch p.
   - **Dimensions:** Ø pellet (2R_f), clad ID (2r_ci), clad OD (2r_co), pitch p, and leader
     callouts for the gap thickness and the clad thickness.
   - **Drafting:** centre lines, a scale bar, and a detail view of the gap at higher scale
     (5× the sheet scale), because at 10:1 the gap is under 1 mm on paper.
2. **Longitudinal section (B–B).**
   - **Pin:** the pin cut along its axis: the pellet stack (UO₂ hatch, with pellet boundaries
     drawn as thin lines), the gap, the cladding walls (Zircaloy), and end caps at both ends.
     A gas plenum with a spring symbol sits above the stack.
   - **Flow:** the coolant channel on both sides (water hatch), flow-direction arrows (upward,
     +z), and inlet/outlet labels with T_in from the config. T_out comes from a result if one is
     given; otherwise it is the energy-balance estimate, labelled as such.
   - **Dimensions:** the heated length L, the clad OD, and a section marker A–A pointing to sheet
     1. The axis is shown as a **broken view** (Q2), with the true L in the dimension text.
   - **Visual-only parts** (Q1): the plenum length, the end-cap length and the pellet height are
     named constants, labelled "illustrative" on the sheet.
3. **Subchannel geometry.**
   - **Unit cell:** the square cell of pitch p around one rod, with the flow area A hatched and
     the wetted perimeter P_w drawn as a thick line.
   - **Formula box:** A = p² − π r_co², P_w = 2π r_co and D_h = 4A/P_w, each with its numeric
     value from `geometry.flow_area_m2`, `wetted_perimeter_m` and `hydraulic_diameter_m` (mm²,
     mm, mm).
4. **Assembly lattice plan.**
   - **Grid:** 17 × 17 at pitch p. The 24 guide tubes and the centre instrument tube follow the
     standard 17×17 pattern (Q3), drawn as visual context only.
   - **Simulated rod:** highlighted and called out "simulated rod (this model)". The default
     position is next to the centre; the GUI can choose another fuel position.
   - **Dimensions:** the assembly width 17p and the pitch p. A legend explains fuel rod, guide
     tube, instrument tube and simulated rod.
   - **Note on the sheet:** "Assembly context is visual only — the model is one rod and its
     subchannel."

Every sheet has:
- the title block;
- a drawing number `RT-09-00k`;
- "sheet k of 4";
- revision "A";
- the issue date. The date defaults to today; the gallery and the tests pass a fixed date, so
  the output is reproducible.

### 3.3 Themes

| Theme | Background | Lines | Dimensions | Hatch | Grid |
|---|---|---|---|---|---|
| `BLUEPRINT` | #0B3D91 | white | cyan #7FDBFF | white, alpha 0.6 | fine light grid, 5 mm |
| `PAPER` | white | black | black | black | none |
| `DARK` | #1E1E1E | #E0E0E0 | #56B4E9 | #E0E0E0, alpha 0.6 | none |

The theme is a parameter of every sheet function. No global state is used.

### 3.4 Live flow overlay (longitudinal sheet)

`longitudinal_section_sheet(case, *, result=None, overlay=False, flow_phase=0.0)`:
- **Colour:** with `overlay=True` and a steady `result`, the coolant channel is coloured cell by
  cell by T_b(z). It uses the `inferno` colormap (shared with Phase 08) and has a small colorbar
  in °C.
- **Arrows:** flow arrows are placed along the channel at positions shifted by `flow_phase`
  ∈ [0, 1) of one arrow spacing. The GUI animates by redrawing with an increasing phase; the
  arrow speed it uses comes from the velocity in the result (Phase 11/12).
- **Without a result:** `overlay=True` without a result raises `ValueError` with a clear message.
- **Labels:** the overlay is labelled "coolant temperature (1D model, not CFD)".

### 3.5 Export

`export_sheets(figures, out_dir, *, stem, formats=("pdf", "svg", "png"))` writes:
- `<stem>.pdf`: one multi-page PDF, one page per sheet, in order;
- `<stem>_<k>.svg` per sheet (text kept as text, `svg.fonttype = "none"`, so labels are
  searchable);
- `<stem>_<k>.png` per sheet at 300 dpi (A3 → 4961 × 3508 px).

The software metadata is set to None, so repeated exports are byte-stable where matplotlib
allows it. PDF includes a creation date, so the PDF test checks the page count, not the bytes.

---

## 4. Test plan

| Test | Proves | Pass threshold |
|---|---|---|
| `test_format_mm` | m → mm text with the fixed decimals | exact strings |
| `test_dimension_labels_equal_config` (radial sheet) | the Ø labels equal 2R_f, 2r_ci and 2r_co; the pitch and the gap/clad thickness labels equal the config | exact string match |
| `test_label_follows_config_change` | changing `fuel_radius_m` (and `rod_pitch_m`) changes the labels on the radial, subchannel and lattice sheets | old label gone, new present |
| `test_subchannel_formula_values` | the A, P_w and D_h texts equal the geometry properties | exact formatted strings |
| `test_longitudinal_labels` | L, T_in, and T_out from a result (or "estimated") are present | strings |
| `test_lattice_pattern` | 289 positions: 264 fuel, 24 guide tubes, 1 instrument tube; the simulated rod is highlighted; the pattern is symmetric under 90° rotation | counts / symmetry |
| `test_hatching_per_material` | UO₂, Zircaloy and water have distinct hatches on the right patches | exact |
| `test_title_block_fields` | all mandatory texts, "sheet k of 4", the drawing numbers and the fixed date | strings |
| `test_themes` | figure/axes face colours and line colours per theme; the blueprint grid on, others off | exact colours |
| `test_scale_on_paper` | 1 drawing mm = scale paper mm (axes data-to-inch ratio) | rel. 1e-6 |
| `test_scale_fallback` | a geometry too large for the default scale gets the next standard scale, stated in the title block | exact |
| `test_overlay_*` | the coolant cells' colours map T_b; arrows shift with `flow_phase`; `overlay=True` without a result → `ValueError` | exact / raises |
| `test_section_markers_and_centre_lines` | A–A markers on sheets 1 and 2; centre lines present (dash-dot) | presence |
| `test_no_pyplot_state` | the factories register no pyplot figures | unchanged |
| `test_export_formats` (integration) | the PDF has 4 pages; 4 SVGs contain the dimension text; 4 PNGs at 4961 × 3508 px | exact |
| `test_blueprint_script` (integration) | the gallery script writes the expected files | names exist |

All quality gates per CLAUDE.md. Target ≥ 95 % coverage on the new blueprint modules.

---

## 5. Risks / open questions

- **Q1 — Parts not in the model.** The plenum, spring, end caps and pellet height are not in the
  config (the model has only the heated length). I propose to draw them from named
  "illustrative" constants in `sheets.py`, with an on-sheet note. The alternative is to add
  optional config fields, which changes the schema. OK with constants?
- **Q2 — Longitudinal scale.** L = 3 660 mm against a 9.5 mm diameter is a 385:1 aspect ratio, so
  no single scale fits A3. I propose a **broken view**: the bottom and top ends of the pin are
  drawn at 2:1, with standard break lines in between. The heated-length dimension carries the
  true value 3 660.00 mm, marked "(broken view)". The alternative is a strongly distorted axial
  scale, which is less correct as a drawing. OK?
- **Q3 — 17×17 guide-tube layout.** I'll use the standard Westinghouse-type pattern (24 guide
  tubes and the central instrument tube) as visual context only. The positions are a named
  table in the code, marked "VERIFY (Siyam/Imran)" like the presets. OK?
- **Q4 — "Live" overlay.** I propose a static, redrawable overlay with a `flow_phase` argument;
  the GUI does the animation by redrawing. Real-time animation infrastructure is Phase 11 (flow
  animation). OK?
- **Q5 — Simulated rod position.** I propose a fuel position next to the centre (row 8,
  column 7, counting from 0), with an argument to change it. Guide-tube and instrument
  positions are rejected (`ValueError`).
- **Q6 — Committing output.** The spec puts the sheets in `artifacts/phase-09/` (git-ignored). I
  won't commit them; the user manual (Phase 14) can include selected ones.
- **Q7 — Date in the title block.** It defaults to today; tests and the gallery pass a fixed date
  so the output is reproducible. OK?
- **Risk — SVG/PDF fonts.** I use DejaVu Sans, which ships with matplotlib, so the output is the
  same on Windows and Linux. A true ISO 3098 font is not available without new dependencies.
- **Risk — very small features.** At 10:1 the gap is 0.84 mm on paper. The detail view handles
  this; if a configured gap is even smaller, the label still comes from the config, and the
  detail view's scale is chosen so the gap is at least 2 mm on paper.
