"""The four sheets: labels follow the config, layout, scale, themes, overlay."""

from typing import Any

import matplotlib as mpl
import numpy as np
import pytest
from matplotlib.axes import Axes
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, Patch, Rectangle

from radtherm.config import RadthermCase
from radtherm.domain.results import SteadyResult
from radtherm.utils.units import kelvin_to_celsius, kelvin_to_celsius_array
from radtherm.validation.suite import with_values
from radtherm.visualization.blueprint import (
    BLUEPRINT,
    DARK,
    HATCHES,
    PAPER,
    SIMULATED_ROD_DEFAULT,
    LatticeCell,
    Material,
    all_sheets,
    choose_scale,
    format_mm,
    lattice_pattern,
    lattice_sheet,
    longitudinal_section_sheet,
    radial_section_sheet,
    subchannel_sheet,
)
from radtherm.visualization.blueprint.dimensions import CENTRE_DASHES
from radtherm.visualization.blueprint.sheets import (
    A3_SIZE_MM,
    FLOW_ARROW_SPACING_MM,
    GUIDE_TUBE_POSITIONS,
    INSTRUMENT_TUBE_POSITION,
)
from radtherm.visualization.blueprint.title_block import (
    DRAWN_BY,
    INSTITUTION,
    NOTICE,
    PROGRAM,
)

from .conftest import ISSUED, texts


def _by_gid(fig: Figure, gid: str) -> list[Any]:
    return [a for a in fig.findobj() if a.get_gid() == gid]


def _views(fig: Figure) -> list[Axes]:
    return [ax for ax in fig.axes if (ax.get_gid() or "").startswith(("view:", "detail:"))]


def _arrow_x(arrow: FancyArrowPatch) -> float:
    (xa, _), _ = arrow._posA_posB
    return float(xa)


# --- Dimension labels equal the config -------------------------------------------------------
def test_dimension_labels_equal_config(case: RadthermCase, sheets: list[Figure]) -> None:
    g = case.geometry
    radial = texts(sheets[0])
    for expected in (
        f"Ø{format_mm(2 * g.fuel_radius_m)}",
        f"Ø{format_mm(2 * g.clad_inner_radius_m)}",
        f"Ø{format_mm(2 * g.clad_outer_radius_m)}",
        format_mm(g.rod_pitch_m),
        f"He gap {format_mm(g.gap_thickness_m, 3)}",
        f"clad {format_mm(g.clad_thickness_m, 3)}",
        format_mm(g.gap_thickness_m, 3),  # detail C
        format_mm(g.clad_thickness_m, 3),
    ):
        assert expected in radial, expected
    assert "Ø8.19" in radial and "12.60" in radial and "He gap 0.084" in radial


def test_label_follows_config_change(case: RadthermCase) -> None:
    changed = with_values(
        case, **{"geometry.fuel_radius_m": 0.0040, "geometry.rod_pitch_m": 0.0130}
    )
    old_r, new_r = texts(radial_section_sheet(case)), texts(radial_section_sheet(changed))
    assert "Ø8.19" in old_r and "Ø8.19" not in new_r and "Ø8.00" in new_r
    assert "12.60" in old_r and "12.60" not in new_r and "13.00" in new_r
    assert "He gap 0.180" in new_r
    sub = texts(subchannel_sheet(changed))
    assert "13.00" in sub and "12.60" not in sub
    lat = texts(lattice_sheet(changed))
    assert "221.00" in lat and "13.00" in lat and "214.20" not in lat


def test_subchannel_formula_values(case: RadthermCase, sheets: list[Figure]) -> None:
    g = case.geometry
    found = texts(sheets[2])
    assert f"{g.flow_area_m2 * 1e6:.3f} mm²" in found
    assert f"{format_mm(g.wetted_perimeter_m, 3)} mm" in found
    assert f"{format_mm(g.hydraulic_diameter_m, 3)} mm" in found
    assert "87.878 mm²" in found and "29.845 mm" in found and "11.778 mm" in found
    assert {"A = p² − π r_co²", "P_w = 2π r_co", "D_h = 4A / P_w"} <= set(found)
    assert len(_by_gid(sheets[2], "wetted_perimeter")) == 1


