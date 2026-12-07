"""The four blueprint sheets, generated live from a case (master prompt §4B.2).

Every sheet is an A3 landscape :class:`~matplotlib.figure.Figure` (420 × 297 mm). A full-page
*paper* axes holds the border, the optional drafting grid, the title block, legends and notes
in paper millimetres. Each view is a separate *drawing* axes whose data units are millimetres
of the real part, placed so that 1 real mm is ``scale`` paper mm: a printed sheet is at the
stated scale.

Sheets:
    1. Radial cross-section A–A of the rod in its square cell, with detail C of the gap.
    2. Longitudinal section B–B as a broken view, with the optional live coolant overlay.
    3. Subchannel unit cell with the flow-area, wetted-perimeter and hydraulic-diameter box.
    4. 17×17 assembly lattice plan (visual context only) with the simulated rod.

Every dimension label is ``format_mm(config value)``, so it follows the config. Parts that
are not model inputs (end caps, plenum, spring, pellet height, guide tubes) are drawn from the
named ``ILLUSTRATIVE_*`` constants and are labelled as illustrative on the sheet.

Owner: Siyam S. Buzuneh (drawings, export) · Geleta S. Jarso (radial / pellet stack) ·
Imran N. Abajebal (subchannel, overlay) · Leul A. Kassahun (sheet API).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Annulus, Circle, FancyArrowPatch, Patch, Rectangle

from radtherm.config import RadthermCase
from radtherm.domain.results import SteadyResult
from radtherm.utils.units import kelvin_to_celsius, kelvin_to_celsius_array
from radtherm.visualization.blueprint.dimensions import (
    MM_PER_M,
    break_lines,
    centre_line,
    diameter_dimension,
    format_mm,
    leader_callout,
    linear_dimension,
    scale_bar,
    section_marker,
)
from radtherm.visualization.blueprint.hatching import Material, hatched_patch
from radtherm.visualization.blueprint.themes import BLUEPRINT, BlueprintTheme
from radtherm.visualization.blueprint.title_block import (
    TitleBlockInfo,
    draw_title_block,
    scale_text,
)
from radtherm.visualization.style import COLORMAP

__all__ = [
    "A3_SIZE_MM",
    "DETAIL_SCALES",
    "EXPORT_DPI",
    "FLOW_ARROW_SPACING_MM",
    "GUIDE_TUBE_POSITIONS",
    "INSTRUMENT_TUBE_POSITION",
    "LATTICE_SIZE",
    "SHEET_COUNT",
    "SIMULATED_ROD_DEFAULT",
    "STANDARD_SCALES",
    "LatticeCell",
    "all_sheets",
    "choose_scale",
    "export_sheets",
    "lattice_pattern",
    "lattice_sheet",
    "longitudinal_section_sheet",
    "radial_section_sheet",
    "subchannel_sheet",
]

# --- Sheet format -------------------------------------------------------------------------
A3_SIZE_MM = (420.0, 297.0)
MM_PER_INCH = 25.4
SCREEN_DPI = 100
EXPORT_DPI = 300
BORDER_MM = 10.0
DRAWING_AREA_MM = (15.0, 71.0, 405.0, 282.0)
"""x0, y0, x1, y1 of the drawing area on paper (above the title block)."""
NOTES_ORIGIN_MM = (15.0, 60.0)
"""Top-left of the legend / notes area, left of the title block."""
NOTES_BESIDE_LEGEND_X = 95.0
"""Paper x of the notes on sheets that also have a material legend."""
GRID_LW = 0.25
BORDER_LW = 1.4
OUTLINE_LW = 0.9
CAPTION_FONT_PT = 11.0
NOTE_FONT_PT = 7.5
LABEL_FONT_PT = 8.5
SHEET_COUNT = 4
STANDARD_SCALES: tuple[float, ...] = (10.0, 5.0, 2.0, 1.0, 0.5, 0.2)
"""ISO 5455 scales tried in order, from the sheet's default scale downwards."""
DETAIL_SCALES: tuple[float, ...] = (20.0, 50.0, 100.0, 200.0, 500.0)
DETAIL_SCALE_FACTOR = 5.0
"""A detail view is drawn at least this many times the sheet scale."""
MIN_GAP_ON_PAPER_MM = 2.0
"""The detail scale is chosen so the gap is at least this wide on paper (if it fits)."""

# --- Default scales ------------------------------------------------------------------------
RADIAL_SCALE = 10.0
LONGITUDINAL_SCALE = 2.0
SUBCHANNEL_SCALE = 10.0
LATTICE_SCALE = 1.0

# --- Illustrative parts (not model inputs; Q1) ----------------------------------------------
ILLUSTRATIVE_PELLET_HEIGHT_M = 0.0098
ILLUSTRATIVE_END_CAP_LENGTH_M = 0.012
ILLUSTRATIVE_PLENUM_LENGTH_M = 0.175
ILLUSTRATIVE_GUIDE_TUBE_OD_M = 0.01224
GUIDE_TUBE_MAX_PITCH_FRACTION = 0.95
"""The guide tube is drawn no wider than this fraction of the pitch."""
PELLETS_SHOWN_BOTTOM = 3
PELLETS_SHOWN_TOP = 2
PLENUM_SHOWN_START_M = 0.040
PLENUM_SHOWN_END_M = 0.012
BREAK_GAP_MM = 10.0
COOLANT_MARGIN_MM = 6.0
SPRING_COILS = 8
FLOW_ARROW_SPACING_MM = 12.0
"""Spacing of the flow arrows along the drawn coolant channel (real mm)."""
FLOW_ARROW_LENGTH_FRACTION = 0.5
STRIP_RECT_MM = (30.0, 92.0, 370.0, 8.0)
"""x, y, width, height of the full-length T_b(z) strip on paper (overlay only)."""
COLORBAR_RECT_MM = (30.0, 75.0, 160.0, 3.5)

# --- 17×17 lattice (Q3: standard Westinghouse-type pattern, VERIFY (Siyam/Imran)) -----------
LATTICE_SIZE = 17
GUIDE_TUBE_POSITIONS: tuple[tuple[int, int], ...] = (
    (2, 5), (2, 8), (2, 11),
    (3, 3), (3, 13),
    (5, 2), (5, 5), (5, 8), (5, 11), (5, 14),
    (8, 2), (8, 5), (8, 11), (8, 14),
    (11, 2), (11, 5), (11, 8), (11, 11), (11, 14),
    (13, 3), (13, 13),
    (14, 5), (14, 8), (14, 11),
)  # fmt: skip
"""(row, column) of the 24 guide tubes, counted from 0 at the top left."""
INSTRUMENT_TUBE_POSITION = (8, 8)
SIMULATED_ROD_DEFAULT = (8, 7)
"""Q5: a fuel position next to the centre."""


class LatticeCell(StrEnum):
    """Content of one lattice position."""

    FUEL = "fuel rod"
    GUIDE_TUBE = "guide tube"
    INSTRUMENT_TUBE = "instrument tube"
    SIMULATED = "simulated rod (this model)"


