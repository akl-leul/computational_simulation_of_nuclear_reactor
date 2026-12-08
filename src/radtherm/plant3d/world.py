"""The plant scene graph (Panda3D): site, containment interior, vessel cutaway, core, turbine hall.

:class:`PlantWorld` places the generated assets (:mod:`radtherm.plant3d.assets`) at the
positions of :mod:`radtherm.plant3d.layout` and applies a
:class:`~radtherm.plant3d.mapping.VisualState` every frame: pipe colours, flow particles, pump
and turbine rotation, rod-cluster heights, assembly glow, water levels, plume and beacons. It
never reads the plant model itself. It needs a Panda3D loader and a parent node, not a window,
so the scene logic is tested without a GPU.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from numpy.typing import NDArray

from radtherm.plant3d.assetlib import (
    ACTIVE_H,
    CONTROL_ROOM_SIZE,
    LEGS,
    VESSEL_H,
    loop_leg_paths,
)
from radtherm.plant3d.assets import AssetManifest, load_asset, load_manifest
from radtherm.plant3d.layout import (
    CAMERAS,
    CORE_BOTTOM_Z,
    CameraPreset,
    Placement,
    Zone,
    assembly_positions,
    assembly_xy,
    bank_of_cluster,
    cluster_positions,
    loop_angle_deg,
    loop_placements,
    site_placements,
)
from radtherm.plant3d.mapping import VisualState, glow_scale, wall_display_text

if TYPE_CHECKING:
    from radtherm.plant3d.sky import Environment

__all__ = ["PlantWorld", "path_point"]

SUN_HPR = (35.0, -55.0, 0.0)
SUN_SHADOW_PX = 2048
SUN_FILM_M = 420.0
AMBIENT = (0.04, 0.045, 0.05, 1.0)
"""Small: the sky's image-based lighting supplies the ambient term (PBR view)."""
SUN_COLOUR = (4.6, 4.4, 4.0, 1.0)
SKY = (0.62, 0.74, 0.86, 1.0)
HAZE_DENSITY_PER_M = 4.0e-4
"""Exponential haze: about 18 % at 500 m, 55 % at 2 km."""
WORK_LIGHT = (2.2, 2.2, 2.1, 1.0)
WORK_LIGHT_HPR = (250.0, -40.0, 0.0)
INSIDE_ZONES = ("containment", "vessel", "assembly")

PARTICLE_SPACING_M = 1.5
WALL_TEXT_M = 0.32
"""Letter height of the control-room wall display (m)."""
WALL_DISPLAY_Z = 3.0
"""Height of the wall display's first line above the room floor (m)."""
WALL_DISPLAY_INSET_M = 0.3
"""Distance of the display text in front of the screen wall (m)."""
WALL_TEXT_RGBA = (0.75, 1.0, 0.85, 1.0)
WALL_PANEL_RGBA = (0.02, 0.05, 0.06, 0.92)
"""Dark backing panel behind the wall text, so it reads like a lit display."""
HEAD_LIFT_M = 4.0
CRDM_BASE_Z = VESSEL_H + 1.2
CLUSTER_TOP_GAP_M = 0.1
PZR_BASE_Z = 6.0
PZR_LEVEL_Z = (1.0, 13.0)
"""Pressurizer level 0 … 1 maps to these heights (m, pressurizer frame)."""
PZR_WATER_RADIUS_M = 0.97
SG_LEVEL_Z = (12.5, 15.5)
"""SG narrow-range level 0 … 1 maps to these heights (m, SG frame)."""
SG_WATER_RADIUS_M = 2.1
PLUME_BASE_Z = 140.0
PLUME_MIN = 0.02
"""Below this plume fraction the plume is hidden."""
BEACON_HZ = 1.0
BEACON_DUTY = 0.5
"""Fraction of each flash period the beacon is lit."""
BEACON_SITES = ((0.0, -6.0, 68.6), (95.0, 0.0, 34.5))


