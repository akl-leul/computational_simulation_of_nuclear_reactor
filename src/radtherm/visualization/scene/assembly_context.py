"""Visual-only 17×17 assembly context around the simulated rod (master prompt §4B.1).

The model is one rod and its subchannel; everything here is context geometry only and is
labelled as such in the scene. Rod positions come from the shared lattice pattern
(:mod:`radtherm.visualization.lattice`), so the 3D context matches blueprint sheet 4.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from dataclasses import dataclass

import pyvista as pv

from radtherm.config import RadthermCase
from radtherm.visualization.blueprint.sheets import (
    GUIDE_TUBE_MAX_PITCH_FRACTION,
    ILLUSTRATIVE_END_CAP_LENGTH_M,
    ILLUSTRATIVE_GUIDE_TUBE_OD_M,
    ILLUSTRATIVE_PLENUM_LENGTH_M,
)
from radtherm.visualization.lattice import (
    LATTICE_SIZE,
    SIMULATED_ROD_DEFAULT,
    LatticeCell,
    lattice_pattern,
)

__all__ = [
    "ASSEMBLY_LABEL",
    "ILLUSTRATIVE_NOZZLE_HEIGHT_M",
    "ILLUSTRATIVE_SPACER_GRID_COUNT",
    "ILLUSTRATIVE_SPACER_GRID_HEIGHT_M",
    "AssemblyContext",
    "build_assembly",
    "lattice_offsets",
    "spacer_grid_positions",
]

ASSEMBLY_LABEL = "assembly context: visual only"
ILLUSTRATIVE_SPACER_GRID_COUNT = 8
ILLUSTRATIVE_SPACER_GRID_HEIGHT_M = 0.040
ILLUSTRATIVE_SPACER_STRAP_M = 0.0005
ILLUSTRATIVE_NOZZLE_HEIGHT_M = 0.090
NOZZLE_CLEARANCE_M = 0.010
"""Axial gap between the rod end caps and the nozzles (illustrative)."""


@dataclass(frozen=True)
class AssemblyContext:
    """Context meshes in display coordinates (simulated rod at the origin).

    Attributes:
        fuel_rods: The other 263 fuel rods, merged.
        guide_tubes: The 24 guide tubes, merged.
        instrument_tube: The central instrument tube.
        spacer_grids: Outer straps of every spacer grid, merged.
        nozzles: Bottom and top nozzle plates, merged.
        fuel_positions: (x, y) of the other fuel rods (m).
        guide_positions: (x, y) of the guide tubes (m).
        instrument_position: (x, y) of the instrument tube (m).
        spacer_z_m: Model z of the spacer-grid mid-planes (m).
        illustrative_spacers: True when the grids are illustrative (no config positions).
    """

    fuel_rods: pv.PolyData
    guide_tubes: pv.PolyData
    instrument_tube: pv.PolyData
    spacer_grids: pv.PolyData
    nozzles: pv.PolyData
    fuel_positions: tuple[tuple[float, float], ...]
    guide_positions: tuple[tuple[float, float], ...]
    instrument_position: tuple[float, float]
    spacer_z_m: tuple[float, ...]
    illustrative_spacers: bool


def lattice_offsets(
    pitch_m: float, simulated_rod: tuple[int, int] = SIMULATED_ROD_DEFAULT
) -> dict[LatticeCell, list[tuple[float, float]]]:
    """(x, y) of every lattice position, grouped by kind, with the simulated rod at (0, 0)."""
    pattern = lattice_pattern(simulated_rod)
    row0, col0 = simulated_rod
    groups: dict[LatticeCell, list[tuple[float, float]]] = {kind: [] for kind in LatticeCell}
    for r in range(LATTICE_SIZE):
        for c in range(LATTICE_SIZE):
            groups[pattern[r][c]].append(((c - col0) * pitch_m, (row0 - r) * pitch_m))
    return groups


def spacer_grid_positions(case: RadthermCase) -> tuple[tuple[float, ...], bool]:
    """Spacer-grid mid-planes (model z, m) and whether they are illustrative.

    The config's ``spacer_grid_positions_m`` are used when given; otherwise
    ``ILLUSTRATIVE_SPACER_GRID_COUNT`` evenly spaced grids.
    """
    configured = case.operating.local_losses.spacer_grid_positions_m
    if configured:
        return tuple(float(z) for z in configured), False
    length = case.geometry.heated_length_m
    n = ILLUSTRATIVE_SPACER_GRID_COUNT
    return tuple((k + 0.5) * length / n for k in range(n)), True


def _rods(
    positions: list[tuple[float, float]],
    radius: float,
    z0: float,
    z1: float,
    resolution: int,
) -> pv.PolyData:
    base = pv.Cylinder(
        center=(0.0, 0.0, (z0 + z1) / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=radius,
        height=z1 - z0,
        resolution=resolution,
    )
    copies = [base.translate((x, y, 0.0), inplace=False) for x, y in positions]
    return pv.merge(copies, merge_points=False) if copies else pv.PolyData()


def _square_frame(
    centre_xy: tuple[float, float], half: float, z0: float, z1: float, wall: float
) -> list[pv.PolyData]:
    cx, cy = centre_xy
    return [
        pv.Box((cx - half, cx + half, cy - half, cy - half + wall, z0, z1)),
        pv.Box((cx - half, cx + half, cy + half - wall, cy + half, z0, z1)),
        pv.Box((cx - half, cx - half + wall, cy - half, cy + half, z0, z1)),
        pv.Box((cx + half - wall, cx + half, cy - half, cy + half, z0, z1)),
    ]


def build_assembly(
    case: RadthermCase,
    *,
    axial_scale: float,
    simulated_rod: tuple[int, int] = SIMULATED_ROD_DEFAULT,
    resolution: int = 24,
) -> AssemblyContext:
    """Context geometry for ``case`` (display z = model z · ``axial_scale``)."""
    g = case.geometry
    p = g.rod_pitch_m
    groups = lattice_offsets(p, simulated_rod)
    cap = ILLUSTRATIVE_END_CAP_LENGTH_M
    z_bottom = -cap * axial_scale
    z_top = (g.heated_length_m + ILLUSTRATIVE_PLENUM_LENGTH_M + cap) * axial_scale
    guide_r = min(ILLUSTRATIVE_GUIDE_TUBE_OD_M, GUIDE_TUBE_MAX_PITCH_FRACTION * p) / 2.0
    fuel = groups[LatticeCell.FUEL]
    guides = groups[LatticeCell.GUIDE_TUBE]
    instrument = groups[LatticeCell.INSTRUMENT_TUBE]

    # Lattice centre relative to the simulated rod (the assembly is centred on (8, 8)).
    row0, col0 = simulated_rod
    mid = (LATTICE_SIZE - 1) / 2.0
    centre = ((mid - col0) * p, (row0 - mid) * p)
    half = LATTICE_SIZE * p / 2.0

    spacer_z, illustrative = spacer_grid_positions(case)
    straps: list[pv.PolyData] = []
    h = ILLUSTRATIVE_SPACER_GRID_HEIGHT_M * axial_scale
    for z in spacer_z:
        zc = z * axial_scale
        straps += _square_frame(centre, half, zc - h / 2.0, zc + h / 2.0,
                                ILLUSTRATIVE_SPACER_STRAP_M)  # fmt: skip
    nozzle_h = ILLUSTRATIVE_NOZZLE_HEIGHT_M * axial_scale
    gap = NOZZLE_CLEARANCE_M * axial_scale
    cx, cy = centre
    nozzles = [
        pv.Box((cx - half, cx + half, cy - half, cy + half,
                z_bottom - gap - nozzle_h, z_bottom - gap)),
        pv.Box((cx - half, cx + half, cy - half, cy + half, z_top + gap, z_top + gap + nozzle_h)),
    ]  # fmt: skip
    return AssemblyContext(
        fuel_rods=_rods(fuel, g.clad_outer_radius_m, z_bottom, z_top, resolution),
        guide_tubes=_rods(guides, guide_r, z_bottom, z_top + gap, resolution),
        instrument_tube=_rods(instrument, guide_r, z_bottom, z_top + gap, resolution),
        spacer_grids=pv.merge(straps, merge_points=False) if straps else pv.PolyData(),
        nozzles=pv.merge(nozzles, merge_points=False),
        fuel_positions=tuple(fuel),
        guide_positions=tuple(guides),
        instrument_position=instrument[0],
        spacer_z_m=spacer_z,
        illustrative_spacers=illustrative,
    )