def lattice_pattern(
    simulated_rod: tuple[int, int] = SIMULATED_ROD_DEFAULT,
) -> tuple[tuple[LatticeCell, ...], ...]:
    """The 17×17 pattern, rows from the top.

    Raises:
        ValueError: If ``simulated_rod`` is off the lattice or not a fuel position.
    """
    row, col = simulated_rod
    if not (0 <= row < LATTICE_SIZE and 0 <= col < LATTICE_SIZE):
        raise ValueError(f"simulated rod {simulated_rod} is outside the 17×17 lattice")
    if simulated_rod in GUIDE_TUBE_POSITIONS or simulated_rod == INSTRUMENT_TUBE_POSITION:
        raise ValueError(
            f"simulated rod {simulated_rod} is a guide-tube or instrument-tube position; "
            "choose a fuel position"
        )
    guides = set(GUIDE_TUBE_POSITIONS)

    def cell(r: int, c: int) -> LatticeCell:
        if (r, c) == simulated_rod:
            return LatticeCell.SIMULATED
        if (r, c) == INSTRUMENT_TUBE_POSITION:
            return LatticeCell.INSTRUMENT_TUBE
        if (r, c) in guides:
            return LatticeCell.GUIDE_TUBE
        return LatticeCell.FUEL

    return tuple(tuple(cell(r, c) for c in range(LATTICE_SIZE)) for r in range(LATTICE_SIZE))


def choose_scale(
    width_mm: float,
    height_mm: float,
    *,
    preferred: float,
    area_mm: tuple[float, float],
    scales: Sequence[float] = STANDARD_SCALES,
) -> float:
    """Largest standard scale ≤ ``preferred`` at which the view fits ``area_mm``.

    Raises:
        ValueError: If the view does not fit even at the smallest scale.
    """
    for scale in scales:
        if scale > preferred:
            continue
        if width_mm * scale <= area_mm[0] and height_mm * scale <= area_mm[1]:
            return scale
    raise ValueError(
        f"a {width_mm:.1f} × {height_mm:.1f} mm view does not fit {area_mm} mm at any scale"
    )


# --- Sheet scaffolding ----------------------------------------------------------------------
@dataclass(frozen=True)
class _Extent:
    """Real-part extent of a view (mm)."""

    x0: float
    x1: float
    y0: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0


class _Sheet:
    """A3 figure with the paper axes, border, grid and title block."""

    def __init__(self, theme: BlueprintTheme) -> None:
        self.theme = theme
        width, height = A3_SIZE_MM
        self.fig = Figure(
            figsize=(width / MM_PER_INCH, height / MM_PER_INCH),
            dpi=SCREEN_DPI,
            facecolor=theme.background,
        )
        paper = self.fig.add_axes((0.0, 0.0, 1.0, 1.0))
        paper.set_xlim(0.0, width)
        paper.set_ylim(0.0, height)
        paper.set_axis_off()
        paper.set_gid("paper")
        self.paper = paper
        if theme.grid:
            self._grid()
        border = Rectangle(
            (BORDER_MM, BORDER_MM),
            width - 2.0 * BORDER_MM,
            height - 2.0 * BORDER_MM,
            facecolor="none",
            edgecolor=theme.line,
            linewidth=BORDER_LW,
            zorder=3,
        )
        border.set_gid("border")
        paper.add_patch(border)

    def _grid(self) -> None:
        width, height = A3_SIZE_MM
        step = self.theme.grid_spacing_mm
        xs = np.arange(BORDER_MM, width - BORDER_MM + 1e-9, step)
        ys = np.arange(BORDER_MM, height - BORDER_MM + 1e-9, step)
        for x in xs:
            line = Line2D(
                [x, x],
                [BORDER_MM, height - BORDER_MM],
                color=self.theme.grid_color,
                linewidth=GRID_LW,
                zorder=0,
            )
            line.set_gid("grid")
            self.paper.add_line(line)
        for y in ys:
            line = Line2D(
                [BORDER_MM, width - BORDER_MM],
                [y, y],
                color=self.theme.grid_color,
                linewidth=GRID_LW,
                zorder=0,
            )
            line.set_gid("grid")
            self.paper.add_line(line)

    def view(self, extent: _Extent, scale: float, centre_mm: tuple[float, float]) -> Axes:
        """Drawing axes showing ``extent`` (real mm) at ``scale``, centred at ``centre_mm``."""
        width, height = A3_SIZE_MM
        w = extent.width * scale
        h = extent.height * scale
        rect = (
            (centre_mm[0] - w / 2.0) / width,
            (centre_mm[1] - h / 2.0) / height,
            w / width,
            h / height,
        )
        ax = self.fig.add_axes(rect)
        ax.set_xlim(extent.x0, extent.x1)
        ax.set_ylim(extent.y0, extent.y1)
        ax.set_aspect("auto")
        ax.set_axis_off()
        ax.set_gid(f"view:{scale_text(scale)}")
        return ax

    def text(
        self,
        x: float,
        y: float,
        text: str,
        *,
        size: float = NOTE_FONT_PT,
        ha: str = "left",
        va: str = "center",
        weight: str = "normal",
        color: str | None = None,
        gid: str = "note",
    ) -> None:
        artist = self.paper.text(
            x,
            y,
            text,
            fontsize=size,
            ha=ha,
            va=va,
            fontweight=weight,
            color=self.theme.line if color is None else color,
            zorder=5,
        )
        artist.set_gid(gid)

    def caption(self, x: float, y: float, text: str) -> None:
        self.text(x, y, text, size=CAPTION_FONT_PT, ha="center", weight="bold", gid="caption")

    def notes(self, lines: Sequence[str], *, x: float = NOTES_ORIGIN_MM[0]) -> None:
        """Note lines from the top of the notes area, starting at paper ``x``."""
        start_y = NOTES_ORIGIN_MM[1]
        for k, line in enumerate(lines):
            self.text(x, start_y - 4.0 * k, line)

    def material_legend(self, materials: Sequence[Material]) -> float:
        """Hatch swatches with labels; return the y below the legend."""
        x, y = NOTES_ORIGIN_MM
        self.text(x, y, "MATERIALS", size=LABEL_FONT_PT, weight="bold")
        for k, material in enumerate(materials):
            yk = y - 7.0 - 7.0 * k

            def make(yk: float = yk) -> Patch:
                return Rectangle((x, yk - 2.5), 10.0, 5.0)

            hatched_patch(self.paper, make, material, self.theme, zorder=4)
            note = " (blank)" if material is Material.GAS else ""
            self.text(
                x + 13.0, yk, f"{material.value}{note}", size=LABEL_FONT_PT, gid="legend_text"
            )
        return y - 7.0 - 7.0 * len(materials)

    def title_block(self, info: TitleBlockInfo) -> None:
        draw_title_block(self.paper, info, self.theme)


def _rect(x: float, y: float, width: float, height: float) -> Callable[[], Patch]:
    """Factory of an axis-aligned rectangle (for :func:`hatched_patch`)."""

    def make() -> Patch:
        return Rectangle((x, y), width, height)

    return make


def _issued(issued: date | None) -> date:
    return date.today() if issued is None else issued


