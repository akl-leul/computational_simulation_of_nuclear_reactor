"""Themes, hatching, dimensions and title block primitives."""

from datetime import date

import pytest
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from radtherm.visualization.blueprint import (
    BLUEPRINT,
    DARK,
    HATCHES,
    PAPER,
    THEMES,
    Material,
    TitleBlockInfo,
    format_mm,
    scale_text,
)
from radtherm.visualization.blueprint.dimensions import (
    break_lines,
    diameter_dimension,
    linear_dimension,
    radial_dimension,
    scale_bar,
)
from radtherm.visualization.blueprint.hatching import hatched_patch
from radtherm.visualization.blueprint.themes import get_theme
from radtherm.visualization.blueprint.title_block import (
    DEPARTMENT,
    DRAWN_BY,
    INSTITUTION,
    NOTICE,
    PROGRAM,
    draw_title_block,
)

from .conftest import texts


def test_format_mm() -> None:
    assert format_mm(0.0126) == "12.60"
    assert format_mm(2 * 0.004096) == "8.19"
    assert format_mm(8.4e-5, 3) == "0.084"
    assert format_mm(5.7e-4, 3) == "0.570"
    assert format_mm(3.66) == "3660.00"


def test_scale_text() -> None:
    assert scale_text(10.0) == "10:1"
    assert scale_text(1.0) == "1:1"
    assert scale_text(0.5) == "1:2"
    assert scale_text(0.2) == "1:5"
    with pytest.raises(ValueError, match="positive"):
        scale_text(0.0)


def test_theme_registry() -> None:
    assert set(THEMES) == {"blueprint", "paper", "dark"}
    assert get_theme("paper") is PAPER
    assert BLUEPRINT.background == "#0B3D91" and BLUEPRINT.dimension == "#7FDBFF"
    assert DARK.background == "#1E1E1E" and DARK.dimension == "#56B4E9"
    assert BLUEPRINT.grid and not PAPER.grid and not DARK.grid
    with pytest.raises(ValueError, match="unknown theme"):
        get_theme("sepia")


def test_hatches_distinct() -> None:
    solid = [HATCHES[m] for m in (Material.UO2, Material.ZIRCALOY, Material.WATER)]
    assert len(set(solid)) == 3 and all(solid)
    assert HATCHES[Material.GAS] == ""


def test_hatched_patch_layers() -> None:
    fig = Figure()
    ax = fig.add_subplot()
    fill = hatched_patch(ax, lambda: Rectangle((0, 0), 1, 1), Material.UO2, PAPER)
    assert fill.get_gid() == "material:UO2"
    assert fill.get_hatch() == HATCHES[Material.UO2]
    assert len(ax.patches) == 2  # fill + outline
    hatched_patch(ax, lambda: Rectangle((0, 0), 1, 1), Material.WATER, PAPER, outline=False)
    assert len(ax.patches) == 3


def test_dimension_primitives_return_labels() -> None:
    fig = Figure()
    ax = fig.add_subplot()
    assert linear_dimension(ax, (0, 0), (1, 0), 0.2, "1.00", PAPER).get_text() == "1.00"
    above = linear_dimension(ax, (0, 0), (0, 1), -0.2, "0.084", PAPER, text_above=True)
    assert above.get_text() == "0.084"
    assert diameter_dimension(ax, (0, 0), 1.0, 30.0, "2.00", PAPER).get_text() == "Ø2.00"
    assert radial_dimension(ax, (0, 0), 1.0, 120.0, "1.00", PAPER).get_text() == "R1.00"
    assert scale_bar(ax, (0, 0), 5.0, PAPER, scale=2.0).get_text() == "5 mm"
    assert break_lines(ax, (0, 0), (0, 1), PAPER, amplitude=0.1).get_gid() == "break_line"
    with pytest.raises(ValueError, match="differ"):
        linear_dimension(ax, (0, 0), (0, 0), 0.2, "x", PAPER)


def test_title_block_fields() -> None:
    info = TitleBlockInfo(
        title="T",
        drawing_number="RT-09-003",
        sheet=3,
        sheets=4,
        scale=0.5,
        issued=date(2026, 12, 7),
        case_name="demo",
    )
    fig = Figure()
    ax = fig.add_axes((0, 0, 1, 1))
    draw_title_block(ax, info, PAPER)
    found = texts(fig)
    for expected in (
        PROGRAM,
        INSTITUTION,
        DEPARTMENT,
        DRAWN_BY,
        NOTICE,
        "Sheet 3 of 4",
        "RT-09-003",
        "Issued: 2026-12-07",
        "Scale: 1:2",
        "Revision: A",
        "Units: mm",
        "Case: demo",
    ):
        assert expected in found
    assert NOTICE == "EDUCATIONAL — NOT FOR CONSTRUCTION"
    with pytest.raises(ValueError, match="sheet 5"):
        TitleBlockInfo(
            title="T", drawing_number="x", sheet=5, sheets=4, scale=1.0, issued=date(2026, 12, 7)
        )
