"""Shared figure style: colour-blind-safe palette, colour roles, colormap, units and sizes.

Lines use the Okabe–Ito palette (Okabe & Ito, "Color Universal Design", 2008), which stays
distinguishable for the common colour vision deficiencies. Each physical quantity has a fixed
colour *role*, so it looks the same in every figure; line styles and markers also differ, so the
plots stay readable in greyscale. Heat maps use ``inferno`` (perceptually uniform, matching the
planned 3D thermal colormap).

Temperatures are kelvin internally and shown in °C by default (master prompt §2.4); the
conversion happens here, at the display boundary, through :mod:`radtherm.utils.units`.

All figures are built with the object-oriented API (``matplotlib.figure.Figure``): no pyplot,
no global state, nothing is shown.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.typing import ArrayLike, NDArray

from radtherm.utils.units import kelvin_to_celsius_array

__all__ = [
    "COLORMAP",
    "DPI",
    "FIGURE_SIZES_IN",
    "OKABE_ITO",
    "ROLES",
    "TemperatureUnit",
    "line_style",
    "new_figure",
    "save_png",
    "style_axes",
]

FloatArray = NDArray[np.float64]

OKABE_ITO: dict[str, str] = {
    "black": "#000000",
    "orange": "#E69F00",
    "sky_blue": "#56B4E9",
    "bluish_green": "#009E73",
    "yellow": "#F0E442",
    "blue": "#0072B2",
    "vermillion": "#D55E00",
    "reddish_purple": "#CC79A7",
}
"""The eight Okabe–Ito colours (hex)."""

GREY = "#7F7F7F"

ROLES: dict[str, dict[str, Any]] = {
    "fuel": {"color": OKABE_ITO["vermillion"], "linestyle": "-", "marker": "o"},
    "clad": {"color": OKABE_ITO["blue"], "linestyle": "-", "marker": "s"},
    "wall": {"color": OKABE_ITO["bluish_green"], "linestyle": "--", "marker": "^"},
    "coolant": {"color": OKABE_ITO["sky_blue"], "linestyle": "-.", "marker": "v"},
    "saturation": {"color": OKABE_ITO["black"], "linestyle": "--", "marker": ""},
    "power": {"color": OKABE_ITO["orange"], "linestyle": "-", "marker": "D"},
    "flow": {"color": OKABE_ITO["reddish_purple"], "linestyle": "-", "marker": "P"},
    "reference": {"color": GREY, "linestyle": ":", "marker": ""},
}
"""Fixed colour, line style and marker per physical quantity."""

COLORMAP = "inferno"
DPI = 120
FIGURE_SIZES_IN: dict[str, tuple[float, float]] = {
    "single": (6.4, 4.8),
    "wide": (11.0, 4.6),
    "tall": (7.0, 8.5),
    "grid": (10.0, 8.0),
    "map": (6.0, 7.0),
}
FONT_SIZES = {"title": 11, "label": 10, "tick": 9, "legend": 8}
GRID_ALPHA = 0.3
MARK_EVERY = 5  # one marker every n points on long axial lines


class TemperatureUnit(StrEnum):
    """Display unit for temperatures (data stay in kelvin)."""

    CELSIUS = "°C"
    KELVIN = "K"

    def convert(self, temp_K: ArrayLike) -> FloatArray:
        """Kelvin → this unit."""
        t = np.asarray(temp_K, dtype=np.float64)
        return t if self is TemperatureUnit.KELVIN else kelvin_to_celsius_array(t)

    def label(self, name: str = "T") -> str:
        """Axis label, e.g. ``"T (°C)"``."""
        return f"{name} ({self.value})"


def line_style(
    role: str, *, markevery: int | None = MARK_EVERY, **overrides: Any
) -> dict[str, Any]:
    """Keyword arguments for ``Axes.plot`` for a colour role (overrides win)."""
    style = dict(ROLES[role])
    if style["marker"] and markevery is not None:
        style["markevery"] = markevery
    style.update(overrides)
    return style


def new_figure(kind: str = "single", size_in: tuple[float, float] | None = None) -> Figure:
    """A constrained-layout Figure of a standard size (or ``size_in``)."""
    fig = Figure(figsize=size_in or FIGURE_SIZES_IN[kind], layout="constrained", dpi=DPI)
    return fig


def style_axes(
    ax: Axes,
    *,
    xlabel: str,
    ylabel: str,
    title: str | None = None,
    legend: bool = False,
) -> Axes:
    """Labels with units, font sizes, light grid and an optional legend."""
    ax.set_xlabel(xlabel, fontsize=FONT_SIZES["label"])
    ax.set_ylabel(ylabel, fontsize=FONT_SIZES["label"])
    if title:
        ax.set_title(title, fontsize=FONT_SIZES["title"])
    ax.tick_params(labelsize=FONT_SIZES["tick"])
    ax.grid(True, alpha=GRID_ALPHA)
    if legend:
        ax.legend(fontsize=FONT_SIZES["legend"])
    return ax


def save_png(fig: Figure, path: Path) -> Path:
    """Write ``fig`` as PNG (fixed dpi, no software metadata) and return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    FigureCanvasAgg(fig)
    fig.savefig(path, dpi=DPI, metadata={"Software": None})
    return path