def _info(
    case: RadthermCase, k: int, title: str, scale: float, issued: date | None
) -> TitleBlockInfo:
    return TitleBlockInfo(
        title=title,
        drawing_number=f"RT-09-{k:03d}",
        sheet=k,
        sheets=SHEET_COUNT,
        scale=scale,
        issued=_issued(issued),
        case_name=case.metadata.name,
    )


def _area() -> tuple[float, float]:
    x0, y0, x1, y1 = DRAWING_AREA_MM
    return (x1 - x0, y1 - y0)


def _celsius_label(temp_K: float) -> str:
    return f"{kelvin_to_celsius(temp_K):.1f} °C"


# --- Sheet 1: radial section A–A -------------------------------------------------------------
RADIAL_MARGIN_PITCH = 0.25
"""Space around the cell for dimensions, as a fraction of the pitch."""
RADIAL_VIEW_WIDTH_MM = 225.0
"""Paper width reserved for the main radial view; detail C uses the rest."""
DETAIL_AREA_MM = (150.0, 150.0)
DETAIL_CENTRE_MM = (322.0, 190.0)


def _rod_section(ax: Axes, case: RadthermCase, theme: BlueprintTheme, *, cell: bool) -> None:
    g = case.geometry
    rf, rci, rco = (
        g.fuel_radius_m * MM_PER_M,
        g.clad_inner_radius_m * MM_PER_M,
        g.clad_outer_radius_m * MM_PER_M,
    )
    if cell:
        half = g.rod_pitch_m * MM_PER_M / 2.0
        hatched_patch(
            ax,
            lambda: Rectangle((-half, -half), 2 * half, 2 * half),
            Material.WATER,
            theme,
            zorder=1,
        )
    hatched_patch(
        ax, lambda: Annulus((0.0, 0.0), rco, rco - rci), Material.ZIRCALOY, theme, zorder=2
    )
    hatched_patch(ax, lambda: Annulus((0.0, 0.0), rci, rci - rf), Material.GAS, theme, zorder=2)
    hatched_patch(ax, lambda: Circle((0.0, 0.0), rf), Material.UO2, theme, zorder=3)


def _detail_scale(gap_mm: float, window_mm: float, sheet_scale: float) -> float:
    candidates = [s for s in DETAIL_SCALES if s >= DETAIL_SCALE_FACTOR * sheet_scale]
    fitting = [s for s in candidates if window_mm * s <= min(DETAIL_AREA_MM)]
    if not fitting:
        return candidates[0] if candidates else DETAIL_SCALES[-1]
    for s in fitting:
        if gap_mm * s >= MIN_GAP_ON_PAPER_MM:
            return s
    return fitting[-1]


def radial_section_sheet(
    case: RadthermCase,
    *,
    theme: BlueprintTheme = BLUEPRINT,
    issued: date | None = None,
) -> Figure:
    """Sheet 1: radial cross-section A–A of the rod in its square cell, with detail C."""
    g = case.geometry
    rf = g.fuel_radius_m * MM_PER_M
    rci = g.clad_inner_radius_m * MM_PER_M
    rco = g.clad_outer_radius_m * MM_PER_M
    p = g.rod_pitch_m * MM_PER_M
    half = p / 2.0
    margin = RADIAL_MARGIN_PITCH * p
    extent = _Extent(-half - margin, half + margin, -half - margin, half + margin)
    _, area_h = _area()
    scale = choose_scale(
        extent.width, extent.height, preferred=RADIAL_SCALE, area_mm=(RADIAL_VIEW_WIDTH_MM, area_h)
    )
    sheet = _Sheet(theme)
    x0, y0, _, y1 = DRAWING_AREA_MM
    centre = (x0 + RADIAL_VIEW_WIDTH_MM / 2.0, (y0 + y1) / 2.0 + 3.0)
    ax = sheet.view(extent, scale, centre)
    _rod_section(ax, case, theme, cell=True)

    reach = half + 0.4 * margin
    centre_line(ax, (-reach, 0.0), (reach, 0.0), theme)
    centre_line(ax, (0.0, -reach), (0.0, reach), theme)
    leader = 0.55 * margin

    def to_edge(angle: float, radius: float) -> float:
        c = max(abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle))))
        return half / c - radius + leader

    diameter_dimension(
        ax, (0.0, 0.0), rf, 35.0, format_mm(2 * g.fuel_radius_m), theme, leader=to_edge(35.0, rf)
    )
    diameter_dimension(
        ax,
        (0.0, 0.0),
        rci,
        145.0,
        format_mm(2 * g.clad_inner_radius_m),
        theme,
        leader=to_edge(145.0, rci),
    )
    diameter_dimension(
        ax,
        (0.0, 0.0),
        rco,
        -100.0,
        format_mm(2 * g.clad_outer_radius_m),
        theme,
        leader=to_edge(-100.0, rco),
    )
    linear_dimension(
        ax, (-half, half), (half, half), 0.45 * margin, format_mm(g.rod_pitch_m), theme
    )
    gap_angle = math.radians(62.0)
    clad_angle = math.radians(75.0)
    r_gap = (rf + rci) / 2.0
    r_clad = (rci + rco) / 2.0
    leader_callout(
        ax,
        (r_gap * math.cos(gap_angle), r_gap * math.sin(gap_angle)),
        (half + 0.3 * margin, half - 0.15 * p),
        f"He gap {format_mm(g.gap_thickness_m, 3)}",
        theme,
    )
    leader_callout(
        ax,
        (r_clad * math.cos(clad_angle), r_clad * math.sin(clad_angle)),
        (half + 0.3 * margin, half - 0.02 * p),
        f"clad {format_mm(g.clad_thickness_m, 3)}",
        theme,
    )
    section_marker(
        ax,
        (0.0, -half - 0.55 * margin),
        (0.0, half + 0.25 * margin),
        "B",
        theme,
        view_angle_deg=180.0,
        stroke=0.3 * margin,
    )

    # Detail C: the gap at a larger scale.
    pad = 0.5 * (rco - rf)
    window = (rco - rf) + 2.0 * pad
    detail_scale = _detail_scale(rci - rf, window, scale)
    marker = Circle(
        ((rf + rco) / 2.0, 0.0),
        window / 2.0,
        facecolor="none",
        edgecolor=theme.dimension,
        linewidth=0.8,
        linestyle="--",
        zorder=6,
    )
    marker.set_gid("detail_marker")
    ax.add_patch(marker)
    ax.text(
        (rf + rco) / 2.0 + 0.5 * window,
        -0.5 * window,
        "C",
        color=theme.dimension,
        fontsize=CAPTION_FONT_PT,
        ha="left",
        va="top",
        zorder=6,
    ).set_gid("detail_marker")
    detail_extent = _Extent(rf - pad, rco + pad, -window / 2.0, window / 2.0)
    dax = sheet.view(detail_extent, detail_scale, DETAIL_CENTRE_MM)
    dax.set_gid(f"detail:{scale_text(detail_scale)}")
    _rod_section(dax, case, theme, cell=False)
    hatched_patch(
        dax,
        lambda: Rectangle((rco, detail_extent.y0), detail_extent.x1 - rco, window),
        Material.WATER,
        theme,
        outline=False,
        zorder=0.5,
    )
    frame = Rectangle(
        (0.0, 0.0),
        1.0,
        1.0,
        transform=dax.transAxes,
        facecolor="none",
        edgecolor=theme.line,
        linewidth=OUTLINE_LW,
        zorder=7,
        clip_on=False,
    )
    dax.add_patch(frame)
    linear_dimension(
        dax,
        (rf, 0.3 * window),
        (rci, 0.3 * window),
        0.12 * window,
        format_mm(g.gap_thickness_m, 3),
        theme,
        text_above=True,
    )
    linear_dimension(
        dax,
        (rci, -0.3 * window),
        (rco, -0.3 * window),
        -0.12 * window,
        format_mm(g.clad_thickness_m, 3),
        theme,
        text_above=True,
    )
    for label, x in (
        ("UO₂", rf - 0.5 * pad),
        ("Zircaloy", (rci + rco) / 2.0),
        ("water", rco + 0.5 * pad),
    ):
        dax.text(
            x,
            0.0,
            label,
            rotation=90.0,
            ha="center",
            va="center",
            color=theme.line,
            fontsize=LABEL_FONT_PT,
            zorder=6,
            bbox={"facecolor": theme.background, "edgecolor": "none", "pad": 1.0},
        )

    view_bottom = centre[1] - extent.height * scale / 2.0
    sheet.caption(centre[0], view_bottom - 4.0, f"SECTION A–A   ({scale_text(scale)})")
    detail_bottom = DETAIL_CENTRE_MM[1] - window * detail_scale / 2.0
    sheet.caption(
        DETAIL_CENTRE_MM[0], detail_bottom - 6.0, f"DETAIL C   ({scale_text(detail_scale)})"
    )
    scale_bar(
        sheet.paper,
        (DETAIL_CENTRE_MM[0] - 25.0, detail_bottom - 22.0),
        5.0,
        theme,
        scale=scale,
        height=1.5,
    )
    sheet.text(
        DETAIL_CENTRE_MM[0] - 25.0,
        detail_bottom - 15.0,
        f"scale bar at {scale_text(scale)}",
        size=NOTE_FONT_PT,
    )
    sheet.material_legend((Material.UO2, Material.GAS, Material.ZIRCALOY, Material.WATER))
    sheet.notes(
        (
            "Dimensions in mm. Cell boundary = square subchannel of pitch p.",
            "Section B–B is the longitudinal section (sheet 2).",
        ),
        x=NOTES_BESIDE_LEGEND_X,
    )
    sheet.title_block(_info(case, 1, "FUEL ROD — SECTION A–A", scale, issued))
    return sheet.fig


