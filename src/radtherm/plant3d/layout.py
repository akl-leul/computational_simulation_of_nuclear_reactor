"""Where things are in the 3D plant: the core map, rod clusters, loops, buildings and zones.

All pure Python (no Panda3D), so the layout is tested without a GPU. The core map is a generic
193-assembly, 15 x 15 pattern; the rod-cluster pattern and the radial power shape are
**illustrative** (a symmetric teaching layout and a J0 shape), not computed by the plant model,
which is lumped. Coordinates: metres, Z up, containment centre at the origin.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from radtherm.plant3d.assetlib import (
    ACTIVE_H,
    ASSEMBLY_PITCH,
    BUILDING_SIZES,
    CONDENSER_SIZE,
    CONSOLE_CENTRE_Y,
    CONSOLE_RADIUS_M,
    CONSOLE_SPAN_DEG,
    CONTAINMENT_R,
    CONTAINMENT_WALL,
    CONTROL_ROOM_SIZE,
    CONTROL_ROOM_SLAB_M,
    LOOP_RCP_BASE_Z,
    LOOP_RCP_XY,
    LOOP_SG_BASE_Z,
    LOOP_SG_XY,
    SITE_PAD_CENTRE,
    SITE_PAD_SIZE,
    SUPERVISOR_DESK,
    TOWER_BASE_R,
    TOWER_H,
    VESSEL_H,
    VESSEL_R_IN,
    VESSEL_WALL,
)
from radtherm.plant3d.navigation import (
    EYE_HEIGHT_M,
    Box,
    Cylinder,
    NavMode,
    Pose,
    Ring,
    WalkWorld,
)

__all__ = [
    "CORE_BOTTOM_Z",
    "CORE_ROW_WIDTHS",
    "TELEPORTS",
    "ZONES",
    "CameraPreset",
    "Placement",
    "Teleport",
    "Zone",
    "assembly_positions",
    "bank_of_cluster",
    "cluster_positions",
    "loop_angle_deg",
    "loop_placements",
    "radial_power_shape",
    "site_placements",
    "walk_world",
]

CORE_ROW_WIDTHS = (7, 11, 13, 13, 15, 15, 15, 15, 15, 15, 15, 13, 13, 11, 7)
"""Assemblies per row of the 15 x 15 core map (193 in all)."""
CORE_BOTTOM_Z = 2.3
"""Height of the assemblies' bottom nozzles inside the vessel (m, vessel frame)."""
J0_FIRST_ZERO = 2.404825557695773
EXTRAPOLATION = 1.5
"""Extrapolated radius / core radius for the illustrative J0 shape."""
LOOP_PHASE_DEG = 45.0

Zone = Literal["site", "containment", "vessel", "assembly", "turbine_hall", "control_room"]
ZONES: tuple[Zone, ...] = (
    "site",
    "containment",
    "vessel",
    "assembly",
    "turbine_hall",
    "control_room",
)


@dataclass(frozen=True)
class Placement:
    """One asset instance: position (m), heading about Z (deg) and an optional name."""

    asset: str
    pos: tuple[float, float, float]
    heading_deg: float = 0.0
    name: str = ""


@dataclass(frozen=True)
class CameraPreset:
    """Camera position and look-at target of a zone (m)."""

    pos: tuple[float, float, float]
    target: tuple[float, float, float]


def assembly_positions() -> list[tuple[int, int]]:
    """Core map as (di, dj) offsets from the centre assembly, row by row (193 entries)."""
    out = []
    n = len(CORE_ROW_WIDTHS)
    half = n // 2
    for j, w in enumerate(CORE_ROW_WIDTHS):
        start = (n - w) // 2
        out += [(i - half, j - half) for i in range(start, start + w)]
    return out


def assembly_xy(offset: tuple[int, int]) -> tuple[float, float]:
    """Centre of an assembly (m, vessel frame)."""
    return offset[0] * ASSEMBLY_PITCH, offset[1] * ASSEMBLY_PITCH


def cluster_positions() -> list[tuple[int, int]]:
    """Assemblies with a rod cluster: both offsets odd, plus the centre (53, 8-fold symmetric)."""
    core = assembly_positions()
    return [(0, 0)] + [p for p in core if p[0] % 2 and p[1] % 2]


def _orbit_key(p: tuple[int, int]) -> tuple[int, int]:
    a, b = sorted((abs(p[0]), abs(p[1])))
    return (a, b)