def test_longitudinal_labels(
    case: RadthermCase, steady: SteadyResult, sheets: list[Figure]
) -> None:
    found = texts(sheets[1])
    assert f"L = {format_mm(case.geometry.heated_length_m)} (broken view)" in found
    assert f"Ø{format_mm(2 * case.geometry.clad_outer_radius_m)}" in found
    t_in = kelvin_to_celsius(case.operating.inlet_temperature_K)
    assert f"INLET  T_in = {t_in:.1f} °C" in found
    t_out = kelvin_to_celsius(steady.summary.outlet_temperature_K)
    assert f"OUTLET  T_out = {t_out:.1f} °C" in found
    estimated = texts(longitudinal_section_sheet(case, issued=ISSUED))
    assert any("(estimated, energy balance)" in t for t in estimated)
    assert any("illustrative" in t for t in found)


# --- Lattice ---------------------------------------------------------------------------------
def test_lattice_pattern() -> None:
    pattern = lattice_pattern()
    flat = [cell for row in pattern for cell in row]
    assert len(flat) == 289
    counts = {kind: flat.count(kind) for kind in LatticeCell}
    assert counts[LatticeCell.FUEL] + counts[LatticeCell.SIMULATED] == 264
    assert counts[LatticeCell.SIMULATED] == 1
    assert counts[LatticeCell.GUIDE_TUBE] == 24 and counts[LatticeCell.INSTRUMENT_TUBE] == 1
    r, c = SIMULATED_ROD_DEFAULT
    assert pattern[r][c] is LatticeCell.SIMULATED
    # The tube layout (simulated rod counted as fuel) is symmetric under 90° rotation.
    tubes = np.array(
        [
            [cell in (LatticeCell.GUIDE_TUBE, LatticeCell.INSTRUMENT_TUBE) for cell in row]
            for row in pattern
        ]
    )
    assert np.array_equal(tubes, np.rot90(tubes))
    assert np.array_equal(tubes, tubes.T)
    assert len(set(GUIDE_TUBE_POSITIONS)) == 24


@pytest.mark.parametrize("position", [GUIDE_TUBE_POSITIONS[0], INSTRUMENT_TUBE_POSITION, (17, 0)])
def test_simulated_rod_rejected(position: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match="simulated rod"):
        lattice_pattern(position)


def test_lattice_sheet_symbols(sheets: list[Figure], case: RadthermCase) -> None:
    view = _views(sheets[3])[0]
    gids = [p.get_gid() for p in view.patches]
    assert gids.count("lattice:fuel") == 263
    assert gids.count("lattice:simulated") == 1
    assert gids.count("lattice:guide") == 24 and gids.count("lattice:instrument") == 1
    assert "simulated rod (this model)" in texts(sheets[3])
    moved = lattice_sheet(case, simulated_rod=(0, 0))
    sim = [p for p in _views(moved)[0].patches if p.get_gid() == "lattice:simulated"]
    assert sim[0].center[0] < 0 and sim[0].center[1] > 0  # top left


# --- Drawing conventions ---------------------------------------------------------------------
def test_hatching_per_material(sheets: list[Figure]) -> None:
    for fig, materials in (
        (sheets[0], (Material.UO2, Material.ZIRCALOY, Material.WATER, Material.GAS)),
        (sheets[1], (Material.UO2, Material.ZIRCALOY, Material.WATER, Material.GAS)),
        (sheets[2], (Material.WATER,)),
    ):
        for material in materials:
            patches = [
                p
                for v in _views(fig)
                for p in v.patches
                if p.get_gid() == f"material:{material.name}"
            ]
            assert patches, material
            assert all((p.get_hatch() or "") == HATCHES[material] for p in patches)