# --- Sheet 2: longitudinal section B–B -------------------------------------------------------
@dataclass(frozen=True)
class _Segment:
    """A drawn piece of the broken view: drawing x-range and the real z-range it shows (mm)."""

    x0: float
    x1: float
    z0: float
    z1: float
    kind: str


def _longitudinal_layout(length_mm: float) -> tuple[list[_Segment], list[float]]:
    """Segments of the broken view and the x positions of the break gaps (gap start)."""
    h = ILLUSTRATIVE_PELLET_HEIGHT_M * MM_PER_M
    cap = ILLUSTRATIVE_END_CAP_LENGTH_M * MM_PER_M
    plenum = ILLUSTRATIVE_PLENUM_LENGTH_M * MM_PER_M
    shown_start = PLENUM_SHOWN_START_M * MM_PER_M
    shown_end = PLENUM_SHOWN_END_M * MM_PER_M
    bottom = min(PELLETS_SHOWN_BOTTOM * h, length_mm / 2.0)
    top = min(PELLETS_SHOWN_TOP * h, length_mm / 2.0)
    segs: list[_Segment] = []
    x = 0.0

    def add(width: float, z0: float, kind: str) -> None:
        nonlocal x
        segs.append(_Segment(x, x + width, z0, z0 + width, kind))
        x += width

    add(COOLANT_MARGIN_MM, -cap - COOLANT_MARGIN_MM, "inlet")
    add(cap, -cap, "end_cap")
    add(bottom, 0.0, "stack")
    breaks = [x]
    x += BREAK_GAP_MM
    add(top, length_mm - top, "stack")
    add(min(shown_start, plenum), length_mm, "plenum")
    if plenum > shown_start + shown_end:
        breaks.append(x)
        x += BREAK_GAP_MM
        add(shown_end, length_mm + plenum - shown_end, "plenum")
    else:
        add(
            plenum - shown_start, length_mm + shown_start, "plenum"
        ) if plenum > shown_start else None
    add(cap, length_mm + plenum, "end_cap")
    add(COOLANT_MARGIN_MM, length_mm + plenum + cap, "outlet")
    return segs, breaks


def _spring(ax: Axes, x0: float, x1: float, radius: float, theme: BlueprintTheme) -> None:
    n = 2 * SPRING_COILS + 1
    xs = np.linspace(x0, x1, n)
    ys = np.array([0.0 if k in (0, n - 1) else (radius if k % 2 else -radius) for k in range(n)])
    line = Line2D(xs, ys, color=theme.line, linewidth=0.9, zorder=4)
    line.set_gid("spring")
    ax.add_line(line)


def _coolant_temperature_at(result: SteadyResult, z_m: float) -> float:
    """Bulk temperature of the cell containing ``z_m`` (faces values beyond the ends) (K)."""
    faces = result.mesh.z_faces_m
    if z_m <= faces[0]:
        return float(result.T_bulk_faces_K[0])
    if z_m >= faces[-1]:
        return float(result.T_bulk_faces_K[-1])
    k = int(np.searchsorted(faces, z_m, side="right")) - 1
    return float(result.field.T_bulk_K[min(k, result.mesh.n_axial - 1)])