def path_point(
    points: NDArray[np.float64], cum: NDArray[np.float64], s: float
) -> NDArray[np.float64]:
    """Point at arc length ``s`` (wrapped to the path length) along a polyline."""
    total = float(cum[-1])
    s = s % total if total > 0.0 else 0.0
    k = int(np.searchsorted(cum, s, side="right") - 1)
    k = min(max(k, 0), len(points) - 2)
    seg = float(cum[k + 1] - cum[k])
    f = (s - float(cum[k])) / seg if seg > 0.0 else 0.0
    return np.asarray(points[k] + f * (points[k + 1] - points[k]), dtype=np.float64)


@dataclass
class _Particles:
    """Tracers on one leg of one loop."""

    loop: int
    leg: int
    points: NDArray[np.float64]
    cum: NDArray[np.float64]
    holders: list[Any]
    offset_m: float = 0.0


@dataclass
class _Applied:
    """What the last :meth:`PlantWorld.apply` set (for tests and info cards)."""

    leg_rgb: dict[tuple[int, str], tuple[float, float, float]] = field(default_factory=dict)
    pump_heading_deg: list[float] = field(default_factory=list)
    turbine_roll_deg: float = 0.0
    cluster_z: dict[tuple[int, int], float] = field(default_factory=dict)
    glow: list[tuple[float, float, float, float]] = field(default_factory=list)
    pzr_water_z: float = 0.0
    sg_water_z: list[float] = field(default_factory=list)
    plume_scale: float = 0.0
    beacon_lit: bool = False
    wall_text: str = ""


