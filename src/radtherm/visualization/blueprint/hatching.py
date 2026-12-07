"""ISO-style material hatching: one distinct pattern per material.

Each material region is drawn twice: a hatched fill (opaque background colour, so it masks what
lies below) and a crisp outline. The fill carries ``gid = "material:<NAME>"`` so tests and the
GUI can find it.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum

from matplotlib.axes import Axes
from matplotlib.colors import to_rgba
from matplotlib.patches import Patch

from radtherm.visualization.blueprint.themes import BlueprintTheme

__all__ = ["HATCHES", "Material", "hatched_patch"]

OUTLINE_WIDTH = 0.9


class Material(StrEnum):
    """Materials drawn on the sheets (value = label text)."""

    UO2 = "UO₂"
    ZIRCALOY = "Zircaloy"
    WATER = "water"
    GAS = "He gap"


HATCHES: dict[Material, str] = {
    Material.UO2: "////",
    Material.ZIRCALOY: "xxxx",
    Material.WATER: "...",
    Material.GAS: "",
}
"""Hatch pattern per material (the gas gap is left blank)."""


def hatched_patch(
    ax: Axes,
    make: Callable[[], Patch],
    material: Material,
    theme: BlueprintTheme,
    *,
    outline: bool = True,
    zorder: float = 1.0,
) -> Patch:
    """Add a hatched region built by ``make`` (called once per layer); return the fill patch."""
    fill = make()
    fill.set_facecolor(theme.background)
    fill.set_edgecolor("none")
    fill.set_linewidth(0.0)
    fill.set_hatch(HATCHES[material])
    fill.set_hatchcolor(to_rgba(theme.hatch, theme.hatch_alpha))
    fill.set_gid(f"material:{material.name}")
    fill.set_zorder(zorder)
    ax.add_patch(fill)
    if outline:
        edge = make()
        edge.set_facecolor("none")
        edge.set_edgecolor(theme.line)
        edge.set_linewidth(OUTLINE_WIDTH)
        edge.set_zorder(zorder + 0.1)
        ax.add_patch(edge)
    return fill
