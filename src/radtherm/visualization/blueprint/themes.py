"""Drawing themes: classic blueprint, white paper and dark (master prompt §4B.2).

A theme is passed to every sheet function; there is no global state.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["BLUEPRINT", "DARK", "PAPER", "THEMES", "BlueprintTheme", "get_theme"]


@dataclass(frozen=True)
class BlueprintTheme:
    """Colours of one drawing theme.

    Attributes:
        name: Identifier (``blueprint``, ``paper``, ``dark``).
        background: Sheet background.
        line: Outlines, title block and text.
        accent: Highlights (simulated rod, flow arrows, the educational notice).
        dimension: Dimension lines and their text.
        hatch: Hatch line colour.
        hatch_alpha: Opacity of the hatch lines.
        grid: Draw the fine drafting grid.
        grid_color: Grid line colour.
        grid_spacing_mm: Grid spacing on paper (mm).
    """

    name: str
    background: str
    line: str
    accent: str
    dimension: str
    hatch: str
    hatch_alpha: float
    grid: bool
    grid_color: str
    grid_spacing_mm: float = 5.0


BLUEPRINT = BlueprintTheme(
    name="blueprint",
    background="#0B3D91",
    line="#FFFFFF",
    accent="#FFD166",
    dimension="#7FDBFF",
    hatch="#FFFFFF",
    hatch_alpha=0.6,
    grid=True,
    grid_color="#3A68B4",
)
PAPER = BlueprintTheme(
    name="paper",
    background="#FFFFFF",
    line="#000000",
    accent="#D55E00",
    dimension="#000000",
    hatch="#000000",
    hatch_alpha=0.8,
    grid=False,
    grid_color="#DDDDDD",
)
DARK = BlueprintTheme(
    name="dark",
    background="#1E1E1E",
    line="#E0E0E0",
    accent="#E69F00",
    dimension="#56B4E9",
    hatch="#E0E0E0",
    hatch_alpha=0.6,
    grid=False,
    grid_color="#333333",
)
THEMES: dict[str, BlueprintTheme] = {t.name: t for t in (BLUEPRINT, PAPER, DARK)}


def get_theme(name: str) -> BlueprintTheme:
    """Theme by name.

    Raises:
        ValueError: For an unknown name.
    """
    try:
        return THEMES[name]
    except KeyError:
        raise ValueError(f"unknown theme {name!r}; choose one of {sorted(THEMES)}") from None