def longitudinal_section_sheet(
    case: RadthermCase,
    *,
    theme: BlueprintTheme = BLUEPRINT,
    result: SteadyResult | None = None,
    overlay: bool = False,
    flow_phase: float = 0.0,
    issued: date | None = None,
) -> Figure:
    """Sheet 2: longitudinal section B–B (broken view) with flow arrows and optional overlay.

    Args:
        case: The case to draw.
        theme: Drawing theme.
        result: Steady result; gives T_out and, with ``overlay``, the coolant colours.
        overlay: Colour the coolant by T_b(z) (needs ``result``).
        flow_phase: Arrow offset in [0, 1) of one arrow spacing (the GUI animates with it).
        issued: Issue date (default today).

    Raises:
        ValueError: If ``overlay`` is set without a result, or ``flow_phase`` is outside [0, 1).
    """
    if overlay and result is None:
        raise ValueError("overlay=True needs a steady result to colour the coolant by T_b(z)")
    if not 0.0 <= flow_phase < 1.0:
        raise ValueError(f"flow_phase must be in [0, 1), got {flow_phase}")
    g = case.geometry
    rf = g.fuel_radius_m * MM_PER_M
    rci = g.clad_inner_radius_m * MM_PER_M
    rco = g.clad_outer_radius_m * MM_PER_M
    half = g.rod_pitch_m * MM_PER_M / 2.0
    length_mm = g.heated_length_m * MM_PER_M
    segs, breaks = _longitudinal_layout(length_mm)
    x_end = segs[-1].x1
    extent = _Extent(-16.0, x_end + 16.0, -half - 9.0, half + 11.0)
    scale = choose_scale(extent.width, extent.height, preferred=LONGITUDINAL_SCALE, area_mm=_area())
    sheet = _Sheet(theme)
    x0, _, x1, y1 = DRAWING_AREA_MM
    strip_top = STRIP_RECT_MM[1] + STRIP_RECT_MM[3] + 6.0
    centre = ((x0 + x1) / 2.0, (strip_top + y1) / 2.0 + 5.0)
    ax = sheet.view(extent, scale, centre)

    norm: Normalize | None = None
    cmap = mpl.colormaps[COLORMAP]
    if overlay and result is not None:
        faces_C = kelvin_to_celsius_array(result.T_bulk_faces_K)
        norm = Normalize(vmin=float(np.min(faces_C)), vmax=float(np.max(faces_C)))

    for seg in segs:
        width = seg.x1 - seg.x0
        for sign in (1.0, -1.0):
            y_lo = rco if sign > 0 else -half
            if overlay and result is not None and norm is not None:
                _overlay_cells(ax, result, seg, y_lo, half - rco, norm, theme)
            else:
                hatched_patch(
                    ax,
                    _rect(seg.x0, y_lo, width, half - rco),
                    Material.WATER,
                    theme,
                    outline=False,
                    zorder=1,
                )
        if seg.kind in ("inlet", "outlet"):
            continue
        if seg.kind == "end_cap":
            hatched_patch(
                ax,
                _rect(seg.x0, -rco, width, 2 * rco),
                Material.ZIRCALOY,
                theme,
                zorder=2,
            )
            continue
        for sign in (1.0, -1.0):
            y_lo = rci if sign > 0 else -rco
            hatched_patch(
                ax,
                _rect(seg.x0, y_lo, width, rco - rci),
                Material.ZIRCALOY,
                theme,
                zorder=2,
            )
        hatched_patch(
            ax,
            _rect(seg.x0, -rci, width, 2 * rci),
            Material.GAS,
            theme,
            outline=False,
            zorder=2,
        )
        if seg.kind == "stack":
            _pellets(ax, seg, rf, theme)
        else:
            _spring(ax, seg.x0, seg.x1, 0.8 * rf, theme)

    rim = Line2D(
        [extent.x0, extent.x1],
        [half, half],
        color=theme.line,
        linewidth=0.5,
        linestyle=":",
        zorder=3,
    )
    ax.add_line(rim)
    ax.add_line(
        Line2D(
            [extent.x0, extent.x1],
            [-half, -half],
            color=theme.line,
            linewidth=0.5,
            linestyle=":",
            zorder=3,
        )
    )
    for xb in breaks:
        blank = Rectangle(
            (xb, extent.y0),
            BREAK_GAP_MM,
            extent.height,
            facecolor=theme.background,
            edgecolor="none",
            zorder=4.5,
        )
        ax.add_patch(blank)
        for xe in (xb, xb + BREAK_GAP_MM):
            break_lines(ax, (xe, -half - 1.0), (xe, half + 1.0), theme, amplitude=1.0)
    x_prev = segs[0].x0
    for xb in [*breaks, x_end]:
        centre_line(
            ax, (x_prev - 3.0, 0.0), (min(xb, x_end) + (3.0 if xb == x_end else 0.0), 0.0), theme
        )
        x_prev = xb + BREAK_GAP_MM
    _flow_arrows(ax, segs, breaks, rco, half, flow_phase, theme)

    stack = [s for s in segs if s.kind == "stack"]
    linear_dimension(
        ax,
        (stack[0].x0, -half),
        (stack[-1].x1, -half),
        -5.0,
        f"L = {format_mm(g.heated_length_m)} (broken view)",
        theme,
    )
    top_cap = segs[-2]
    linear_dimension(
        ax,
        (top_cap.x1, -rco),
        (top_cap.x1, rco),
        -(COOLANT_MARGIN_MM + 5.0),
        f"Ø{format_mm(2 * g.clad_outer_radius_m)}",
        theme,
    )
    xa = stack[0].x0 + 1.5 * ILLUSTRATIVE_PELLET_HEIGHT_M * MM_PER_M
    section_marker(
        ax, (xa, half + 4.5), (xa, -half - 1.5), "A", theme, view_angle_deg=180.0, stroke=2.2
    )
    for seg in stack:
        z_label = "z = 0" if seg.z0 == 0.0 else "z = L"
        x_lab = seg.x0 if seg.z0 == 0.0 else seg.x1
        ax.text(
            x_lab,
            half + 1.0,
            z_label,
            ha="center",
            va="bottom",
            color=theme.dimension,
            fontsize=LABEL_FONT_PT,
            zorder=6,
        ).set_gid("z_label")
    plen = [s for s in segs if s.kind == "plenum"]
    ax.text(
        (plen[0].x0 + plen[-1].x1) / 2.0,
        -half - 1.5,
        "plenum + spring (illustrative)",
        ha="center",
        va="top",
        color=theme.line,
        fontsize=LABEL_FONT_PT,
        zorder=6,
    )

    t_in = case.operating.inlet_temperature_K
    sheet_t_in = f"INLET  T_in = {_celsius_label(t_in)}"
    if result is not None:
        t_out_text = f"OUTLET  T_out = {_celsius_label(result.summary.outlet_temperature_K)}"
    else:
        op = case.operating
        t_out = t_in + op.linear_heat_rate_avg_W_m * g.heated_length_m / (
            op.mass_flow_kg_s * case.materials.coolant.specific_heat_J_kgK
        )
        t_out_text = f"OUTLET  T_out ≈ {_celsius_label(t_out)} (estimated, energy balance)"
    ax.text(
        segs[0].x0,
        half + 7.5,
        sheet_t_in,
        ha="left",
        va="bottom",
        color=theme.line,
        fontsize=LABEL_FONT_PT,
        zorder=6,
    ).set_gid("inlet_label")
    ax.text(
        x_end,
        half + 7.5,
        t_out_text,
        ha="right",
        va="bottom",
        color=theme.line,
        fontsize=LABEL_FONT_PT,
        zorder=6,
    ).set_gid("outlet_label")
    ax.text(
        (extent.x0 + extent.x1) / 2.0,
        half + 7.5,
        "flow  →  (+z, upward in the core)",
        ha="center",
        va="bottom",
        color=theme.accent,
        fontsize=LABEL_FONT_PT,
        zorder=6,
    )

    view_bottom = centre[1] - extent.height * scale / 2.0
    sheet.caption(centre[0], view_bottom - 3.0, f"SECTION B–B   ({scale_text(scale)})")
    if overlay and result is not None and norm is not None:
        _overlay_strip(sheet, result, norm, cmap)
    sheet.material_legend((Material.UO2, Material.GAS, Material.ZIRCALOY, Material.WATER))
    sheet.notes(
        (
            "Dimensions in mm. Axial direction drawn as a broken view;",
            "the L dimension gives the true heated length.",
            "End caps, plenum, spring and pellet height are illustrative",
            "(not model inputs). Section A–A: sheet 1.",
        ),
        x=NOTES_BESIDE_LEGEND_X,
    )
    sheet.title_block(_info(case, 2, "FUEL ROD — LONGITUDINAL SECTION B–B", scale, issued))
    return sheet.fig


