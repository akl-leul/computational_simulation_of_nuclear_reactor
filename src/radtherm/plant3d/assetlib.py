"""Generators for the plant's 3D assets ("assets as code", PLAN §6).

Every generator takes a level of detail ``d`` (0 = finest, 2 = coarsest) and returns the asset's
nodes. Geometry is parametric (lathe, shell, tube, extrude, strut), Z up, metres, origin at the
centre of the base. Cutaways are built by construction (a partial sweep with capped cut faces),
never by boolean operations.

Nodes are named ``<part>.<material>``. Parts other than ``static`` are moved by the 3D world at
run time (``rotor`` turns, ``head`` lifts for the cutaway, ``cutaway`` swaps with ``shell``).

Dimensions are **generic and illustrative** (a typical 4-loop PWR's proportions); they do not
replicate any real plant.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from radtherm.plant3d.meshgen import (
    Material,
    Mesh,
    MeshNode,
    box,
    cylinder,
    extrude,
    heightfield,
    lathe,
    merge,
    rotation,
    shell,
    strut,
    tube,
)

__all__ = [
    "GENERATORS",
    "LEGS",
    "LEVELS",
    "LOOP_RCP_BASE_Z",
    "LOOP_RCP_XY",
    "LOOP_SG_BASE_Z",
    "LOOP_SG_XY",
    "MATERIALS",
    "NOZZLE_Z",
    "Parts",
    "build_lods",
    "loop_leg_paths",
]

LEVELS = 3

# Sizes shared by the meshes and the walk colliders (layout.walk_world), metres.
SITE_PAD_SIZE = (360.0, 260.0)
SITE_PAD_CENTRE = (20.0, 0.0)
CONTAINMENT_R = 22.0
CONTAINMENT_WALL = 1.2
CONTAINMENT_CYL_H = 46.0
BUILDING_SIZES = {
    "turbine_hall": (90.0, 36.0, 30.0),
    "auxiliary_building": (50.0, 30.0, 22.0),
    "fuel_building": (40.0, 22.0, 26.0),
}
"""Length (local x), width (local y), wall height."""
TOWER_BASE_R = 50.0
TOWER_H = 140.0
CONDENSER_SIZE = (10.0, 7.0, 6.0)
"""Levels of detail per asset (LOD0 finest)."""
CUT_START_DEG = 295.0
CUT_SWEEP_DEG = 270.0
"""Cutaways keep 295° … 205° (through 0°): the open quadrant is centred on azimuth 250°, the
direction the inside-zone cameras look from (between loop 3's hot leg and loop 4's pump)."""

# --------------------------------------------------------------------------- materials
# Linear base colours; metallic / roughness per glTF metallic-roughness.
MATERIALS: dict[str, Material] = {
    m.name: m
    for m in (
        Material("concrete", (0.60, 0.60, 0.58, 1.0), 0.0, 0.88, texture="concrete", tile_m=8.0),
        Material(
            "concrete_dark", (0.42, 0.42, 0.41, 1.0), 0.0, 0.92, texture="concrete", tile_m=8.0
        ),
        Material("ground", (0.20, 0.28, 0.14, 1.0), 0.0, 0.95, texture="grass", tile_m=40.0),
        Material("asphalt", (0.09, 0.09, 0.10, 1.0), 0.0, 0.85, texture="asphalt", tile_m=16.0),
        Material("steel", (0.56, 0.57, 0.58, 1.0), 0.9, 0.38, texture="brushed", tile_m=1.5),
        Material("stainless", (0.70, 0.71, 0.72, 1.0), 1.0, 0.28, texture="brushed", tile_m=1.0),
        Material("carbon_steel", (0.30, 0.31, 0.32, 1.0), 0.8, 0.55, texture="mottled", tile_m=2.0),
        Material("paint_green", (0.18, 0.38, 0.26, 1.0), 0.1, 0.5, texture="painted", tile_m=2.0),
        Material("paint_grey", (0.45, 0.48, 0.50, 1.0), 0.1, 0.5, texture="painted", tile_m=2.0),
        Material("paint_blue", (0.12, 0.25, 0.48, 1.0), 0.1, 0.45, texture="painted", tile_m=2.0),
        Material("paint_yellow", (0.85, 0.65, 0.08, 1.0), 0.1, 0.5, texture="painted", tile_m=1.0),
        Material("cladding", (0.75, 0.76, 0.78, 1.0), 0.6, 0.45, texture="cladding", tile_m=2.0),
        Material("roof", (0.32, 0.34, 0.36, 1.0), 0.5, 0.6, texture="roof", tile_m=2.4),
        Material("zircaloy", (0.70, 0.72, 0.74, 1.0), 0.8, 0.3, texture="brushed", tile_m=0.5),
        Material("inconel", (0.62, 0.60, 0.55, 1.0), 0.9, 0.35, texture="brushed", tile_m=0.5),
        Material("copper", (0.80, 0.45, 0.25, 1.0), 1.0, 0.35, texture="brushed", tile_m=1.0),
        Material(
            "insulation", (0.80, 0.81, 0.80, 1.0), 0.7, 0.45, texture="insulation", tile_m=1.0
        ),
        Material("glass", (0.45, 0.60, 0.70, 0.35), 0.0, 0.05),
        Material("screen", (0.05, 0.08, 0.10, 1.0), 0.0, 0.2, emissive=(0.05, 0.25, 0.35)),
        Material("panel", (0.70, 0.72, 0.70, 1.0), 0.1, 0.6, texture="painted", tile_m=2.0),
        Material("rubber", (0.04, 0.04, 0.04, 1.0), 0.0, 0.9),
        Material("grating", (0.40, 0.40, 0.38, 1.0), 0.9, 0.6, texture="grating", tile_m=0.3),
        Material("vapour", (0.92, 0.93, 0.95, 0.35), 0.0, 1.0),
        Material("beacon_red", (0.8, 0.05, 0.03, 1.0), 0.0, 0.4, emissive=(0.6, 0.0, 0.0)),
        Material("water", (0.10, 0.35, 0.65, 0.55), 0.0, 0.05),
    )
}
"""The asset palette. Textured materials name a recipe of :mod:`radtherm.plant3d.textures`;
their factors are the mean values the textures are built from."""


def _m(name: str) -> Material:
    return MATERIALS[name]


@dataclass
class Parts:
    """Collects meshes by (part, material) and merges them into one node each (fewer draws)."""

    meshes: dict[tuple[str, str], list[Mesh]] = field(default_factory=dict)

    def add(self, mesh: Mesh, material: str, part: str = "static") -> None:
        """Add ``mesh`` to ``part`` with ``material``."""
        if material not in MATERIALS:
            raise KeyError(f"unknown material {material!r}")
        self.meshes.setdefault((part, material), []).append(mesh)

    def nodes(self) -> list[MeshNode]:
        """One node per (part, material), named ``part.material``."""
        return [
            MeshNode(f"{part}.{mat}", merge(ms), _m(mat), extras={"part": part})
            for (part, mat), ms in self.meshes.items()
        ]


def _lv(d: int, *values: int) -> int:
    return values[min(d, len(values) - 1)]


def _arc(r: float, z0: float, a0: float, a1: float, n: int) -> list[tuple[float, float]]:
    """Profile points on a circular arc centred on the axis at height z0 (angles in rad)."""
    return [(r * math.cos(a), z0 + r * math.sin(a)) for a in np.linspace(a0, a1, n)]


def _ellipse(
    r: float, h: float, z0: float, n: int, *, top: bool = True
) -> list[tuple[float, float]]:
    """Quarter ellipse from the equator (radius r) to the pole, h high (dish heads)."""
    angles = np.linspace(0.0, math.pi / 2.0, n)
    s = 1.0 if top else -1.0
    return [(r * math.cos(a), z0 + s * h * math.sin(a)) for a in angles]


def _ring_positions(n: int, radius: float, phase_deg: float = 0.0) -> list[tuple[float, float]]:
    return [
        (
            radius * math.cos(math.radians(phase_deg + 360.0 * k / n)),
            radius * math.sin(math.radians(phase_deg + 360.0 * k / n)),
        )
        for k in range(n)
    ]


def _horizontal_cylinder(
    radius: float, length: float, seg: int, centre: tuple[float, float, float], axis: str = "x"
) -> Mesh:
    """A cylinder lying along x or y, centred at ``centre``."""
    c = cylinder(radius, length, seg).translated((0.0, 0.0, -length / 2.0))
    rot = rotation("y", 90.0) if axis == "x" else rotation("x", -90.0)
    return c.transformed(rot, centre)


# --------------------------------------------------------------------------- site
def terrain(d: int) -> list[MeshNode]:
    """Site terrain 600 m square, gently rolling, flat pad at the plant (illustrative)."""
    cells = _lv(d, 172, 86, 44)
    size = 600.0
    xs = np.linspace(-size / 2.0, size / 2.0, cells + 1)
    gx, gy = np.meshgrid(xs, xs)
    r = np.hypot(gx, gy)
    hills = 3.0 * np.sin(gx / 47.0) * np.cos(gy / 61.0) + 2.0 * np.sin((gx + gy) / 83.0)
    pad = np.clip((r - 180.0) / 80.0, 0.0, 1.0)  # flat inside 180 m, blends out by 260 m
    p = Parts()
    p.add(heightfield(size, cells, hills * pad - 0.05), "ground")
    p.add(box((*SITE_PAD_SIZE, 0.1), (*SITE_PAD_CENTRE, 0.0)), "asphalt")
    return p.nodes()


def containment(d: int) -> list[MeshNode]:
    """Containment: cylinder + hemispherical dome, 1.2 m wall; a quarter-cut cutaway variant."""
    seg = _lv(d, 64, 28, 12)
    nd = _lv(d, 16, 7, 3)
    r_out, wall, h_cyl = CONTAINMENT_R, CONTAINMENT_WALL, CONTAINMENT_CYL_H
    outer = [(r_out, 0.0), *_arc(r_out, h_cyl, 0.0, math.pi / 2.0, nd)]
    inner = [(r_out - wall, 0.0), *_arc(r_out - wall, h_cyl, 0.0, math.pi / 2.0, nd)]
    p = Parts()
    p.add(shell(outer, inner, seg), "concrete", "shell")
    p.add(
        shell(outer, inner, seg, start_deg=CUT_START_DEG, sweep_deg=CUT_SWEEP_DEG),
        "concrete",
        "cutaway",
    )
    p.add(cylinder(r_out + 2.0, 1.5, seg).translated((0.0, 0.0, -1.5)), "concrete_dark")
    p.add(box((6.0, 3.0, 7.0), (0.0, -r_out - 1.0, 4.5)), "concrete_dark")  # equipment hatch
    p.add(box((4.5, 0.3, 5.0), (0.0, -r_out - 2.6, 4.5)), "paint_grey")
    return p.nodes()


def _building(
    length: float, width: float, height: float, d: int, *, roof: str = "roof", gable: float = 0.0
) -> Parts:
    p = Parts()
    p.add(box((length, width, height), (0.0, 0.0, height / 2.0)), "cladding")
    if gable > 0.0:
        prof = [(-width / 2.0, 0.0), (width / 2.0, 0.0), (0.0, gable)]
        prism = extrude(prof, length).transformed(rotation("y", 90.0) @ rotation("z", 90.0))
        p.add(prism.translated((-length / 2.0, 0.0, height)), roof)
    else:
        p.add(box((length + 0.6, width + 0.6, 0.6), (0.0, 0.0, height + 0.3)), roof)
    bands = _lv(d, 3, 1, 0)
    for k in range(bands):
        z = height * (k + 1) / (bands + 1)
        for side in (-1.0, 1.0):
            p.add(box((length * 0.9, 0.2, 1.2), (0.0, side * (width / 2.0 + 0.05), z)), "glass")
    if d < 2:
        n_ribs = _lv(d, 24, 8)
        for k in range(n_ribs):
            x = -length / 2.0 + length * (k + 0.5) / n_ribs
            for side in (-1.0, 1.0):
                p.add(
                    box((0.4, 0.3, height), (x, side * (width / 2.0 + 0.15), height / 2.0)),
                    "paint_grey",
                )
    return p


def turbine_hall(d: int) -> list[MeshNode]:
    """Turbine hall shell (the turbine set is a separate asset inside it)."""
    p = _building(*BUILDING_SIZES["turbine_hall"], d, gable=4.0)
    p.add(box((8.0, 0.4, 10.0), (-30.0, -18.25, 5.0)), "paint_grey")  # truck door
    return p.nodes()


def auxiliary_building(d: int) -> list[MeshNode]:
    """Auxiliary building with a vent stack."""
    p = _building(*BUILDING_SIZES["auxiliary_building"], d)
    seg = _lv(d, 32, 12, 6)
    p.add(
        lathe([(1.6, 0.0), (1.2, 60.0), (0.0, 60.0)], seg).translated((20.0, 10.0, 0.0)),
        "paint_grey",
    )
    return p.nodes()


def fuel_building(d: int) -> list[MeshNode]:
    """Fuel building (spent-fuel pool hall)."""
    p = _building(*BUILDING_SIZES["fuel_building"], d, gable=3.0)
    return p.nodes()


def cooling_tower(d: int) -> list[MeshNode]:
    """Natural-draft cooling tower: hyperboloid shell on a ring of inclined legs."""
    seg = _lv(d, 96, 48, 20)
    nz = _lv(d, 16, 8, 4)
    h, r_base, r_throat, r_top, z_throat = TOWER_H, TOWER_BASE_R, 30.0, 33.0, 105.0
    z_leg = 9.0

    def radius(z: float) -> float:
        if z <= z_throat:
            t = (z_throat - z) / (z_throat - z_leg)
            return float(r_throat + (r_base - r_throat) * t**1.6)
        t = (z - z_throat) / (h - z_throat)
        return float(r_throat + (r_top - r_throat) * t**1.6)

    zs = np.linspace(z_leg, h, nz)
    outer = [(radius(z), z) for z in zs]
    inner = [(r - 0.6, z) for r, z in outer]
    p = Parts()
    p.add(shell(outer, inner, seg), "concrete")
    legs = _lv(d, 40, 20, 0)
    for k in range(legs):
        a = 2.0 * math.pi * k / legs
        b = a + math.pi / legs
        top = (r_base * math.cos(b), r_base * math.sin(b), z_leg)
        p.add(
            strut((r_base * 1.04 * math.cos(a), r_base * 1.04 * math.sin(a), 0.0), top, 0.9),
            "concrete",
        )
    if d == 2:
        p.add(lathe([(r_base, 0.0), (r_base, z_leg)], seg), "concrete_dark")
    p.add(cylinder(r_base + 4.0, 0.4, seg), "concrete_dark")  # basin
    return p.nodes()


def transformer(d: int) -> list[MeshNode]:
    """Main transformer: tank, radiator banks, HV bushings."""
    p = Parts()
    p.add(box((8.0, 4.0, 5.0), (0.0, 0.0, 2.5)), "paint_grey")
    p.add(box((9.0, 5.0, 0.6), (0.0, 0.0, 0.3)), "concrete_dark")
    fins = _lv(d, 16, 6, 0)
    for side in (-1.0, 1.0):
        for k in range(fins):
            x = -3.5 + 7.0 * (k + 0.5) / fins
            p.add(box((0.12, 1.2, 4.0), (x, side * 2.7, 2.6)), "paint_grey")
        if d == 2:
            p.add(box((7.0, 1.2, 4.0), (0.0, side * 2.7, 2.6)), "paint_grey")
    seg = _lv(d, 16, 8, 4)
    sheds = _lv(d, 8, 3, 1)
    for k in range(3):
        x = -2.5 + 2.5 * k
        prof = [(0.25, 0.0)]
        for j in range(sheds):
            z = 0.3 + 2.4 * j / sheds
            prof += [(0.25, z), (0.45, z + 0.1), (0.25, z + 0.2)]
        prof += [(0.2, 2.8), (0.0, 2.8)]
        p.add(lathe(prof, seg).translated((x, 0.0, 5.0)), "paint_grey")
    return p.nodes()


def pylon(d: int) -> list[MeshNode]:
    """Lattice transmission pylon, 40 m, three cross-arms."""
    p = Parts()
    h = 40.0
    levels = _lv(d, 10, 5, 2)
    w = 0.25 if d < 2 else 0.6

    def half_width(z: float) -> float:
        return 4.0 - 2.8 * z / h

    corners = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    zs = np.linspace(0.0, h, levels + 1)
    for sx, sy in corners:
        for z0, z1 in itertools.pairwise(zs):
            a, b = half_width(z0), half_width(z1)
            p.add(strut((sx * a, sy * a, z0), (sx * b, sy * b, z1), w), "steel")
    if d < 2:
        for z0, z1 in itertools.pairwise(zs):
            a, b = half_width(z0), half_width(z1)
            for k in range(4):
                (sx0, sy0), (sx1, sy1) = corners[k], corners[(k + 1) % 4]
                p.add(strut((sx0 * a, sy0 * a, z0), (sx1 * b, sy1 * b, z1), 0.12), "steel")
                if d == 0:
                    p.add(strut((sx1 * a, sy1 * a, z0), (sx0 * b, sy0 * b, z1), 0.12), "steel")
    for k, z in enumerate((28.0, 33.0, 38.0)):
        span = 7.0 - k
        p.add(box((2.0 * span, 0.6, 0.6), (0.0, 0.0, z)), "steel")
        if d < 2:
            for side in (-1.0, 1.0):
                p.add(cylinder(0.12, 1.8, 6).translated((side * span, 0.0, z - 2.1)), "paint_grey")
    return p.nodes()


def line_span(d: int) -> list[MeshNode]:
    """Three conductors sagging over a 120 m span (catenary), between two pylons along +x."""
    n = _lv(d, 40, 14, 4)
    seg = _lv(d, 6, 4, 3)
    span, sag = 120.0, 6.0
    p = Parts()
    xs = np.linspace(0.0, span, n)
    shape = 1.0 - ((xs - span / 2.0) / (span / 2.0)) ** 2  # parabola ≈ shallow catenary
    for k, z in enumerate((25.9, 30.9, 35.9)):
        arm = 7.0 - k
        for side in (-1.0, 1.0):
            pts = np.column_stack([xs, np.full(n, side * arm), z - sag * shape])
            p.add(tube(pts, 0.03, seg, capped=False), "steel")
    return p.nodes()


# --------------------------------------------------------------------------- nuclear island
VESSEL_R_IN = 2.2
VESSEL_WALL = 0.22
VESSEL_H = 12.0
NOZZLE_Z = 9.5

# Loop layout in loop-local coordinates (vessel axis at the origin, loop along +x). The 3D world
# places the steam generator and the pump of each loop at these points so the pipes meet them.
LOOP_SG_XY = (10.0, 0.0)
"""SG axis (m)."""
LOOP_SG_BASE_Z = NOZZLE_Z - 1.0 - (2.0 - 0.9)
"""SG local origin height: its primary nozzles (local z = 1.1) meet the legs at NOZZLE_Z - 1."""
LOOP_RCP_XY = (6.5, -4.0)
"""Pump axis (m); the pump is turned 180° about Z so its discharge points at the vessel."""
LOOP_RCP_BASE_Z = NOZZLE_Z
"""Pump local origin height: suction (local z = -0.8) meets the crossover leg."""
RCP_DISCHARGE_REACH = 2.25
"""Distance from the pump axis to the end of its discharge nozzle (m)."""


def reactor_vessel(d: int) -> list[MeshNode]:
    """Reactor pressure vessel, core barrel and closure head (CRDMs are instanced separately).

    Parts: ``shell`` / ``cutaway`` (vessel + barrel, whole or 270° cut), ``head`` (closure head,
    lifted in the cutaway view) and ``static`` (nozzles, flange).
    """
    seg = _lv(d, 72, 32, 14)
    nd = _lv(d, 12, 6, 3)
    ri, ro = VESSEL_R_IN, VESSEL_R_IN + VESSEL_WALL
    bottom_o = list(reversed(_ellipse(ro, ro * 0.9, 2.0, nd, top=False)))
    bottom_i = list(reversed(_ellipse(ri, ri * 0.9, 2.0, nd, top=False)))
    outer = [(0.0, 2.0 - ro * 0.9), *bottom_o[1:], (ro, VESSEL_H)]
    inner = [(0.0, 2.0 - ri * 0.9), *bottom_i[1:], (ri, VESSEL_H)]
    p = Parts()
    for part, kw in (
        ("shell", {}),
        ("cutaway", {"start_deg": CUT_START_DEG, "sweep_deg": CUT_SWEEP_DEG}),
    ):
        p.add(shell(outer, inner, seg, **kw), "carbon_steel", part)
        barrel_o = [(1.85, 1.5), (1.85, VESSEL_H - 0.3)]
        barrel_i = [(1.78, 1.5), (1.78, VESSEL_H - 0.3)]
        p.add(shell(barrel_o, barrel_i, seg, **kw), "stainless", part)
    p.add(
        shell(
            [(ro + 0.25, VESSEL_H - 0.6), (ro + 0.25, VESSEL_H)],
            [(ri, VESSEL_H - 0.6), (ri, VESSEL_H)],
            seg,
        ),
        "carbon_steel",
    )  # flange
    head_o = _ellipse(ro + 0.25, 1.6, VESSEL_H, nd)
    head_i = _ellipse(ri, 1.4, VESSEL_H, nd)
    p.add(shell(head_o, head_i, seg), "carbon_steel", "head")
    nseg = _lv(d, 24, 12, 6)
    for k in range(4):  # hot-leg nozzle at the loop angle, cold-leg nozzle 22.5° before it
        for ang in (45.0 + 90.0 * k, 22.5 + 90.0 * k):
            a = math.radians(ang)
            start = (0.92 * ro * math.cos(a), 0.92 * ro * math.sin(a), NOZZLE_Z)
            noz = cylinder(0.55, 1.2, nseg).transformed(rotation("z", ang) @ rotation("y", 90.0))
            p.add(noz.translated(start), "carbon_steel")
    return p.nodes()


def crdm(d: int) -> list[MeshNode]:
    """One control-rod drive mechanism housing (instanced on the closure head)."""
    seg = _lv(d, 16, 8, 4)
    p = Parts()
    p.add(cylinder(0.08, 5.0, seg), "stainless")
    if d < 2:
        p.add(cylinder(0.16, 1.2, seg).translated((0.0, 0.0, 2.0)), "paint_grey")
        p.add(cylinder(0.11, 0.3, seg).translated((0.0, 0.0, 5.0)), "stainless")
    return p.nodes()


ASSEMBLY_PITCH = 0.215
ROD_PITCH = 0.0126
ROD_R = 0.00475
ACTIVE_H = 3.66
GUIDE_POSITIONS = {
    (2, 5), (2, 8), (2, 11), (3, 3), (3, 13), (5, 2), (5, 5), (5, 8), (5, 11), (5, 14),
    (8, 2), (8, 5), (8, 8), (8, 11), (8, 14), (11, 2), (11, 5), (11, 8), (11, 11), (11, 14),
    (13, 3), (13, 13), (14, 5), (14, 8), (14, 11),
}  # fmt: skip
"""24 guide tubes + 1 instrument tube of a 17 x 17 lattice (generic layout)."""


def fuel_assembly(d: int) -> list[MeshNode]:
    """17 x 17 fuel assembly: 264 rods, 25 tubes, spacer grids, nozzles (LOD2: a box)."""
    p = Parts()
    total_h = ACTIVE_H + 0.4
    half = ASSEMBLY_PITCH / 2.0 - 0.002
    if d == 2:
        p.add(box((2 * half, 2 * half, total_h), (0.0, 0.0, total_h / 2.0)), "zircaloy")
        return p.nodes()
    seg = _lv(d, 6, 3)
    rods, tubes = [], []
    for i in range(17):
        for j in range(17):
            x, y = (i - 8) * ROD_PITCH, (j - 8) * ROD_PITCH
            if d == 1 and (i % 2 or j % 2):
                continue  # LOD1 shows every other rod: same outline, quarter of the triangles
            if (i, j) in GUIDE_POSITIONS:
                tubes.append(
                    cylinder(ROD_R * 1.3, total_h - 0.2, seg, capped=False).translated((x, y, 0.15))
                )
            else:
                rods.append(cylinder(ROD_R, ACTIVE_H, seg, capped=False).translated((x, y, 0.2)))
    p.add(merge(rods), "zircaloy")
    if tubes:
        p.add(merge(tubes), "zircaloy")
    grids = _lv(d, 8, 4)
    strap = 2 * half
    for k in range(grids):
        z = 0.3 + (ACTIVE_H - 0.2) * k / (grids - 1)
        if d == 0:
            for i in range(18):
                off = (i - 8.5) * ROD_PITCH
                p.add(box((strap, 0.0006, 0.04), (0.0, off, z)), "inconel")
                p.add(box((0.0006, strap, 0.04), (off, 0.0, z)), "inconel")
        else:
            for side in range(4):
                rot = rotation("z", 90.0 * side)
                p.add(box((strap, 0.002, 0.04), (0.0, half, z)).transformed(rot), "inconel")
    for z0, h in ((0.0, 0.1), (total_h - 0.15, 0.15)):
        p.add(box((2 * half, 2 * half, h), (0.0, 0.0, z0 + h / 2.0)), "stainless")
    return p.nodes()


def fuel_rod(d: int) -> list[MeshNode]:
    """One fuel rod (zoom level 4): cladding with end plugs, 3.85 m (scale 1)."""
    seg = _lv(d, 48, 16, 6)
    r = ROD_R
    prof = [(0.0, 0.0), (r * 0.6, 0.0), (r, 0.006), (r, 3.85 - 0.006), (r * 0.6, 3.85), (0.0, 3.85)]
    p = Parts()
    p.add(lathe(prof, seg), "zircaloy")
    if d == 0:
        for z in (0.0, 3.85 - 0.02):
            p.add(cylinder(r * 1.01, 0.02, seg).translated((0.0, 0.0, z)), "stainless")
    return p.nodes()


def steam_generator(d: int) -> list[MeshNode]:
    """Vertical U-tube steam generator, ~21 m: shell (whole or 270° cut), tubes, separators."""
    seg = _lv(d, 64, 28, 12)
    nd = _lv(d, 10, 5, 3)
    r_low, r_up, wall = 1.7, 2.25, 0.09
    z_ts, z_cone0, z_cone1, z_top = 2.0, 12.0, 13.5, 19.0
    head_o = list(reversed(_ellipse(r_low, 1.5, z_ts, nd, top=False)))
    head_i = list(reversed(_ellipse(r_low - wall, 1.5 - wall, z_ts, nd, top=False)))
    dome_o = _ellipse(r_up, 1.6, z_top, nd)
    dome_i = _ellipse(r_up - wall, 1.6 - wall, z_top, nd)
    outer = [*head_o, (r_low, z_cone0), (r_up, z_cone1), *dome_o]
    inner = [*head_i, (r_low - wall, z_cone0), (r_up - wall, z_cone1), *dome_i]
    p = Parts()
    p.add(shell(outer, inner, seg), "paint_grey", "shell")
    p.add(
        shell(outer, inner, seg, start_deg=CUT_START_DEG, sweep_deg=CUT_SWEEP_DEG),
        "paint_grey",
        "cutaway",
    )
    p.add(cylinder(r_low - wall, 0.5, seg).translated((0.0, 0.0, z_ts - 0.5)), "carbon_steel")
    # U-tube bundle in the cut quadrant's view plane: rows of nested U-bends
    rows = _lv(d, 14, 6, 2)
    tube_seg = _lv(d, 8, 5, 3)
    bend_n = _lv(d, 12, 6, 3)
    columns = _lv(d, 7, 3, 1)
    z_straight = z_cone0 - 1.2
    tubes = []
    for c in range(columns):
        y = (c - (columns - 1) / 2.0) * (2.4 / max(columns, 1))
        for k in range(rows):
            rb = 0.12 + (r_low - 0.35) * (k + 1) / rows
            if rb > math.sqrt(max((r_low - 0.2) ** 2 - y * y, 0.01)):
                continue
            ang = np.linspace(math.pi, 0.0, bend_n)
            bend = [(rb * math.cos(a), y, z_straight + rb * math.sin(a)) for a in ang]
            path = [(-rb, y, z_ts), *bend, (rb, y, z_ts)]
            tubes.append(tube(path, 0.03 if d < 2 else 0.08, tube_seg, capped=False))
    if tubes:
        p.add(merge(tubes), "inconel")
    p.add(
        shell(
            [(r_low - 0.25, z_ts), (r_low - 0.25, z_cone0 - 0.4)],
            [(r_low - 0.3, z_ts), (r_low - 0.3, z_cone0 - 0.4)],
            seg,
        ),
        "stainless",
    )
    sep = _lv(d, 7, 3, 0)
    sseg = _lv(d, 16, 8, 4)
    for x, y in [(0.0, 0.0), *_ring_positions(max(sep - 1, 0), 1.2)]:
        if sep:
            p.add(cylinder(0.3, 2.5, sseg).translated((x, y, z_cone1 + 0.5)), "stainless")
    nseg = _lv(d, 20, 10, 6)
    for side in (-1.0, 1.0):  # primary nozzles on the channel head
        p.add(
            _horizontal_cylinder(0.5, 1.2, nseg, (side * (r_low + 0.3), 0.0, z_ts - 0.9)),
            "carbon_steel",
        )
    p.add(
        cylinder(0.45, SG_STEAM_NOZZLE_Z - z_top - 1.5, nseg).translated((0.0, 0.0, z_top + 1.5)),
        "carbon_steel",
    )
    p.add(
        _horizontal_cylinder(0.25, 0.8, nseg, (0.0, r_up + 0.3, z_cone1 + 0.5), "y"), "carbon_steel"
    )  # feedwater nozzle
    return p.nodes()


def rcp(d: int) -> list[MeshNode]:
    """Reactor coolant pump: casing, motor stand, motor; ``rotor`` part (shaft + flywheel)."""
    seg = _lv(d, 40, 18, 8)
    p = Parts()
    casing = [(0.0, 0.0), (0.9, 0.0), (1.2, 0.5), (1.2, 1.4), (0.7, 2.0), (0.0, 2.0)]
    p.add(lathe(casing, seg), "stainless")
    p.add(cylinder(0.4, 0.8, seg).translated((0.0, 0.0, -0.8)), "stainless")  # suction
    p.add(_horizontal_cylinder(0.38, 1.3, seg, (1.6, 0.0, 0.9)), "stainless")  # discharge
    p.add(
        shell(
            [(0.9, 2.0), (0.9, 4.0)],
            [(0.75, 2.0), (0.75, 4.0)],
            seg,
            start_deg=30.0,
            sweep_deg=300.0,
        ),
        "paint_grey",
    )  # motor stand (open window)
    p.add(cylinder(1.0, 3.0, seg).translated((0.0, 0.0, 4.0)), "paint_blue")
    p.add(cylinder(0.6, 0.5, seg).translated((0.0, 0.0, 7.0)), "paint_grey")
    if d < 2:
        fins = _lv(d, 24, 10)
        for k in range(fins):
            rot = rotation("z", 360.0 * k / fins)
            p.add(box((0.15, 0.04, 2.6), (1.05, 0.0, 5.5)).transformed(rot), "paint_blue")
    p.add(cylinder(0.12, 2.2, seg).translated((0.0, 0.0, 1.9)), "steel", "rotor")
    blades = _lv(d, 6, 4, 2)
    for k in range(blades):
        rot = rotation("z", 360.0 * k / blades)
        p.add(
            box((0.55, 0.06, 0.25), (0.35, 0.0, 3.0)).transformed(rot), "paint_yellow", "rotor"
        )  # coupling vanes, visible through the stand window
    return p.nodes()


def pressurizer(d: int) -> list[MeshNode]:
    """Pressurizer: vertical capsule (whole or 270° cut), heater bundle, spray line."""
    seg = _lv(d, 56, 24, 10)
    nd = _lv(d, 10, 5, 3)
    r, wall, h = 1.1, 0.12, 13.0
    bot_o = list(reversed(_ellipse(r, 0.9, 1.0, nd, top=False)))
    bot_i = list(reversed(_ellipse(r - wall, 0.9 - wall, 1.0, nd, top=False)))
    outer = bot_o + _ellipse(r, 0.9, h, nd)
    inner = bot_i + _ellipse(r - wall, 0.9 - wall, h, nd)
    p = Parts()
    p.add(shell(outer, inner, seg), "insulation", "shell")
    p.add(
        shell(outer, inner, seg, start_deg=CUT_START_DEG, sweep_deg=CUT_SWEEP_DEG),
        "insulation",
        "cutaway",
    )
    heaters = _lv(d, 24, 8, 0)
    hseg = _lv(d, 6, 4)
    for x, y in _ring_positions(heaters, 0.55) if heaters else []:
        p.add(cylinder(0.025, 3.2, hseg).translated((x, y, 0.3)), "inconel")
    tseg = _lv(d, 12, 6, 4)
    spray = [(0.0, 0.0, h + 0.9), (0.0, 0.0, h + 1.6), (1.5, 0.0, h + 1.6), (1.5, 0.0, h - 3.0)]
    p.add(tube(spray, 0.06, tseg), "stainless")
    p.add(
        tube([(0.0, 0.0, 0.1), (0.0, 0.0, -1.2), (2.5, 0.0, -1.2)], 0.15, tseg), "stainless"
    )  # surge line stub
    for k in range(_lv(d, 3, 3, 1)):  # safety valves on top
        x = -0.5 + 0.5 * k
        p.add(cylinder(0.12, 0.8, tseg).translated((x, 0.4, h + 0.7)), "paint_yellow")
    return p.nodes()


LEGS = ("hot_leg", "crossover_leg", "cold_leg", "steam_line")
"""Parts of the piping asset, one per leg (coloured from its own temperature at run time)."""
LEG_RADIUS_M = {"hot_leg": 0.42, "crossover_leg": 0.39, "cold_leg": 0.39, "steam_line": 0.40}
SG_STEAM_NOZZLE_Z = 21.5
"""Top of the SG steam outlet nozzle (m, SG frame)."""


def _bend(path: list[tuple[float, float, float]], steps: int) -> list[tuple[float, float, float]]:
    """Round the corners of a polyline (bend radius up to 1.2 m) with quadratic arcs."""
    if steps < 2:
        return path
    out = [path[0]]
    for a, b, c in zip(path, path[1:], path[2:], strict=False):
        av, bv, cv = (np.asarray(v, dtype=np.float64) for v in (a, b, c))
        u = (av - bv) / np.linalg.norm(av - bv)
        w = (cv - bv) / np.linalg.norm(cv - bv)
        r = min(1.2, 0.45 * np.linalg.norm(av - bv), 0.45 * np.linalg.norm(cv - bv))
        p0, p2 = bv + u * r, bv + w * r
        for t in np.linspace(0.0, 1.0, steps):
            q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * bv + t**2 * p2
            out.append((float(q[0]), float(q[1]), float(q[2])))
    out.append(path[-1])
    return out


def loop_leg_paths(bend_steps: int = 8) -> dict[str, list[tuple[float, float, float]]]:
    """Centre lines of one loop's legs in the flow direction (loop-local frame, m).

    The flow particles of the 3D world move along these paths.
    """
    z_noz = NOZZLE_Z
    sg_x = LOOP_SG_XY[0]
    rcp_x, rcp_y = LOOP_RCP_XY
    sg_noz_z = LOOP_SG_BASE_Z + 1.1
    a_cold = math.radians(-22.5)
    r_cold = VESSEL_R_IN + VESSEL_WALL + 0.25
    raw = {
        "hot_leg": [(2.5, 0.0, z_noz), (sg_x - 3.2, 0.0, z_noz), (sg_x - 2.0, 0.0, sg_noz_z)],
        "crossover_leg": [
            (sg_x + 2.0, 0.0, sg_noz_z),
            (sg_x + 2.6, 0.0, z_noz - 4.0),
            (sg_x + 2.6, rcp_y, z_noz - 4.0),
            (rcp_x, rcp_y, z_noz - 4.0),
            (rcp_x, rcp_y, LOOP_RCP_BASE_Z - 0.8),
        ],
        "cold_leg": [
            (rcp_x - RCP_DISCHARGE_REACH, rcp_y, LOOP_RCP_BASE_Z + 0.9),
            (4.0, -2.0, z_noz),
            (r_cold * math.cos(a_cold), r_cold * math.sin(a_cold), z_noz),
        ],
        "steam_line": [
            (sg_x, 0.0, LOOP_SG_BASE_Z + SG_STEAM_NOZZLE_Z),
            (sg_x, 0.0, LOOP_SG_BASE_Z + SG_STEAM_NOZZLE_Z + 2.0),
            (sg_x + 18.0, 0.0, LOOP_SG_BASE_Z + SG_STEAM_NOZZLE_Z + 2.0),
        ],
    }
    return {k: _bend(v, bend_steps) for k, v in raw.items()}


def piping(d: int) -> list[MeshNode]:
    """One loop's piping in loop-local coordinates (vessel at the origin, loop along +x).

    Parts (one node each): ``hot_leg`` (vessel → SG inlet), ``crossover_leg`` (SG outlet →
    down → up to the pump suction), ``cold_leg`` (pump → vessel) and ``steam_line``.
    """
    seg = _lv(d, 32, 14, 6)
    paths = loop_leg_paths(_lv(d, 8, 4, 0))
    p = Parts()
    for leg in LEGS:
        mat = "insulation" if leg == "steam_line" else "stainless"
        p.add(tube(paths[leg], LEG_RADIUS_M[leg], seg), mat, leg)
    return p.nodes()


# --------------------------------------------------------------------------- turbine island
def turbine(d: int) -> list[MeshNode]:
    """HP + 2 LP turbines and generator along +x; ``rotor`` part turns, casings 270° cut."""
    seg = _lv(d, 48, 22, 10)
    p = Parts()
    axis_z = 3.0
    rot_x = rotation("y", 90.0)

    def casing(x0: float, length: float, r0: float, r1: float, part: str = "static") -> None:
        outer = [(r0, 0.0), (r1, length)]
        inner = [(r0 - 0.12, 0.0), (r1 - 0.12, length)]
        sh = shell(outer, inner, seg, start_deg=-45.0, sweep_deg=270.0)
        p.add(sh.transformed(rot_x, (x0, 0.0, axis_z)), "paint_green", part)

    def rotor_stage(x0: float, length: float, r_hub: float, r_tip0: float, r_tip1: float) -> None:
        shaft = cylinder(r_hub, length, seg).transformed(rot_x, (x0, 0.0, axis_z))
        p.add(shaft, "steel", "rotor")
        stages = _lv(d, 8, 4, 1)
        for k in range(stages):
            x = x0 + length * (k + 0.5) / stages
            r_tip = r_tip0 + (r_tip1 - r_tip0) * k / max(stages - 1, 1)
            disc = cylinder(r_tip, 0.06 if d < 2 else length / 2.0, seg)
            p.add(disc.transformed(rot_x, (x, 0.0, axis_z)), "stainless", "rotor")

    casing(0.0, 6.0, 1.4, 1.9)
    rotor_stage(0.3, 5.4, 0.35, 0.8, 1.3)
    for x0 in (8.0, 17.0):
        casing(x0, 7.5, 2.8, 3.4)
        rotor_stage(x0 + 0.3, 6.9, 0.5, 1.5, 2.6)
    p.add(cylinder(2.2, 9.0, seg).transformed(rot_x, (27.0, 0.0, axis_z)), "paint_blue")
    p.add(cylinder(0.4, 30.0, seg).transformed(rot_x, (0.0, 0.0, axis_z)), "steel", "rotor")
    p.add(
        cylinder(2.25, 0.6, seg).transformed(rot_x, (31.2, 0.0, axis_z)), "copper", "rotor"
    )  # visible exciter ring
    p.add(box((38.0, 7.0, 0.8), (18.0, 0.0, 0.4)), "concrete_dark")  # turbine pedestal
    return p.nodes()


def condenser(d: int) -> list[MeshNode]:
    """Surface condenser under an LP turbine: shell, water boxes, tube-bundle hint, hotwell."""
    seg = _lv(d, 24, 12, 6)
    p = Parts()
    p.add(box(CONDENSER_SIZE, (0.0, 0.0, CONDENSER_SIZE[2] / 2.0)), "paint_grey")
    for side in (-1.0, 1.0):
        p.add(
            _horizontal_cylinder(3.0, 1.0, seg, (side * 5.5, 0.0, 3.2)).transformed(
                np.diag([1.0, 1.0, 0.8]), (0.0, 0.0, 0.6)
            ),
            "paint_blue",
        )
    p.add(box((8.0, 5.0, 1.2), (0.0, 0.0, -0.6)), "carbon_steel")  # hotwell
    if d < 2:
        n = _lv(d, 8, 3)
        for k in range(n):
            y = -2.5 + 5.0 * (k + 0.5) / n
            p.add(_horizontal_cylinder(0.25, 10.4, seg // 2, (0.0, y, 6.3)), "stainless")
    return p.nodes()


def feedwater_pump(d: int) -> list[MeshNode]:
    """Motor-driven feedwater pump on a baseplate; ``rotor`` part is the coupling."""
    seg = _lv(d, 32, 14, 6)
    p = Parts()
    p.add(box((6.0, 1.8, 0.4), (0.0, 0.0, 0.2)), "paint_grey")
    p.add(_horizontal_cylinder(0.7, 2.4, seg, (-1.5, 0.0, 1.1)), "paint_blue")
    if d < 2:
        fins = _lv(d, 16, 6)
        for k in range(fins):
            rot = rotation("x", 360.0 * k / fins)
            fin = box((2.0, 0.04, 0.12), (0.0, 0.0, 0.75)).transformed(rot, (-1.5, 0.0, 1.1))
            p.add(fin, "paint_blue")
    p.add(_horizontal_cylinder(0.6, 1.8, seg, (1.6, 0.0, 1.1)), "paint_green")
    p.add(cylinder(0.25, 0.9, seg).translated((1.6, 0.0, 1.6)), "paint_green")
    p.add(_horizontal_cylinder(0.12, 1.0, seg, (0.2, 0.0, 1.1)), "steel", "rotor")
    return p.nodes()


# --------------------------------------------------------------------------- people places
CONTROL_ROOM_SIZE = (24.0, 16.0, 4.0)
"""Control room interior width (x), depth (y) and height (m)."""
CONTROL_ROOM_SLAB_M = 0.2
"""Floor slab thickness (its top is the room's floor, half a slab above the origin)."""
CONSOLE_RADIUS_M = 5.0
"""Radius of the horseshoe console (centre 2 m in front of the room centre)."""
CONSOLE_CENTRE_Y = -2.0
CONSOLE_SPAN_DEG = 120.0
SUPERVISOR_DESK = ((3.0, 1.2, 0.75), (0.0, -5.5))
"""Supervisor desk size (x, y, z) and centre (x, y) in the room frame (m)."""


def control_room(d: int) -> list[MeshNode]:
    """Main control room interior 24 x 16 x 4 m: horseshoe console, wall panels, screens."""
    p = Parts()
    w, dep, h = CONTROL_ROOM_SIZE
    p.add(box((w, dep, CONTROL_ROOM_SLAB_M), (0.0, 0.0, 0.0)), "panel")
    for side in (-1.0, 1.0):
        p.add(box((0.3, dep, h), (side * w / 2.0, 0.0, h / 2.0)), "panel")
    p.add(box((w, 0.3, h), (0.0, dep / 2.0, h / 2.0)), "panel")
    # wall mimic panels and large screens on the back wall
    n_screens = _lv(d, 6, 3, 1)
    for k in range(n_screens):
        x = -w / 2.0 + w * (k + 0.5) / n_screens
        p.add(box((w / n_screens * 0.85, 0.08, 1.6), (x, dep / 2.0 - 0.2, 2.4)), "screen")
    # horseshoe console: angled extruded profile, swept around a polygonal arc
    prof = [(0.0, 0.0), (1.0, 0.0), (1.0, 0.8), (0.7, 1.15), (0.0, 1.15)]
    pieces = _lv(d, 9, 5, 3)
    for k in range(pieces):
        half = CONSOLE_SPAN_DEG / 2.0
        a = math.radians(-half + CONSOLE_SPAN_DEG * (k + 0.5) / pieces)
        seg_len = 2.0 * CONSOLE_RADIUS_M * math.sin(math.radians(half / pieces)) * 1.02
        piece = extrude(prof, seg_len).transformed(rotation("y", 90.0) @ rotation("z", 90.0))
        piece = piece.translated((-seg_len / 2.0, 0.0, 0.0))
        rot = rotation("z", -math.degrees(a))
        where = (
            CONSOLE_RADIUS_M * math.sin(a),
            CONSOLE_RADIUS_M * math.cos(a) + CONSOLE_CENTRE_Y,
            0.0,
        )
        p.add(piece.transformed(rot, where), "paint_grey")
        if d < 2:
            scr = box((seg_len * 0.8, 0.05, 0.45), (0.0, 0.05, 1.45))
            p.add(scr.transformed(rot, where), "screen")
    # supervisor desk
    (dw, dd, dh), (dx, dy) = SUPERVISOR_DESK
    p.add(box((dw, dd, dh), (dx, dy, dh / 2.0)), "paint_grey")
    if d == 0:
        for k in range(8):  # chairs
            a = math.radians(-52.5 + 15.0 * k)
            c = (4.0 * math.sin(a), 4.0 * math.cos(a) - 2.0, 0.0)
            p.add(cylinder(0.3, 0.5, 12).translated(c), "rubber")
    return p.nodes()


def walkway(d: int) -> list[MeshNode]:
    """A 6 m grating walkway section, 1.2 m wide, with handrails (tiles along x)."""
    p = Parts()
    length, width = 6.0, 1.2
    p.add(box((length, 0.08, 0.2), (length / 2.0, -width / 2.0, -0.1)), "paint_yellow")
    p.add(box((length, 0.08, 0.2), (length / 2.0, width / 2.0, -0.1)), "paint_yellow")
    bars = _lv(d, 60, 15, 0)
    for k in range(bars):
        x = length * (k + 0.5) / bars
        p.add(box((0.02, width, 0.03), (x, 0.0, -0.02)), "grating")
    if d == 2:
        p.add(box((length, width, 0.04), (length / 2.0, 0.0, -0.02)), "grating")
    seg = _lv(d, 8, 4, 3)
    posts = _lv(d, 4, 3, 2)
    for side in (-1.0, 1.0):
        y = side * width / 2.0
        for z in (0.5, 1.1):
            p.add(tube([(0.0, y, z), (length, y, z)], 0.025, seg), "paint_yellow")
        for k in range(posts):
            x = length * k / (posts - 1)
            p.add(box((0.05, 0.05, 1.1), (x, y, 0.55)), "paint_yellow")
    return p.nodes()


def stairs(d: int) -> list[MeshNode]:
    """A straight steel stair, 4 m rise, 0.9 m wide, with stringers and handrails (along +x)."""
    p = Parts()
    rise, run, width = 4.0, 5.0, 0.9
    steps = 20
    for side in (-1.0, 1.0):
        y = side * width / 2.0
        p.add(strut((0.0, y, 0.0), (run, y, rise), 0.08, 0.25), "paint_yellow")
        p.add(tube([(0.0, y, 0.95), (run, y, rise + 0.95)], 0.025, _lv(d, 8, 4, 3)), "paint_yellow")
    if d < 2:
        for k in range(steps):
            x = run * (k + 0.5) / steps
            z = rise * (k + 0.5) / steps
            p.add(box((run / steps * 0.95, width, 0.04), (x, 0.0, z)), "grating")
    else:
        p.add(strut((0.0, 0.0, 0.0), (run, 0.0, rise), width, 0.06), "grating")
    return p.nodes()


# --------------------------------------------------------------------------- runtime helpers
def rcca(d: int) -> list[MeshNode]:
    """Rod cluster control assembly: spider hub and 24 rodlets (one per guide tube), 3.9 m."""
    p = Parts()
    length = ACTIVE_H + 0.25
    p.add(cylinder(0.03, 0.35, _lv(d, 12, 6, 4)).translated((0.0, 0.0, length)), "stainless")
    if d == 2:
        p.add(box((0.17, 0.17, length), (0.0, 0.0, length / 2.0)), "inconel")
        return p.nodes()
    seg = _lv(d, 6, 3)
    rods = []
    for i, j in sorted(GUIDE_POSITIONS):
        if (i, j) == (8, 8):
            continue  # instrument tube
        x, y = (i - 8) * ROD_PITCH, (j - 8) * ROD_PITCH
        rods.append(cylinder(ROD_R * 0.9, length, seg, capped=False).translated((x, y, 0.0)))
        if d == 0:
            rods.append(strut((0.0, 0.0, length + 0.05), (x, y, length + 0.05), 0.006))
    p.add(merge(rods), "inconel")
    return p.nodes()


def particle(d: int) -> list[MeshNode]:
    """Flow particle (a small sphere, coloured at run time)."""
    seg = _lv(d, 12, 8, 4)
    n = _lv(d, 7, 5, 3)
    prof = [(0.12 * math.sin(a), -0.12 * math.cos(a)) for a in np.linspace(0, math.pi, n)]
    p = Parts()
    p.add(lathe(prof, seg), "panel")
    return p.nodes()


def plume(d: int) -> list[MeshNode]:
    """Vapour plume over a cooling tower (scaled with the heat rejected at run time)."""
    seg = _lv(d, 40, 20, 8)
    n = _lv(d, 14, 7, 4)
    prof = [(0.0, 0.0)]
    for k in range(1, n):
        t = k / (n - 1)
        r = 33.0 + 25.0 * t + 6.0 * math.sin(7.0 * t)
        prof.append((r, 60.0 * t))
    prof.append((0.0, 62.0))
    p = Parts()
    p.add(lathe(prof, seg), "vapour")
    return p.nodes()


def beacon(d: int) -> list[MeshNode]:
    """Alarm beacon (lit and flashing at run time)."""
    seg = _lv(d, 16, 8, 4)
    p = Parts()
    p.add(cylinder(0.25, 0.15, seg), "paint_grey")
    p.add(lathe([(0.2, 0.15), (0.2, 0.45), (0.12, 0.55), (0.0, 0.58)], seg), "beacon_red")
    return p.nodes()


def water_surface(d: int) -> list[MeshNode]:
    """Unit water disc (radius 1 m), scaled into a vessel and moved with the level."""
    seg = _lv(d, 48, 24, 8)
    p = Parts()
    p.add(cylinder(1.0, 0.02, seg), "water")
    return p.nodes()


GENERATORS: dict[str, Callable[[int], list[MeshNode]]] = {
    fn.__name__: fn
    for fn in (
        terrain,
        containment,
        turbine_hall,
        auxiliary_building,
        fuel_building,
        cooling_tower,
        transformer,
        pylon,
        line_span,
        reactor_vessel,
        crdm,
        fuel_assembly,
        fuel_rod,
        steam_generator,
        rcp,
        pressurizer,
        piping,
        turbine,
        condenser,
        feedwater_pump,
        control_room,
        walkway,
        stairs,
        rcca,
        particle,
        plume,
        beacon,
        water_surface,
    )
}
"""Asset id → generator (the manifest refers to these ids)."""


def build_lods(asset_id: str) -> list[list[MeshNode]]:
    """All :data:`LEVELS` levels of detail of one asset (finest first).

    Raises:
        KeyError: For an unknown asset id.
    """
    gen = GENERATORS[asset_id]
    return [gen(d) for d in range(LEVELS)]