def test_title_block_on_every_sheet(sheets: list[Figure]) -> None:
    for k, fig in enumerate(sheets, start=1):
        found = texts(fig)
        for expected in (
            PROGRAM,
            INSTITUTION,
            DRAWN_BY,
            NOTICE,
            f"Sheet {k} of 4",
            f"RT-09-00{k}",
            "Issued: 2026-12-07",
            "Revision: A",
        ):
            assert expected in found, (k, expected)
    assert "Scale: 10:1" in texts(sheets[0]) and "Scale: 2:1" in texts(sheets[1])
    assert "Scale: 10:1" in texts(sheets[2])
    assert "Scale: 1:2" in texts(sheets[3])  # 17p = 214.2 mm does not fit at 1:1


def test_section_markers_and_centre_lines(sheets: list[Figure]) -> None:
    letters = {
        fig_k: [t.get_text() for t in _by_gid(sheets[fig_k], "section_marker_text")]
        for fig_k in (0, 1)
    }
    assert letters[0] == ["B", "B"] and letters[1] == ["A", "A"]
    assert "SECTION A–A   (10:1)" in texts(sheets[0])
    assert "SECTION B–B   (2:1)" in texts(sheets[1])
    for fig in sheets:
        lines = [ln for ln in _by_gid(fig, "centre_line") if isinstance(ln, Line2D)]
        assert lines
        assert all(ln._unscaled_dash_pattern[1] == CENTRE_DASHES for ln in lines)
    assert _by_gid(sheets[1], "break_line")


def test_detail_view_scale(sheets: list[Figure], case: RadthermCase) -> None:
    details = [ax for ax in sheets[0].axes if (ax.get_gid() or "").startswith("detail:")]
    assert [ax.get_gid() for ax in details] == ["detail:50:1"]
    assert "DETAIL C   (50:1)" in texts(sheets[0])
    assert case.geometry.gap_thickness_m * 1000.0 * 50.0 >= 2.0


@pytest.mark.parametrize("sheet_index", [0, 1, 2, 3])
def test_scale_on_paper(sheets: list[Figure], sheet_index: int) -> None:
    fig = sheets[sheet_index]
    width_mm, height_mm = A3_SIZE_MM
    for ax in _views(fig):
        scale_label = (ax.get_gid() or "").split(":", 1)[1]
        left, right = (float(v) for v in scale_label.split(":"))
        scale = left / right
        box = ax.get_position()
        paper_w = box.width * width_mm
        paper_h = box.height * height_mm
        x0, x1 = ax.get_xlim()
        y0, y1 = ax.get_ylim()
        assert paper_w / (x1 - x0) == pytest.approx(scale, rel=1e-6)
        assert paper_h / (y1 - y0) == pytest.approx(scale, rel=1e-6)
    w_in, h_in = fig.get_size_inches()
    assert (w_in * 25.4, h_in * 25.4) == pytest.approx(A3_SIZE_MM)


def test_choose_scale() -> None:
    assert choose_scale(20.0, 20.0, preferred=10.0, area_mm=(390.0, 211.0)) == 10.0
    assert choose_scale(30.0, 30.0, preferred=10.0, area_mm=(390.0, 211.0)) == 5.0
    assert choose_scale(254.0, 254.0, preferred=1.0, area_mm=(240.0, 211.0)) == 0.5
    with pytest.raises(ValueError, match="does not fit"):
        choose_scale(5000.0, 5000.0, preferred=1.0, area_mm=(390.0, 211.0))


def test_scale_fallback(case: RadthermCase) -> None:
    large = with_values(case, **{"geometry.rod_pitch_m": 0.025})
    fig = radial_section_sheet(large, issued=ISSUED)
    assert "Scale: 5:1" in texts(fig)
    assert "SECTION A–A   (5:1)" in texts(fig)
    assert "25.00" in texts(fig)