def _pellets(ax: Axes, seg: _Segment, rf: float, theme: BlueprintTheme) -> None:
    h = ILLUSTRATIVE_PELLET_HEIGHT_M * MM_PER_M
    # Pellet boundaries align with z = 0 at the bottom of the stack and z = L at its top.
    edges = (
        np.arange(seg.z0, seg.z1 + 1e-9, h)
        if seg.z0 == 0.0
        else seg.z1 - np.arange(0.0, seg.z1 - seg.z0 + 1e-9, h)[::-1]
    )
    edges = np.unique(np.clip(np.concatenate(([seg.z0], edges, [seg.z1])), seg.z0, seg.z1))
    for za, zb in itertools.pairwise(edges):
        xa = seg.x0 + (za - seg.z0)
        hatched_patch(
            ax,
            _rect(xa, -rf, zb - za, 2 * rf),
            Material.UO2,
            theme,
            zorder=3,
        )


def _overlay_cells(
    ax: Axes,
    result: SteadyResult,
    seg: _Segment,
    y_lo: float,
    height: float,
    norm: Normalize,
    theme: BlueprintTheme,
) -> None:
    """Coolant rectangles of one segment coloured cell by cell by T_b."""
    cmap = mpl.colormaps[COLORMAP]
    faces_mm = result.mesh.z_faces_m * MM_PER_M
    cuts = [seg.z0, *[float(f) for f in faces_mm if seg.z0 < f < seg.z1], seg.z1]
    for za, zb in itertools.pairwise(cuts):
        temp_C = kelvin_to_celsius(_coolant_temperature_at(result, (za + zb) / 2.0 / MM_PER_M))
        rect = Rectangle(
            (seg.x0 + za - seg.z0, y_lo),
            zb - za,
            height,
            facecolor=cmap(norm(temp_C)),
            edgecolor="none",
            zorder=1,
        )
        rect.set_gid("coolant_overlay_cell")
        ax.add_patch(rect)
    del theme


def _flow_arrows(
    ax: Axes,
    segs: Sequence[_Segment],
    breaks: Sequence[float],
    rco: float,
    half: float,
    phase: float,
    theme: BlueprintTheme,
) -> None:
    length = FLOW_ARROW_LENGTH_FRACTION * FLOW_ARROW_SPACING_MM
    x_start, x_end = segs[0].x0, segs[-1].x1
    k = 0
    while True:
        xa = x_start + (k + phase) * FLOW_ARROW_SPACING_MM
        k += 1
        if xa + length > x_end:
            break
        if any(xb - length < xa < xb + BREAK_GAP_MM for xb in breaks):
            continue
        for y in ((rco + half) / 2.0, -(rco + half) / 2.0):
            arrow = FancyArrowPatch(
                (xa, y),
                (xa + length, y),
                arrowstyle="-|>,head_length=5,head_width=2.5",
                mutation_scale=1.0,
                color=theme.accent,
                linewidth=1.2,
                zorder=5,
            )
            arrow.set_gid("flow_arrow")
            ax.add_patch(arrow)


def _overlay_strip(sheet: _Sheet, result: SteadyResult, norm: Normalize, cmap: object) -> None:
    """Full-length T_b(z) strip (axially not to scale) and its colorbar."""
    width, height = A3_SIZE_MM
    xs, ys, ws, hs = STRIP_RECT_MM
    strip = sheet.fig.add_axes((xs / width, ys / height, ws / width, hs / height))
    strip.set_gid("coolant_overlay_strip")
    temps_C = kelvin_to_celsius_array(result.field.T_bulk_K)
    mesh = strip.pcolormesh(
        result.mesh.z_faces_m,
        np.array([0.0, 1.0]),
        temps_C[None, :],
        cmap=COLORMAP,
        norm=norm,
        shading="flat",
    )
    mesh.set_gid("coolant_overlay")
    strip.set_yticks([])
    strip.set_xlim(float(result.mesh.z_faces_m[0]), float(result.mesh.z_faces_m[-1]))
    strip.tick_params(colors=sheet.theme.line, labelsize=NOTE_FONT_PT)
    for spine in strip.spines.values():
        spine.set_color(sheet.theme.line)
    strip.set_xlabel(
        "z (m) — full heated length, axially not to scale",
        fontsize=NOTE_FONT_PT,
        color=sheet.theme.line,
        labelpad=1.0,
    )
    sheet.text(
        xs,
        ys + hs + 3.0,
        "coolant temperature T_b(z) (1D model, not CFD)",
        size=LABEL_FONT_PT,
        weight="bold",
        gid="overlay_label",
    )
    xc, yc, wc, hc = COLORBAR_RECT_MM
    cax = sheet.fig.add_axes((xc / width, yc / height, wc / width, hc / height))
    bar = sheet.fig.colorbar(
        ScalarMappable(norm=norm, cmap=COLORMAP), cax=cax, orientation="horizontal"
    )
    bar.set_label("T_b (°C)", fontsize=NOTE_FONT_PT, color=sheet.theme.line, labelpad=1.0)
    bar.ax.tick_params(colors=sheet.theme.line, labelsize=NOTE_FONT_PT)
    bar.outline.set_edgecolor(sheet.theme.line)
    del cmap


# --- Sheet 3: subchannel -----------------------------------------------------------------------
SUBCHANNEL_VIEW_WIDTH_MM = 215.0
WETTED_PERIMETER_LW = 2.4