class PlantWorld:
    """The whole plant scene under ``parent``.

    Args:
        loader: A Panda3D loader (``base.loader``, or ``direct.showbase.Loader.Loader(None)``).
        parent: NodePath to build under (``base.render``).
        asset_dir: Folder of generated assets (see :func:`~radtherm.plant3d.assets.ensure_assets`).
        bank_names: Rod-bank names in config order.
        loops: Number of loops.
        manifest: Asset manifest (default: the bundled one).
    """

    def __init__(
        self,
        loader: Any,
        parent: Any,
        asset_dir: Path,
        bank_names: tuple[str, ...],
        loops: int,
        manifest: AssetManifest | None = None,
    ) -> None:
        self.manifest = manifest or load_manifest()
        self.bank_names = bank_names
        self.loops = loops
        self.root = parent.attachNewNode("plant_world")
        self._templates: dict[str, Any] = {}
        self._loader = loader
        self._asset_dir = asset_dir
        self.nodes: dict[str, Any] = {}
        self.counts: dict[str, int] = {}
        self.applied = _Applied()
        self.zone: Zone = "site"
        self._beacon_phase = 0.0
        self._pump_heading = [0.0] * loops
        self._turbine_roll = 0.0
        self._build()

    # -- building -----------------------------------------------------------------------------
    def _template(self, asset_id: str) -> Any:
        if asset_id not in self._templates:
            entry = self.manifest.entry(asset_id)
            self._templates[asset_id] = load_asset(
                self._loader, self._asset_dir / f"{asset_id}.glb", entry
            )
        return self._templates[asset_id]

    def _place(self, p: Placement, parent: Any, *, instance: bool = False) -> Any:
        holder = parent.attachNewNode(p.name or p.asset)
        holder.setPos(*p.pos)
        holder.setH(p.heading_deg)
        tpl = self._template(p.asset)
        if instance:
            tpl.instanceTo(holder)
        else:
            tpl.copyTo(holder)
        self.counts[p.asset] = self.counts.get(p.asset, 0) + 1
        if p.name:
            self.nodes[p.name] = holder
        return holder

    def _build(self) -> None:
        self.site = self.root.attachNewNode("site")
        self.interior = self.root.attachNewNode("containment_interior")
        for p in site_placements():
            parent = self.interior if p.asset == "pressurizer" else self.site
            self._place(p, parent)
        for p in loop_placements(self.loops):
            self._place(p, self.interior)
        self.vessel = self._place(
            Placement("reactor_vessel", (0.0, 0.0, 0.0), 0.0, "vessel"), self.interior
        )
        self.head = self.vessel.find("**/head.*")
        self._build_core()
        self._build_particles()
        self._build_levels()
        self._build_effects()
        self._build_wall_display()

    def _build_core(self) -> None:
        core = self.interior.attachNewNode("core")
        self.assemblies = []
        for i, off in enumerate(assembly_positions()):
            x, y = assembly_xy(off)
            h = self._place(
                Placement("fuel_assembly", (x, y, CORE_BOTTOM_Z), 0.0), core, instance=True
            )
            h.setName(f"assembly{i}")
            self.assemblies.append(h)
        banks = bank_of_cluster(self.bank_names)
        self.clusters: dict[tuple[int, int], tuple[Any, int]] = {}
        for off in cluster_positions():
            x, y = assembly_xy(off)
            bank = self.bank_names.index(banks[off])
            h = self._place(Placement("rcca", (x, y, CORE_BOTTOM_Z), 0.0), core, instance=True)
            h.setName(f"rcca_{banks[off]}_{off[0]}_{off[1]}")
            self.clusters[off] = (h, bank)
            self._place(
                Placement("crdm", (x, y, CRDM_BASE_Z), 0.0), self.head_holder(), instance=True
            )

    def _build_wall_display(self) -> None:
        """Text panel on the control room's screen wall, updated by :meth:`apply`."""
        from panda3d.core import TextNode

        room = self.nodes["control_room"]
        _, dep, _ = CONTROL_ROOM_SIZE
        self.wall_text = TextNode("wall_display")
        self.wall_text.setText("")
        self.wall_text.setTextColor(*WALL_TEXT_RGBA)
        self.wall_text.setAlign(TextNode.ACenter)
        self.wall_display = room.attachNewNode(self.wall_text)
        self.wall_display.setPos(0.0, dep / 2.0 - WALL_DISPLAY_INSET_M, WALL_DISPLAY_Z)
        self.wall_display.setScale(WALL_TEXT_M)
        self.wall_display.setLightOff()  # self-lit like a screen
        self.wall_display.setShaderOff()
        self.wall_text.setCardColor(*WALL_PANEL_RGBA)
        self.wall_text.setCardAsMargin(0.6, 0.6, 0.4, 0.4)
        self.wall_text.setCardDecal(True)

    def head_holder(self) -> Any:
        """Node that carries the closure head and the CRDMs (lifted in the vessel views)."""
        if "head_holder" not in self.nodes:
            holder = self.vessel.attachNewNode("head_holder")
            if not self.head.isEmpty():
                self.head.wrtReparentTo(holder)
            self.nodes["head_holder"] = holder
        return self.nodes["head_holder"]

    def _build_particles(self) -> None:
        group = self.interior.attachNewNode("particles")
        paths = loop_leg_paths()
        self.particles: list[_Particles] = []
        for k in range(self.loops):
            loop_np = group.attachNewNode(f"loop{k + 1}_particles")
            loop_np.setH(loop_angle_deg(k))
            for j, leg in enumerate(LEGS):
                pts = np.asarray(paths[leg], dtype=np.float64)
                cum = np.concatenate(
                    [[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
                )
                n = max(2, int(cum[-1] / PARTICLE_SPACING_M))
                holders = [
                    self._place(Placement("particle", (0.0, 0.0, 0.0), 0.0), loop_np, instance=True)
                    for _ in range(n)
                ]
                self.particles.append(_Particles(k, j, pts, cum, holders))
        self._move_particles(0.0, None)

    def _build_levels(self) -> None:
        pzr = self.nodes["pressurizer"]
        self.pzr_water = self._place(Placement("water_surface", (0.0, 0.0, 0.0), 0.0), pzr)
        self.pzr_water.setScale(PZR_WATER_RADIUS_M, PZR_WATER_RADIUS_M, 1.0)
        self.sg_water = []
        for k in range(self.loops):
            sg = self.nodes[f"sg{k + 1}"]
            w = self._place(Placement("water_surface", (0.0, 0.0, 0.0), 0.0), sg)
            w.setScale(SG_WATER_RADIUS_M, SG_WATER_RADIUS_M, 1.0)
            self.sg_water.append(w)

    def _build_effects(self) -> None:
        self.plumes = []
        for name in ("cooling_tower1", "cooling_tower2"):
            tower = self.nodes[name]
            self.plumes.append(
                self._place(Placement("plume", (0.0, 0.0, PLUME_BASE_Z), 0.0), tower, instance=True)
            )
        self.beacons = [
            self._place(Placement("beacon", pos, 0.0), self.site, instance=True)
            for pos in BEACON_SITES
        ]

    def add_lights(self) -> None:
        """Sun (with shadows) and ambient light on the world, plus the sky colour."""
        from panda3d.core import AmbientLight, DirectionalLight

        sun = DirectionalLight("sun")
        sun.setColor(SUN_COLOUR)
        sun.setShadowCaster(True, SUN_SHADOW_PX, SUN_SHADOW_PX)
        lens = sun.getLens()
        lens.setFilmSize(SUN_FILM_M, SUN_FILM_M)
        lens.setNearFar(-300, 500)
        sun_np = self.root.attachNewNode(sun)
        sun_np.setHpr(*SUN_HPR)
        self.root.setLight(sun_np)
        amb = AmbientLight("ambient")
        amb.setColor(AMBIENT)
        self.root.setLight(self.root.attachNewNode(amb))
        work = DirectionalLight("work_light")  # no shadows: lights the inside under the dome
        work.setColor(WORK_LIGHT)
        self.work_light = self.root.attachNewNode(work)
        self.work_light.setHpr(*WORK_LIGHT_HPR)
        self._apply_work_light()

    def add_sky(self, env: Environment) -> None:
        """Show the generated sky behind the plant and add distance haze in its horizon colour."""
        from panda3d.core import Fog

        self.skybox = env.skybox
        self.skybox.reparentTo(self.root)
        fog = Fog("haze")
        fog.setColor(*env.haze_rgb)
        fog.setExpDensity(HAZE_DENSITY_PER_M)
        self.root.setFog(fog)

    def _apply_work_light(self) -> None:
        light = getattr(self, "work_light", None)
        if light is None:
            return
        if self.zone in INSIDE_ZONES:
            self.interior.setLight(light)
        else:
            self.interior.clearLight(light)

    # -- zones ----------------------------------------------------------------------------------
    def _parts(self, holder: Any, part: str) -> list[Any]:
        return list(holder.findAllMatches(f"**/{part}.*"))

    def _show_cutaway(self, holder: Any, cut: bool) -> None:
        for n in self._parts(holder, "shell"):
            n.show() if not cut else n.hide()
        for n in self._parts(holder, "cutaway"):
            n.show() if cut else n.hide()

    def set_zone(self, zone: Zone) -> CameraPreset:
        """Show a zone (cutaways, lifted head, hidden roofs); returns its default camera."""
        self.zone = zone
        inside = zone in INSIDE_ZONES
        self._apply_work_light()
        self._show_cutaway(self.nodes["containment"], inside)
        self._show_cutaway(self.vessel, zone in ("vessel", "assembly"))
        for k in range(self.loops):
            self._show_cutaway(self.nodes[f"sg{k + 1}"], zone == "containment")
        self._show_cutaway(self.nodes["pressurizer"], zone == "containment")
        self.head_holder().setZ(HEAD_LIFT_M if zone in ("vessel", "assembly") else 0.0)
        hall = self.nodes["turbine_hall"]
        hall.hide() if zone == "turbine_hall" else hall.show()
        aux = self.nodes["auxiliary_building"]
        aux.hide() if zone == "control_room" else aux.show()
        return CAMERAS[zone]

    # -- live mapping -------------------------------------------------------------------------
    def _move_particles(self, dt_s: float, vis: VisualState | None) -> None:
        for p in self.particles:
            if vis is not None:
                p.offset_m += vis.particle_speed_m_s[p.loop][p.leg] * dt_s
                rgb = vis.leg_rgb[p.loop][p.leg]
            n = len(p.holders)
            spacing = float(p.cum[-1]) / n
            for i, h in enumerate(p.holders):
                q = path_point(p.points, p.cum, i * spacing + p.offset_m)
                h.setPos(float(q[0]), float(q[1]), float(q[2]))
                if vis is not None:
                    h.setColorScale(rgb[0], rgb[1], rgb[2], 1.0)

    def apply(self, vis: VisualState, dt_s: float) -> None:
        """Show ``vis``; ``dt_s`` is the plant time since the last call (moves the animations)."""
        a = self.applied
        for k in range(self.loops):
            piping = self.nodes[f"loop{k + 1}_piping"]
            for j, leg in enumerate(LEGS):
                rgb = vis.leg_rgb[k][j]
                for n in self._parts(piping, leg):
                    n.setColorScale(rgb[0], rgb[1], rgb[2], 1.0)
                a.leg_rgb[(k, leg)] = rgb
            self._pump_heading[k] = (self._pump_heading[k] + 360.0 * vis.pump_rev_s[k] * dt_s) % 360
            for n in self._parts(self.nodes[f"rcp{k + 1}"], "rotor"):
                n.setH(self._pump_heading[k])
        a.pump_heading_deg = list(self._pump_heading)
        self._turbine_roll = (self._turbine_roll + 360.0 * vis.turbine_rev_s * dt_s) % 360.0
        for n in self._parts(self.nodes["turbine"], "rotor"):
            n.setMat(_roll_about_turbine_axis(self._turbine_roll))
        a.turbine_roll_deg = self._turbine_roll
        for off, (h, bank) in self.clusters.items():
            z = CORE_BOTTOM_Z + CLUSTER_TOP_GAP_M + (1.0 - vis.rod_insertion[bank]) * ACTIVE_H
            h.setZ(z)
            a.cluster_z[off] = z
        a.glow = []
        for h, g in zip(self.assemblies, vis.assembly_glow, strict=True):
            scale = glow_scale(g)
            h.setColorScale(*scale)
            a.glow.append(scale)
        lo, hi = PZR_LEVEL_Z
        a.pzr_water_z = lo + vis.pressurizer_level * (hi - lo)
        self.pzr_water.setZ(a.pzr_water_z)
        lo, hi = SG_LEVEL_Z
        a.sg_water_z = [lo + lv * (hi - lo) for lv in vis.sg_level]
        for w, z in zip(self.sg_water, a.sg_water_z, strict=True):
            w.setZ(z)
        a.plume_scale = vis.plume
        for p in self.plumes:
            if vis.plume < PLUME_MIN:
                p.hide()
            else:
                p.show()
                p.setScale(vis.plume)
        self._beacon_phase = (self._beacon_phase + BEACON_HZ * dt_s) % 1.0
        a.beacon_lit = vis.beacon and self._beacon_phase < BEACON_DUTY
        for b in self.beacons:
            b.show() if a.beacon_lit else b.hide()
        self._move_particles(dt_s, vis)
        a.wall_text = wall_display_text(vis)
        self.wall_text.setText(a.wall_text)

    def set_lod_scale(self, scale: float) -> int:
        """Multiply every LOD switch distance by ``scale`` (render quality).

        ``scale`` < 1 switches to coarser levels sooner (Low); > 1 keeps detail further out
        (High). Panda3D's own ``LODNode.set_lod_scale`` multiplies the *camera distance*
        instead, so it gets ``1 / scale``.

        Returns:
            The number of LOD nodes changed.
        """
        if scale <= 0.0:
            raise ValueError(f"LOD scale must be positive, got {scale}")
        nodes = self.root.findAllMatches("**/+LODNode")
        for np_ in nodes:
            np_.node().setLodScale(1.0 / scale)
        return int(nodes.getNumPaths())

    def destroy(self) -> None:
        """Remove the world from the scene graph."""
        self.root.removeNode()


TURBINE_AXIS_Z = 3.0


def _roll_about_turbine_axis(deg: float) -> Any:
    """Rotation of the turbine rotor about its own axis (local x, at z = 3 m)."""
    from panda3d.core import LMatrix4f, LVector3f

    to = LMatrix4f.translateMat(0.0, 0.0, -TURBINE_AXIS_Z)
    rot = LMatrix4f.rotateMat(deg, LVector3f(1.0, 0.0, 0.0))
    back = LMatrix4f.translateMat(0.0, 0.0, TURBINE_AXIS_Z)
    return to * rot * back