# --- Themes ----------------------------------------------------------------------------------
@pytest.mark.parametrize("theme", [BLUEPRINT, PAPER, DARK])
def test_themes(case: RadthermCase, theme: Any) -> None:
    fig = radial_section_sheet(case, theme=theme, issued=ISSUED)
    assert fig.get_facecolor() == pytest.approx(to_rgba(theme.background))
    border = _by_gid(fig, "border")[0]
    assert border.get_edgecolor() == pytest.approx(to_rgba(theme.line))
    assert bool(_by_gid(fig, "grid")) is theme.grid
    dims = [t for t in _by_gid(fig, "dimension_text")]
    assert dims and all(
        to_rgba(t.get_color()) == pytest.approx(to_rgba(theme.dimension)) for t in dims
    )
    fills = [p for p in _by_gid(fig, "material:UO2") if isinstance(p, Patch)]
    assert all(p.get_facecolor() == pytest.approx(to_rgba(theme.background)) for p in fills)
    assert fills[0]._hatch_color == pytest.approx(to_rgba(theme.hatch, theme.hatch_alpha))


# --- Overlay ---------------------------------------------------------------------------------
def test_overlay_colours_map_bulk_temperature(case: RadthermCase, steady: SteadyResult) -> None:
    fig = longitudinal_section_sheet(case, result=steady, overlay=True, issued=ISSUED)
    mesh = _by_gid(fig, "coolant_overlay")
    assert len(mesh) == 1
    expected = kelvin_to_celsius_array(steady.field.T_bulk_K)
    assert np.allclose(np.asarray(mesh[0].get_array()).ravel(), expected)
    cells = [p for p in _by_gid(fig, "coolant_overlay_cell") if isinstance(p, Rectangle)]
    cmap = mpl.colormaps["inferno"]
    inlet = min(cells, key=lambda p: p.get_x())
    outlet = max(cells, key=lambda p: p.get_x())
    assert inlet.get_facecolor() == pytest.approx(cmap(0.0))  # T_in is the minimum
    assert outlet.get_facecolor() == pytest.approx(cmap(1.0))  # T_out is the maximum
    assert "coolant temperature T_b(z) (1D model, not CFD)" in texts(fig)
    assert "T_b (°C)" in texts(fig)
    plain = longitudinal_section_sheet(case, result=steady, issued=ISSUED)
    assert not _by_gid(plain, "coolant_overlay") and not _by_gid(plain, "coolant_overlay_cell")


def test_overlay_arrows_shift_with_phase(case: RadthermCase) -> None:
    def starts(phase: float) -> list[float]:
        fig = longitudinal_section_sheet(case, flow_phase=phase, issued=ISSUED)
        arrows = [a for a in _by_gid(fig, "flow_arrow") if isinstance(a, FancyArrowPatch)]
        assert arrows
        return sorted({round(_arrow_x(a), 9) for a in arrows})

    base, shifted = starts(0.0), starts(0.25)
    assert shifted[0] - base[0] == pytest.approx(0.25 * FLOW_ARROW_SPACING_MM)
    assert all(np.diff(base) >= FLOW_ARROW_SPACING_MM - 1e-9)


def test_overlay_errors(case: RadthermCase) -> None:
    with pytest.raises(ValueError, match="needs a steady result"):
        longitudinal_section_sheet(case, overlay=True)
    for phase in (-0.1, 1.0):
        with pytest.raises(ValueError, match="flow_phase"):
            longitudinal_section_sheet(case, flow_phase=phase)


def test_no_pyplot_state(case: RadthermCase) -> None:
    import matplotlib.pyplot as plt

    before = plt.get_fignums()
    figs = all_sheets(case, theme=PAPER, issued=ISSUED)
    assert len(figs) == 4
    assert plt.get_fignums() == before