def subchannel_sheet(
    case: RadthermCase,
    *,
    theme: BlueprintTheme = BLUEPRINT,
    issued: date | None = None,
) -> Figure:
    """Sheet 3: subchannel unit cell with the A, P_w and D_h formula box."""
    g = case.geometry
    rco = g.clad_outer_radius_m * MM_PER_M
    p = g.rod_pitch_m * MM_PER_M
    half = p / 2.0
    margin = RADIAL_MARGIN_PITCH * p
    extent = _Extent(-half - margin, half + margin, -half - margin, half + margin)
    _, area_h = _area()
    scale = choose_scale(
        extent.width,
        extent.height,
        preferred=SUBCHANNEL_SCALE,
        area_mm=(SUBCHANNEL_VIEW_WIDTH_MM, area_h),
    )
    sheet = _Sheet(theme)
    x0, y0, _, y1 = DRAWING_AREA_MM
    centre = (x0 + SUBCHANNEL_VIEW_WIDTH_MM / 2.0, (y0 + y1) / 2.0 + 3.0)
    ax = sheet.view(extent, scale, centre)
    hatched_patch(ax, lambda: Rectangle((-half, -half), p, p), Material.WATER, theme, zorder=1)
    rod = Circle(
        (0.0, 0.0),
        rco,
        facecolor=theme.background,
        edgecolor=theme.line,
        linewidth=OUTLINE_LW,
        zorder=2,
    )
    rod.set_gid("rod")
    ax.add_patch(rod)
    wetted = Circle(
        (0.0, 0.0),
        rco,
        facecolor="none",
        edgecolor=theme.accent,
        linewidth=WETTED_PERIMETER_LW,
        zorder=3,
    )
    wetted.set_gid("wetted_perimeter")
    ax.add_patch(wetted)
    reach = half + 0.4 * margin
    centre_line(ax, (-reach, 0.0), (reach, 0.0), theme)
    centre_line(ax, (0.0, -reach), (0.0, reach), theme)
    linear_dimension(
        ax, (-half, half), (half, half), 0.45 * margin, format_mm(g.rod_pitch_m), theme
    )
    linear_dimension(
        ax, (-half, -half), (-half, half), 0.45 * margin, format_mm(g.rod_pitch_m), theme
    )
    diameter_dimension(
        ax,
        (0.0, 0.0),
        rco,
        -35.0,
        format_mm(2 * g.clad_outer_radius_m),
        theme,
        leader=half / math.cos(math.radians(35.0)) - rco + 0.55 * margin,
    )
    leader_callout(
        ax, (half * 0.75, half * 0.75), (half + 0.25 * margin, half - 0.1 * p), "flow area A", theme
    )
    leader_callout(
        ax,
        (rco * math.cos(math.radians(120.0)), rco * math.sin(math.radians(120.0))),
        (-half - 0.2 * margin, half + 0.15 * margin),
        "wetted perimeter P_w",
        theme,
        color=theme.accent,
    )
    view_bottom = centre[1] - extent.height * scale / 2.0
    sheet.caption(centre[0], view_bottom - 4.0, f"SUBCHANNEL UNIT CELL   ({scale_text(scale)})")

    area_mm2 = g.flow_area_m2 * MM_PER_M**2
    rows = (
        ("Flow area", "A = p² − π r_co²", f"{area_mm2:.3f} mm²"),
        ("Wetted perimeter", "P_w = 2π r_co", f"{format_mm(g.wetted_perimeter_m, 3)} mm"),
        ("Hydraulic diameter", "D_h = 4A / P_w", f"{format_mm(g.hydraulic_diameter_m, 3)} mm"),
        ("Pitch", "p", f"{format_mm(g.rod_pitch_m, 3)} mm"),
        ("Clad outer radius", "r_co", f"{format_mm(g.clad_outer_radius_m, 3)} mm"),
    )
    bx, by, bw = 245.0, 250.0, 150.0
    row_h = 9.0
    box = Rectangle(
        (bx, by - row_h * (len(rows) + 1)),
        bw,
        row_h * (len(rows) + 1),
        facecolor=theme.background,
        edgecolor=theme.line,
        linewidth=OUTLINE_LW,
        zorder=3,
    )
    box.set_gid("formula_box")
    sheet.paper.add_patch(box)
    sheet.text(
        bx + 3.0,
        by - row_h / 2.0,
        "SUBCHANNEL GEOMETRY (from the config)",
        size=LABEL_FONT_PT,
        weight="bold",
        gid="formula_box_text",
    )
    for k, (name, formula, value) in enumerate(rows, start=1):
        yk = by - row_h * k - row_h / 2.0
        sheet.paper.add_line(
            Line2D([bx, bx + bw], [by - row_h * k] * 2, color=theme.line, linewidth=0.5, zorder=4)
        )
        sheet.text(bx + 3.0, yk, name, size=LABEL_FONT_PT, gid="formula_box_text")
        sheet.text(bx + 48.0, yk, formula, size=LABEL_FONT_PT, gid="formula_box_text")
        sheet.text(bx + bw - 3.0, yk, value, size=LABEL_FONT_PT, ha="right", gid="formula_box_text")
    sheet.text(
        bx,
        by - row_h * (len(rows) + 1) - 6.0,
        "Values are the geometry used by the 1D coolant model.",
        size=NOTE_FONT_PT,
    )
    sheet.material_legend((Material.WATER,))
    sheet.notes(
        (
            "Dimensions in mm. Thick line: wetted perimeter (heated rod surface).",
            "Rod drawn as a plain disc here; see sheet 1 for its layers.",
        ),
        x=NOTES_BESIDE_LEGEND_X,
    )
    sheet.title_block(_info(case, 3, "COOLANT SUBCHANNEL — UNIT CELL", scale, issued))
    return sheet.fig


# --- Sheet 4: 17×17 lattice ------------------------------------------------------------------
LATTICE_MARGIN_PITCH = 1.6
LATTICE_VIEW_WIDTH_MM = 240.0


def lattice_sheet(
    case: RadthermCase,
    *,
    theme: BlueprintTheme = BLUEPRINT,
    simulated_rod: tuple[int, int] = SIMULATED_ROD_DEFAULT,
    issued: date | None = None,
) -> Figure:
    """Sheet 4: 17×17 assembly lattice plan (visual context only) with the simulated rod."""
    pattern = lattice_pattern(simulated_rod)
    g = case.geometry
    rco = g.clad_outer_radius_m * MM_PER_M
    p = g.rod_pitch_m * MM_PER_M
    half_assembly = LATTICE_SIZE * p / 2.0
    margin = LATTICE_MARGIN_PITCH * p
    extent = _Extent(
        -half_assembly - margin,
        half_assembly + margin,
        -half_assembly - margin,
        half_assembly + margin,
    )
    _, area_h = _area()
    scale = choose_scale(
        extent.width,
        extent.height,
        preferred=LATTICE_SCALE,
        area_mm=(LATTICE_VIEW_WIDTH_MM, area_h),
    )
    sheet = _Sheet(theme)
    x0, y0, _, y1 = DRAWING_AREA_MM
    centre = (x0 + LATTICE_VIEW_WIDTH_MM / 2.0, (y0 + y1) / 2.0 + 3.0)
    ax = sheet.view(extent, scale, centre)
    outline = Rectangle(
        (-half_assembly, -half_assembly),
        2 * half_assembly,
        2 * half_assembly,
        facecolor="none",
        edgecolor=theme.line,
        linewidth=OUTLINE_LW,
        zorder=2,
    )
    outline.set_gid("assembly_outline")
    ax.add_patch(outline)
    guide_r = min(ILLUSTRATIVE_GUIDE_TUBE_OD_M * MM_PER_M, GUIDE_TUBE_MAX_PITCH_FRACTION * p) / 2.0
    centre_of = _lattice_xy(p)
    for r, row in enumerate(pattern):
        for c, kind in enumerate(row):
            x, y = centre_of(r, c)
            _lattice_symbol(ax, kind, x, y, rco, guide_r, theme)
    reach = half_assembly + 0.5 * margin
    centre_line(ax, (-reach, 0.0), (reach, 0.0), theme)
    centre_line(ax, (0.0, -reach), (0.0, reach), theme)
    linear_dimension(
        ax,
        (-half_assembly, half_assembly),
        (half_assembly, half_assembly),
        0.55 * margin,
        format_mm(LATTICE_SIZE * g.rod_pitch_m),
        theme,
    )
    linear_dimension(
        ax,
        (-half_assembly, -half_assembly),
        (-half_assembly, half_assembly),
        0.55 * margin,
        format_mm(LATTICE_SIZE * g.rod_pitch_m),
        theme,
    )
    xa, _ = centre_of(LATTICE_SIZE - 1, 0)
    linear_dimension(
        ax,
        (xa, -half_assembly),
        (xa + p, -half_assembly),
        -0.4 * margin,
        format_mm(g.rod_pitch_m),
        theme,
        text_above=True,
    )
    sx, sy = centre_of(*simulated_rod)
    leader_callout(
        ax,
        (sx + 0.7 * rco, sy + 0.7 * rco),
        (half_assembly + 0.3 * margin, half_assembly + 0.6 * margin),
        "simulated rod (this model)",
        theme,
        color=theme.accent,
    )
    view_bottom = centre[1] - extent.height * scale / 2.0
    sheet.caption(centre[0], view_bottom - 4.0, f"17×17 ASSEMBLY — PLAN   ({scale_text(scale)})")
    _lattice_legend(sheet, rco, guide_r)
    sheet.notes(
        (
            "Assembly context is visual only — the model is one rod and its subchannel.",
            "Guide-tube layout: standard 17×17 pattern (illustrative).",
            "Dimensions in mm.",
        )
    )
    sheet.title_block(_info(case, 4, "17×17 ASSEMBLY — LATTICE PLAN", scale, issued))
    return sheet.fig


