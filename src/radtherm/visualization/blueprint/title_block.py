"""Title block of a blueprint sheet (bottom right, 180 × 56 mm on A3).

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from matplotlib.axes import Axes
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from radtherm.visualization.blueprint.themes import BlueprintTheme

__all__ = [
    "DRAWN_BY",
    "INSTITUTION",
    "NOTICE",
    "PROGRAM",
    "TITLE_BLOCK_ORIGIN_MM",
    "TITLE_BLOCK_SIZE_MM",
    "TitleBlockInfo",
    "draw_title_block",
    "scale_text",
]

PROGRAM = "RADTHERM"
INSTITUTION = "Shaggar Institute of Technology"
DEPARTMENT = "Dept. of Nuclear Engineering"
DRAWN_BY = "Drawn by: Group 3"
NOTICE = "EDUCATIONAL — NOT FOR CONSTRUCTION"

TITLE_BLOCK_SIZE_MM = (180.0, 56.0)
TITLE_BLOCK_ORIGIN_MM = (230.0, 10.0)
"""Lower-left corner on an A3 landscape sheet with a 10 mm border."""

_ROW_HEIGHTS_MM = (8.0, 8.0, 8.0, 16.0, 16.0)
"""Rows from the bottom: notice; drawn-by/date/revision; scale/units/sheet; title; header."""
_FRAME_LW = 1.2
_RULE_LW = 0.6
_FONT_SMALL = 7.0
_FONT_MEDIUM = 9.0
_FONT_LARGE = 13.0


def scale_text(scale: float) -> str:
    """Drawing scale as text: 10 → ``"10:1"``, 1 → ``"1:1"``, 0.5 → ``"1:2"``."""
    if scale <= 0.0:
        raise ValueError(f"scale must be positive, got {scale}")
    if scale >= 1.0:
        return f"{scale:g}:1"
    return f"1:{1.0 / scale:g}"


@dataclass(frozen=True)
class TitleBlockInfo:
    """Per-sheet fields of the title block.

    Attributes:
        title: Sheet title (e.g. ``"FUEL ROD — SECTION A–A"``).
        drawing_number: Drawing number (``"RT-09-001"``).
        sheet: Sheet number k (1-based).
        sheets: Total number of sheets n.
        scale: Drawing scale (paper mm per real mm).
        issued: Issue date.
        revision: Revision letter.
        units: Dimension units.
        case_name: Name of the configured case.
    """

    title: str
    drawing_number: str
    sheet: int
    sheets: int
    scale: float
    issued: date
    revision: str = "A"
    units: str = "mm"
    case_name: str = ""

    def __post_init__(self) -> None:
        if not 1 <= self.sheet <= self.sheets:
            raise ValueError(f"sheet {self.sheet} must be within 1..{self.sheets}")
        scale_text(self.scale)

    @property
    def sheet_text(self) -> str:
        """``"Sheet k of n"``."""
        return f"Sheet {self.sheet} of {self.sheets}"


def draw_title_block(ax: Axes, info: TitleBlockInfo, theme: BlueprintTheme) -> None:
    """Draw the title block on the paper axes (data units: paper mm)."""
    x0, y0 = TITLE_BLOCK_ORIGIN_MM
    width, height = TITLE_BLOCK_SIZE_MM
    frame = Rectangle(
        (x0, y0),
        width,
        height,
        facecolor=theme.background,
        edgecolor=theme.line,
        linewidth=_FRAME_LW,
        zorder=10,
    )
    frame.set_gid("title_block")
    ax.add_patch(frame)

    def rule(xa: float, ya: float, xb: float, yb: float) -> None:
        ax.add_line(Line2D([xa, xb], [ya, yb], color=theme.line, linewidth=_RULE_LW, zorder=11))

    def put(
        x: float,
        y: float,
        text: str,
        size: float,
        *,
        weight: str = "normal",
        color: str | None = None,
        ha: str = "left",
    ) -> None:
        artist = ax.text(
            x,
            y,
            text,
            fontsize=size,
            fontweight=weight,
            ha=ha,
            va="center",
            color=theme.line if color is None else color,
            zorder=12,
        )
        artist.set_gid("title_block_text")

    rows = [y0]
    for h in _ROW_HEIGHTS_MM:
        rows.append(rows[-1] + h)
    for y in rows[1:-1]:
        rule(x0, y, x0 + width, y)
    third = width / 3.0
    pad = 2.5

    # Row 0: notice.
    put(
        x0 + width / 2.0,
        (rows[0] + rows[1]) / 2.0,
        NOTICE,
        _FONT_MEDIUM,
        weight="bold",
        color=theme.accent,
        ha="center",
    )
    # Row 1: drawn by | issued | revision.
    yc = (rows[1] + rows[2]) / 2.0
    for k in (1, 2):
        rule(x0 + k * third, rows[1], x0 + k * third, rows[3])
    put(x0 + pad, yc, DRAWN_BY, _FONT_SMALL)
    put(x0 + third + pad, yc, f"Issued: {info.issued.isoformat()}", _FONT_SMALL)
    put(x0 + 2 * third + pad, yc, f"Revision: {info.revision}", _FONT_SMALL)
    # Row 2: scale | units | sheet.
    yc = (rows[2] + rows[3]) / 2.0
    put(x0 + pad, yc, f"Scale: {scale_text(info.scale)}", _FONT_SMALL)
    put(x0 + third + pad, yc, f"Units: {info.units}", _FONT_SMALL)
    put(x0 + 2 * third + pad, yc, info.sheet_text, _FONT_SMALL)
    # Row 3: title and drawing number.
    yc = (rows[3] + rows[4]) / 2.0
    split = x0 + 2 * third
    rule(split, rows[3], split, rows[4])
    put(x0 + pad, yc + 3.0, info.title, _FONT_MEDIUM, weight="bold")
    if info.case_name:
        put(x0 + pad, yc - 3.5, f"Case: {info.case_name}", _FONT_SMALL)
    put(split + pad, yc + 3.0, "Drawing no.", _FONT_SMALL)
    put(split + pad, yc - 3.0, info.drawing_number, _FONT_MEDIUM, weight="bold")
    # Row 4: header.
    yc = (rows[4] + rows[5]) / 2.0
    put(x0 + pad, yc + 3.5, PROGRAM, _FONT_LARGE, weight="bold")
    put(x0 + pad, yc - 4.0, "PWR fuel-channel thermal-hydraulics", _FONT_SMALL)
    put(x0 + width - pad, yc + 3.5, INSTITUTION, _FONT_SMALL, ha="right")
    put(x0 + width - pad, yc - 3.5, DEPARTMENT, _FONT_SMALL, ha="right")
