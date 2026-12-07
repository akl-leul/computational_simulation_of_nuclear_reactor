"""Drafting primitives: dimensions, callouts, centre lines, section markers, scale bars.

All functions draw on a drawing axes whose data units are **millimetres of the real part**
(see ``sheets.py``). Text sizes are in points, so they stay legible at every scale. Label text
must come from :func:`format_mm` applied to a config value, so it cannot drift from the config.

Every artist gets a ``gid`` (``dimension``, ``dimension_text``, ``centre_line``,
``section_marker``, ``scale_bar``, ``break_line``, ``callout``) so tests and the GUI can find it.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math

import numpy as np
from matplotlib.axes import Axes
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.text import Text

from radtherm.visualization.blueprint.themes import BlueprintTheme

__all__ = [
    "DIMENSION_FONT_PT",
    "MM_PER_M",
    "break_lines",
    "centre_line",
    "diameter_dimension",
    "format_mm",
    "leader_callout",
    "linear_dimension",
    "radial_dimension",
    "scale_bar",
    "section_marker",
]

MM_PER_M = 1000.0
DIMENSION_FONT_PT = 9.0
LABEL_FONT_PT = 10.0
SECTION_FONT_PT = 16.0
DIMENSION_LW = 0.6
CENTRE_LW = 0.6
SECTION_LW = 2.2
ARROW_STYLE = "<|-|>,head_length=4,head_width=1.6"
SINGLE_ARROW_STYLE = "-|>,head_length=4,head_width=1.6"
CENTRE_DASHES = (12.0, 3.0, 2.0, 3.0)
"""Dash-dot pattern of a centre line (points): long dash, gap, dot, gap."""
TEXT_GAP_PT = 2.0
"""Gap between a dimension line and a label placed beside it (points)."""
EXTENSION_OVERSHOOT = 0.15
"""Extension lines run this fraction of |offset| past the dimension line."""


def format_mm(value_m: float, decimals: int = 2) -> str:
    """Format a length in metres as millimetres with fixed decimals (no unit suffix).

    Example: ``format_mm(0.0126) == "12.60"``, ``format_mm(8.4e-5, 3) == "0.084"``.
    """
    return f"{value_m * MM_PER_M:.{decimals}f}"


def _arrow(
    ax: Axes, start: tuple[float, float], end: tuple[float, float], color: str, style: str
) -> FancyArrowPatch:
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle=style,
        mutation_scale=1.0,
        color=color,
        linewidth=DIMENSION_LW,
        shrinkA=0.0,
        shrinkB=0.0,
        zorder=5,
    )
    arrow.set_gid("dimension")
    ax.add_patch(arrow)
    return arrow


def _text(
    ax: Axes,
    xy: tuple[float, float],
    text: str,
    color: str,
    *,
    rotation: float = 0.0,
    ha: str = "center",
    va: str = "center",
    size: float = DIMENSION_FONT_PT,
    gid: str = "dimension_text",
    background: str | None = None,
) -> Text:
    bbox = None
    if background is not None:
        bbox = {"facecolor": background, "edgecolor": "none", "pad": 1.0}
    artist = ax.text(
        xy[0],
        xy[1],
        text,
        color=color,
        fontsize=size,
        rotation=rotation,
        rotation_mode="anchor",
        ha=ha,
        va=va,
        zorder=6,
        bbox=bbox,
    )
    artist.set_gid(gid)
    return artist


def linear_dimension(
    ax: Axes,
    p1: tuple[float, float],
    p2: tuple[float, float],
    offset: float,
    text: str,
    theme: BlueprintTheme,
    *,
    text_above: bool = False,
) -> Text:
    """Aligned dimension between ``p1`` and ``p2`` with extension lines.

    Args:
        ax: Drawing axes (mm).
        p1: First measured point (mm).
        p2: Second measured point (mm).
        offset: Signed distance of the dimension line from the p1–p2 line (mm), measured to the
            left of the direction p1 → p2.
        text: Label (from :func:`format_mm`).
        theme: Colours.
        text_above: Put the label beside the dimension line (outside the measured side) instead
            of on it; use it for dimensions too short to hold their text.

    Returns:
        The label artist.
    """
    a = np.asarray(p1, dtype=float)
    b = np.asarray(p2, dtype=float)
    d = b - a
    length = float(np.hypot(*d))
    if length <= 0.0:
        raise ValueError("p1 and p2 must differ")
    normal = np.array([-d[1], d[0]]) / length
    shift = normal * offset
    overshoot = normal * math.copysign(EXTENSION_OVERSHOOT * abs(offset), offset)
    for p in (a, b):
        line = Line2D(
            [p[0], p[0] + shift[0] + overshoot[0]],
            [p[1], p[1] + shift[1] + overshoot[1]],
            color=theme.dimension,
            linewidth=DIMENSION_LW,
            zorder=5,
        )
        line.set_gid("dimension")
        ax.add_line(line)
    da, db = a + shift, b + shift
    _arrow(
        ax, (float(da[0]), float(da[1])), (float(db[0]), float(db[1])), theme.dimension, ARROW_STYLE
    )
    angle = math.degrees(math.atan2(d[1], d[0]))
    if angle > 90.0 or angle <= -90.0:
        angle -= math.copysign(180.0, angle)
    mid = (da + db) / 2.0
    if text_above:
        side = math.copysign(1.0, offset) if offset != 0.0 else 1.0
        label = ax.annotate(
            text,
            xy=(float(mid[0]), float(mid[1])),
            xytext=(side * normal[0] * TEXT_GAP_PT, side * normal[1] * TEXT_GAP_PT),
            textcoords="offset points",
            color=theme.dimension,
            fontsize=DIMENSION_FONT_PT,
            rotation=angle,
            ha="center",
            va="bottom" if side * normal[1] >= 0.0 else "top",
            zorder=6,
            bbox={"facecolor": theme.background, "edgecolor": "none", "pad": 1.0},
        )
        label.set_gid("dimension_text")
        return label
    return _text(
        ax,
        (float(mid[0]), float(mid[1])),
        text,
        theme.dimension,
        rotation=angle,
        background=theme.background,
    )


def diameter_dimension(
    ax: Axes,
    centre: tuple[float, float],
    radius: float,
    angle_deg: float,
    text: str,
    theme: BlueprintTheme,
    *,
    leader: float = 0.0,
) -> Text:
    """Diameter dimension across a circle at ``angle_deg``; label ``"Ø" + text``.

    The label sits beyond the far end, ``leader`` mm outside the circle.
    """
    ux, uy = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    cx, cy = centre
    start = (cx - radius * ux, cy - radius * uy)
    end = (cx + radius * ux, cy + radius * uy)
    _arrow(ax, start, end, theme.dimension, ARROW_STYLE)
    tip = (cx + (radius + leader) * ux, cy + (radius + leader) * uy)
    if leader > 0.0:
        line = Line2D(
            [end[0], tip[0]],
            [end[1], tip[1]],
            color=theme.dimension,
            linewidth=DIMENSION_LW,
            zorder=5,
        )
        line.set_gid("dimension")
        ax.add_line(line)
    ha = "left" if ux >= 0.0 else "right"
    return _text(
        ax, tip, f"Ø{text}", theme.dimension, ha=ha, va="bottom", background=theme.background
    )


def radial_dimension(
    ax: Axes,
    centre: tuple[float, float],
    radius: float,
    angle_deg: float,
    text: str,
    theme: BlueprintTheme,
) -> Text:
    """Radius dimension from the centre to the circle; label ``"R" + text``."""
    ux, uy = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    cx, cy = centre
    end = (cx + radius * ux, cy + radius * uy)
    _arrow(ax, centre, end, theme.dimension, SINGLE_ARROW_STYLE)
    mid = (cx + 0.5 * radius * ux, cy + 0.5 * radius * uy)
    return _text(
        ax,
        mid,
        f"R{text}",
        theme.dimension,
        va="bottom",
        rotation=angle_deg if -90.0 < angle_deg <= 90.0 else angle_deg - 180.0,
        background=theme.background,
    )


def leader_callout(
    ax: Axes,
    point: tuple[float, float],
    text_xy: tuple[float, float],
    text: str,
    theme: BlueprintTheme,
    *,
    color: str | None = None,
) -> Text:
    """Leader line with an arrow from ``text_xy`` to ``point`` and the label at ``text_xy``."""
    colour = theme.dimension if color is None else color
    arrow = FancyArrowPatch(
        text_xy,
        point,
        arrowstyle=SINGLE_ARROW_STYLE,
        mutation_scale=1.0,
        color=colour,
        linewidth=DIMENSION_LW,
        shrinkA=0.0,
        shrinkB=0.0,
        zorder=5,
    )
    arrow.set_gid("callout")
    ax.add_patch(arrow)
    ha = "left" if text_xy[0] >= point[0] else "right"
    return _text(
        ax,
        text_xy,
        text,
        colour,
        ha=ha,
        va="center",
        gid="callout_text",
        background=theme.background,
    )


def centre_line(
    ax: Axes, start: tuple[float, float], end: tuple[float, float], theme: BlueprintTheme
) -> Line2D:
    """Dash-dot centre line from ``start`` to ``end``."""
    line = Line2D(
        [start[0], end[0]],
        [start[1], end[1]],
        color=theme.line,
        linewidth=CENTRE_LW,
        dashes=CENTRE_DASHES,
        zorder=4,
    )
    line.set_gid("centre_line")
    ax.add_line(line)
    return line


def section_marker(
    ax: Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    letter: str,
    theme: BlueprintTheme,
    *,
    view_angle_deg: float,
    stroke: float,
) -> list[Text]:
    """Cutting-plane marker: thick end strokes, viewing arrows and the letter at both ends.

    Args:
        ax: Drawing axes (mm).
        start: One end of the cutting-plane trace (mm).
        end: The other end of the cutting-plane trace (mm).
        letter: Section letter ("A" → "A" at both ends; the sheet title says "SECTION A–A").
        view_angle_deg: Direction the arrows point (direction of view).
        stroke: Length of the end strokes and the arrows (mm).
        theme: Colours.

    Returns:
        The two letter artists.
    """
    ux, uy = math.cos(math.radians(view_angle_deg)), math.sin(math.radians(view_angle_deg))
    sx, sy = start[0] - end[0], start[1] - end[1]
    norm = math.hypot(sx, sy)
    sx, sy = sx / norm, sy / norm
    texts: list[Text] = []
    for (px, py), sign in ((start, 1.0), (end, -1.0)):
        trace = Line2D(
            [px, px - sign * stroke * sx],
            [py, py - sign * stroke * sy],
            color=theme.line,
            linewidth=SECTION_LW,
            zorder=6,
        )
        trace.set_gid("section_marker")
        ax.add_line(trace)
        arrow = FancyArrowPatch(
            (px, py),
            (px + stroke * ux, py + stroke * uy),
            arrowstyle="-|>,head_length=6,head_width=3",
            mutation_scale=1.0,
            color=theme.line,
            linewidth=SECTION_LW / 2.0,
            zorder=6,
        )
        arrow.set_gid("section_marker")
        ax.add_patch(arrow)
        label_xy = (
            px + 1.6 * stroke * ux + 0.4 * stroke * sign * sx,
            py + 1.6 * stroke * uy + 0.4 * stroke * sign * sy,
        )
        texts.append(
            _text(ax, label_xy, letter, theme.line, size=SECTION_FONT_PT, gid="section_marker_text")
        )
    return texts


def scale_bar(
    ax: Axes,
    origin: tuple[float, float],
    length_mm: float,
    theme: BlueprintTheme,
    *,
    scale: float = 1.0,
    segments: int = 5,
    height: float = 1.0,
) -> Text:
    """Alternating-block scale bar of ``length_mm`` real millimetres, labelled in mm.

    On a drawing axes (data = real mm) keep ``scale = 1``; on the paper axes (data = paper mm)
    pass the drawing scale so the bar is ``length_mm * scale`` paper mm long.
    """
    x0, y0 = origin
    drawn = length_mm * scale
    step = drawn / segments
    for k in range(segments):
        block = Rectangle(
            (x0 + k * step, y0),
            step,
            height,
            facecolor=theme.line if k % 2 == 0 else theme.background,
            edgecolor=theme.line,
            linewidth=DIMENSION_LW,
            zorder=5,
        )
        block.set_gid("scale_bar")
        ax.add_patch(block)
    _text(ax, (x0, y0 - 0.4 * height), "0", theme.line, va="top", gid="scale_bar_text")
    return _text(
        ax,
        (x0 + drawn, y0 - 0.4 * height),
        f"{length_mm:g} mm",
        theme.line,
        va="top",
        gid="scale_bar_text",
    )


def break_lines(
    ax: Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    theme: BlueprintTheme,
    *,
    amplitude: float,
) -> Line2D:
    """Long break line from ``start`` to ``end``: straight, with one zig-zag in the middle."""
    a = np.asarray(start, dtype=float)
    b = np.asarray(end, dtype=float)
    d = b - a
    n = np.array([-d[1], d[0]]) / float(np.hypot(*d))
    fractions = (0.0, 0.4, 0.45, 0.55, 0.6, 1.0)
    offsets = (0.0, 0.0, amplitude, -amplitude, 0.0, 0.0)
    pts = [a + f * d + o * n for f, o in zip(fractions, offsets, strict=True)]
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    line = Line2D(xs, ys, color=theme.line, linewidth=DIMENSION_LW, zorder=6)
    line.set_gid("break_line")
    ax.add_line(line)
    return line