def bank_of_cluster(bank_names: tuple[str, ...]) -> dict[tuple[int, int], str]:
    """Bank of each rod cluster: symmetric orbits, inner to outer, dealt to the banks in turn.

    Control banks are dealt from the last (the lead bank) so that the centre cluster belongs to
    the lead control bank, as is usual in teaching layouts.
    """
    orbits: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for p in cluster_positions():
        orbits.setdefault(_orbit_key(p), []).append(p)
    order = sorted(orbits, key=lambda k: (k[0] ** 2 + k[1] ** 2, k))
    deal = list(reversed(bank_names))
    out = {}
    for k, key in enumerate(order):
        for p in orbits[key]:
            out[p] = deal[k % len(deal)]
    return out


def radial_power_shape() -> list[float]:
    """Illustrative relative assembly power (mean 1), a J0 shape over :func:`assembly_positions`."""
    core = assembly_positions()
    radius = math.sqrt(len(core) / math.pi)  # equivalent radius in assembly pitches
    r_ext = EXTRAPOLATION * radius

    def j0(x: float) -> float:  # series is plenty for 0 ≤ x ≤ 2.4
        term, total, k = 1.0, 1.0, 0
        while abs(term) > 1e-15:
            k += 1
            term *= -((x / 2.0) ** 2) / (k * k)
            total += term
        return total

    raw = [j0(J0_FIRST_ZERO * math.hypot(*p) / r_ext) for p in core]
    mean = sum(raw) / len(raw)
    return [v / mean for v in raw]


def loop_angle_deg(loop: int) -> float:
    """Heading of loop ``loop`` (0-based) about the vessel axis."""
    return LOOP_PHASE_DEG + 90.0 * loop


def _rotate(x: float, y: float, deg: float) -> tuple[float, float]:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return c * x - s * y, s * x + c * y


def loop_placements(loops: int) -> list[Placement]:
    """Piping, steam generator and pump of every loop (containment frame)."""
    out = []
    for k in range(loops):
        h = loop_angle_deg(k)
        out.append(Placement("piping", (0.0, 0.0, 0.0), h, f"loop{k + 1}_piping"))
        sx, sy = _rotate(*LOOP_SG_XY, h)
        out.append(Placement("steam_generator", (sx, sy, LOOP_SG_BASE_Z), h, f"sg{k + 1}"))
        px, py = _rotate(*LOOP_RCP_XY, h)
        out.append(Placement("rcp", (px, py, LOOP_RCP_BASE_Z), h + 180.0, f"rcp{k + 1}"))
    return out


CONTROL_ROOM_XY = (0.0, 50.0)
"""Control room centre: inside the auxiliary building (hidden in the control-room zone)."""
CONTROL_ROOM_FLOOR_Z = 0.2

TURBINE_HALL_XY = (95.0, 0.0)
TURBINE_FLOOR_Z = 6.5
"""Turbine pedestal height: on top of the condensers (m)."""


def site_placements() -> list[Placement]:
    """Buildings and yard equipment (generic layout)."""
    hx, hy = TURBINE_HALL_XY
    out = [
        Placement("terrain", (0.0, 0.0, 0.0), name="terrain"),
        Placement("containment", (0.0, 0.0, 0.0), name="containment"),
        Placement("auxiliary_building", (0.0, 50.0, 0.0), name="auxiliary_building"),
        Placement("fuel_building", (-45.0, 0.0, 0.0), 90.0, "fuel_building"),
        Placement("turbine_hall", (hx, hy, 0.0), name="turbine_hall"),
        Placement("cooling_tower", (-150.0, 170.0, 0.0), name="cooling_tower1"),
        Placement("cooling_tower", (0.0, 210.0, 0.0), name="cooling_tower2"),
        Placement("transformer", (hx + 60.0, 30.0, 0.0), name="transformer"),
        Placement("turbine", (hx - 18.0, hy, TURBINE_FLOOR_Z), name="turbine"),
        Placement("condenser", (hx - 6.5, hy, 0.5), name="condenser1"),
        Placement("condenser", (hx + 2.5, hy, 0.5), name="condenser2"),
        Placement("feedwater_pump", (hx - 25.0, hy - 12.0, 0.0), name="fw_pump1"),
        Placement("feedwater_pump", (hx - 25.0, hy + 12.0, 0.0), name="fw_pump2"),
        Placement("pressurizer", (_PZR_XY[0], _PZR_XY[1], 6.0), name="pressurizer"),
        Placement("control_room", (*CONTROL_ROOM_XY, CONTROL_ROOM_FLOOR_Z), name="control_room"),
    ]
    for k in range(3):
        x = hx + 90.0 + 120.0 * k
        out.append(Placement("pylon", (x, 30.0, 0.0), 90.0, f"pylon{k + 1}"))
        if k < 2:
            out.append(Placement("line_span", (x, 30.0, 0.0), 0.0, f"span{k + 1}"))
    return out


_PZR_XY = _rotate(12.0, 0.0, 0.0)
"""Pressurizer between loops 1 and 4 (containment frame)."""