def _lattice_xy(p: float) -> Callable[[int, int], tuple[float, float]]:
    mid = (LATTICE_SIZE - 1) / 2.0

    def centre_of(row: int, col: int) -> tuple[float, float]:
        return ((col - mid) * p, (mid - row) * p)

    return centre_of


def _lattice_symbol(
    ax: Axes,
    kind: LatticeCell,
    x: float,
    y: float,
    rco: float,
    guide_r: float,
    theme: BlueprintTheme,
) -> None:
    if kind is LatticeCell.FUEL:
        circle = Circle(
            (x, y), rco, facecolor="none", edgecolor=theme.line, linewidth=0.6, zorder=3
        )
        circle.set_gid("lattice:fuel")
        ax.add_patch(circle)
    elif kind is LatticeCell.SIMULATED:
        circle = Circle(
            (x, y), rco, facecolor=theme.accent, edgecolor=theme.accent, linewidth=0.8, zorder=3
        )
        circle.set_gid("lattice:simulated")
        ax.add_patch(circle)
    else:
        outer = Circle(
            (x, y), guide_r, facecolor="none", edgecolor=theme.dimension, linewidth=0.8, zorder=3
        )
        inner = Circle(
            (x, y),
            0.8 * guide_r,
            facecolor="none",
            edgecolor=theme.dimension,
            linewidth=0.5,
            zorder=3,
        )
        name = "guide" if kind is LatticeCell.GUIDE_TUBE else "instrument"
        outer.set_gid(f"lattice:{name}")
        ax.add_patch(outer)
        ax.add_patch(inner)
        if kind is LatticeCell.INSTRUMENT_TUBE:
            d = 0.5 * guide_r
            for sx in (1.0, -1.0):
                ax.add_line(
                    Line2D(
                        [x - d, x + d],
                        [y - sx * d, y + sx * d],
                        color=theme.dimension,
                        linewidth=0.6,
                        zorder=3,
                    )
                )


def _lattice_legend(sheet: _Sheet, rco: float, guide_r: float) -> None:
    theme = sheet.theme
    x, y = 275.0, 260.0
    sheet.text(x, y, "LEGEND", size=LABEL_FONT_PT, weight="bold")
    items = (
        LatticeCell.FUEL,
        LatticeCell.GUIDE_TUBE,
        LatticeCell.INSTRUMENT_TUBE,
        LatticeCell.SIMULATED,
    )
    legend_ax = sheet.paper
    for k, kind in enumerate(items):
        yk = y - 9.0 - 9.0 * k
        _lattice_symbol(
            legend_ax,
            kind,
            x + 4.0,
            yk,
            3.0 * rco / max(rco, guide_r),
            3.0 * guide_r / max(rco, guide_r),
            theme,
        )
        sheet.text(x + 11.0, yk, kind.value, size=LABEL_FONT_PT, gid="legend_text")
    counts = {kind: 0 for kind in LatticeCell}
    for row in lattice_pattern(SIMULATED_ROD_DEFAULT):
        for kind in row:
            counts[kind] += 1
    fuel_total = counts[LatticeCell.FUEL] + counts[LatticeCell.SIMULATED]
    sheet.text(
        x,
        y - 9.0 - 9.0 * len(items),
        f"{fuel_total} fuel rods · {counts[LatticeCell.GUIDE_TUBE]} guide tubes · "
        f"{counts[LatticeCell.INSTRUMENT_TUBE]} instrument tube",
        size=NOTE_FONT_PT,
        gid="legend_text",
    )


# --- All sheets and export ---------------------------------------------------------------------
def all_sheets(
    case: RadthermCase,
    *,
    theme: BlueprintTheme = BLUEPRINT,
    result: SteadyResult | None = None,
    overlay: bool = False,
    flow_phase: float = 0.0,
    issued: date | None = None,
    simulated_rod: tuple[int, int] = SIMULATED_ROD_DEFAULT,
) -> list[Figure]:
    """The four sheets in order (radial, longitudinal, subchannel, lattice)."""
    return [
        radial_section_sheet(case, theme=theme, issued=issued),
        longitudinal_section_sheet(
            case, theme=theme, result=result, overlay=overlay, flow_phase=flow_phase, issued=issued
        ),
        subchannel_sheet(case, theme=theme, issued=issued),
        lattice_sheet(case, theme=theme, simulated_rod=simulated_rod, issued=issued),
    ]


EXPORT_FORMATS = ("pdf", "svg", "png")


def export_sheets(
    figures: Sequence[Figure],
    out_dir: Path | str,
    *,
    stem: str,
    formats: Sequence[str] = EXPORT_FORMATS,
) -> list[Path]:
    """Write the sheets: one multi-page PDF, one SVG and one 300-dpi PNG per sheet.

    Returns:
        The written paths (PDF first, then SVGs, then PNGs).

    Raises:
        ValueError: For an unknown format or an empty figure list.
    """
    unknown = sorted(set(formats) - set(EXPORT_FORMATS))
    if unknown:
        raise ValueError(f"unknown export format(s) {unknown}; choose from {EXPORT_FORMATS}")
    if not figures:
        raise ValueError("no figures to export")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    if "pdf" in formats:
        path = out / f"{stem}.pdf"
        with PdfPages(
            path, metadata={"Creator": None, "Producer": None, "CreationDate": None}
        ) as pdf:
            for fig in figures:
                pdf.savefig(fig, facecolor=fig.get_facecolor())
        written.append(path)
    if "svg" in formats:
        with mpl.rc_context({"svg.fonttype": "none", "svg.hashsalt": "radtherm"}):
            for k, fig in enumerate(figures, start=1):
                path = out / f"{stem}_{k}.svg"
                fig.savefig(
                    path,
                    format="svg",
                    facecolor=fig.get_facecolor(),
                    metadata={"Date": None, "Creator": None},
                )
                written.append(path)
    if "png" in formats:
        for k, fig in enumerate(figures, start=1):
            path = out / f"{stem}_{k}.png"
            fig.savefig(
                path,
                format="png",
                dpi=EXPORT_DPI,
                facecolor=fig.get_facecolor(),
                metadata={"Software": None},
            )
            written.append(path)
    return written