CAMERA_AZIMUTH_DEG = 250.0
"""Inside zones are viewed from this azimuth, through the cutaways' open quadrant."""


def _from_azimuth(r: float, z: float) -> tuple[float, float, float]:
    a = math.radians(CAMERA_AZIMUTH_DEG)
    return (r * math.cos(a), r * math.sin(a), z)


CAMERAS: dict[Zone, CameraPreset] = {
    "site": CameraPreset((-140.0, -230.0, 120.0), (20.0, 20.0, 15.0)),
    "containment": CameraPreset(_from_azimuth(34.0, 40.0), (0.0, 0.0, 8.0)),
    "vessel": CameraPreset(_from_azimuth(9.0, 16.0), (0.0, 0.0, 6.5)),
    "assembly": CameraPreset(
        _from_azimuth(2.9, CORE_BOTTOM_Z + ACTIVE_H + 1.4), (0.0, -0.4, CORE_BOTTOM_Z + 2.4)
    ),
    "turbine_hall": CameraPreset(
        (TURBINE_HALL_XY[0] - 40.0, -35.0, 32.0), (TURBINE_HALL_XY[0] - 2.0, 0.0, TURBINE_FLOOR_Z)
    ),
    "control_room": CameraPreset(
        (CONTROL_ROOM_XY[0] + 7.0, CONTROL_ROOM_XY[1] - 10.0, 7.5),
        (CONTROL_ROOM_XY[0], CONTROL_ROOM_XY[1] + 3.0, 1.5),
    ),
}
"""Default camera of each zone (navigation arrives in M7)."""


# --------------------------------------------------------------------------- walking
_DOME_TOP_Z = 70.0
_HATCH = Box((-3.0, -CONTAINMENT_R - 2.5, 1.0), (3.0, -CONTAINMENT_R + 0.5, 8.0), "equipment hatch")
_PYLON_R_M = 3.0
_PUMP_R_M = 1.0


def _footprint(name: str, centre: tuple[float, float], heading_deg: float = 0.0) -> Box:
    length, width, height = BUILDING_SIZES[name]
    if round(heading_deg) % 180 == 90:
        length, width = width, length
    x, y = centre
    return Box((x - length / 2, y - width / 2, 0.0), (x + length / 2, y + width / 2, height), name)


def _pad_bounds() -> tuple[float, float, float, float]:
    (cx, cy), (sx, sy) = SITE_PAD_CENTRE, SITE_PAD_SIZE
    return (cx - sx / 2, cy - sy / 2, cx + sx / 2, cy + sy / 2)


def walk_world(zone: Zone) -> WalkWorld:
    """Walk colliders of a zone (outdoors on the site pad, or inside the containment).

    The colliders are the buildings' and big components' footprints from the same sizes the
    meshes use; small details (pipes overhead, handrails) are not obstacles.
    """
    places = {p.name: p for p in site_placements()}
    if zone == "control_room":
        return _control_room_world()
    if zone in ("containment", "vessel", "assembly"):
        r_in = CONTAINMENT_R - CONTAINMENT_WALL
        return WalkWorld(
            bounds=(-r_in, -r_in, r_in, r_in),
            cylinders=(
                Cylinder((0.0, 0.0), VESSEL_R_IN + VESSEL_WALL, 0.0, VESSEL_H, "reactor vessel"),
            ),
            rings=(Ring((0.0, 0.0), r_in, CONTAINMENT_R, 0.0, _DOME_TOP_Z),),
            start=(0.0, -0.7 * r_in, 0.0),
        )
    boxes = [
        _footprint("auxiliary_building", places["auxiliary_building"].pos[:2]),
        _footprint("fuel_building", places["fuel_building"].pos[:2], 90.0),
        _HATCH,
    ]
    tx, ty, _ = places["transformer"].pos
    boxes.append(Box((tx - 4.5, ty - 2.5, 0.0), (tx + 4.5, ty + 2.5, 5.0), "transformer"))
    cylinders = [
        Cylinder((0.0, 0.0), CONTAINMENT_R, 0.0, _DOME_TOP_Z, "containment"),
        *(
            Cylinder(places[n].pos[:2], TOWER_BASE_R, 0.0, TOWER_H, "cooling tower")
            for n in ("cooling_tower1", "cooling_tower2")
        ),
        *(
            Cylinder(p.pos[:2], _PYLON_R_M, 0.0, 40.0, "pylon")
            for p in places.values()
            if p.asset == "pylon"
        ),
    ]
    hx, hy = TURBINE_HALL_XY
    if zone == "turbine_hall":  # the hall is hidden; its equipment is in the way instead
        cl, cw, ch = CONDENSER_SIZE
        for n in ("condenser1", "condenser2"):
            x, y, z = places[n].pos
            boxes.append(
                Box((x - cl / 2, y - cw / 2, z), (x + cl / 2, y + cw / 2, z + ch), "condenser")
            )
        cylinders += [
            Cylinder(places[n].pos[:2], _PUMP_R_M, 0.0, 2.0, "feedwater pump")
            for n in ("fw_pump1", "fw_pump2")
        ]
        start = (hx - 40.0, hy - 12.0, 0.0)
    else:
        boxes.append(_footprint("turbine_hall", (hx, hy)))
        start = (20.0, -110.0, 0.0)
    return WalkWorld(_pad_bounds(), tuple(boxes), tuple(cylinders), start=start)


_CONSOLE_DEPTH_M = 1.0


def _control_room_world() -> WalkWorld:
    """Inside the control room: its walls and the horseshoe console pieces as boxes."""
    w, dep, _ = CONTROL_ROOM_SIZE
    cx, cy = CONTROL_ROOM_XY
    z0 = CONTROL_ROOM_FLOOR_Z + CONTROL_ROOM_SLAB_M / 2.0  # top of the floor slab
    boxes = [Box((cx - w / 2, cy - dep / 2, 0.0), (cx + w / 2, cy + dep / 2, z0), "floor")]
    pieces = 5
    for k in range(pieces):
        a = math.radians(-CONSOLE_SPAN_DEG / 2.0 + CONSOLE_SPAN_DEG * (k + 0.5) / pieces)
        r = CONSOLE_RADIUS_M + _CONSOLE_DEPTH_M / 2.0
        x, y = cx + r * math.sin(a), cy + CONSOLE_CENTRE_Y + r * math.cos(a)
        half = _CONSOLE_DEPTH_M / 2.0 + 0.4
        boxes.append(Box((x - half, y - half, z0), (x + half, y + half, z0 + 1.2), "console"))
    (dw, dd, dh), (dx, dy) = SUPERVISOR_DESK
    boxes.append(
        Box(
            (cx + dx - dw / 2, cy + dy - dd / 2, z0),
            (cx + dx + dw / 2, cy + dy + dd / 2, z0 + dh),
            "supervisor desk",
        )
    )
    margin = 0.3  # wall thickness
    bounds = (cx - w / 2 + margin, cy - dep / 2, cx + w / 2 - margin, cy + dep / 2 - margin)
    return WalkWorld(bounds, tuple(boxes), start=(cx, cy - 6.5, z0))


# --------------------------------------------------------------------------- teleports
@dataclass(frozen=True)
class Teleport:
    """A named place: the zone it shows, the camera pose and the navigation mode."""

    zone: Zone
    pose: Pose
    mode: NavMode = "orbit"


def preset_pose(zone: Zone) -> Pose:
    """The default camera of a zone as a pose."""
    c = CAMERAS[zone]
    return Pose(c.pos, c.target)


def _eye(x: float, y: float) -> tuple[float, float, float]:
    return (x, y, EYE_HEIGHT_M)


TELEPORTS: dict[str, Teleport] = {
    "Site overview": Teleport("site", preset_pose("site")),
    "Main gate (walk)": Teleport("site", Pose(_eye(20.0, -110.0), (0.0, 0.0, 20.0)), "walk"),
    "Containment interior": Teleport("containment", preset_pose("containment")),
    "Containment floor (walk)": Teleport(
        "containment", Pose(_eye(0.0, -14.0), (0.0, 0.0, 8.0)), "walk"
    ),
    "Reactor vessel": Teleport("vessel", preset_pose("vessel")),
    "Fuel assembly": Teleport("assembly", preset_pose("assembly")),
    "Turbine hall": Teleport("turbine_hall", preset_pose("turbine_hall")),
    "Main control room": Teleport("control_room", preset_pose("control_room")),
    "Control room floor (walk)": Teleport(
        "control_room",
        Pose(
            (
                CONTROL_ROOM_XY[0],
                CONTROL_ROOM_XY[1] - 6.5,
                CONTROL_ROOM_FLOOR_Z + CONTROL_ROOM_SLAB_M / 2.0 + EYE_HEIGHT_M,
            ),
            (CONTROL_ROOM_XY[0], CONTROL_ROOM_XY[1] + 8.0, 2.4),
        ),
        "walk",
    ),
    "Turbine floor (walk)": Teleport(
        "turbine_hall",
        Pose(_eye(TURBINE_HALL_XY[0] - 40.0, -12.0), (TURBINE_HALL_XY[0], 0.0, TURBINE_FLOOR_Z)),
        "walk",
    ),
}
"""The teleport menu, in menu order."""
