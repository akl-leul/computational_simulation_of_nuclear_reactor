"""Facade between the GUI / CLI and the Power Plant add-on (``plant``, ``plant3d``).

The Qt side (``interface/plant``) reaches the plant only through this module (ADR-0001). It never
imports Panda3D or the plant model directly. Panda3D is optional: :func:`plant3d_availability`
says whether the 3D world can run, and :class:`PlantView3D` imports the engine only when it is
opened.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import numpy as np
from numpy.typing import NDArray

from radtherm.plant3d.callouts import Callout
from radtherm.plant3d.info import SYSTEMS, CardValue, InfoCard
from radtherm.plant3d.navigation import (
    LEVELS,
    NAV_MODES,
    NavInput,
    NavMode,
    Pose,
    breadcrumbs,
    parent_level,
)
from radtherm.plant3d.quality import (
    DEFAULT_QUALITY,
    QUALITY_NAMES,
    QUALITY_PRESETS,
    QualityName,
    QualityPreset,
    recommend_quality,
    resolve_quality,
)
from radtherm.plant3d.tour import TourTimeline
from radtherm.utils.exceptions import PlantRuntimeError

if TYPE_CHECKING:
    from radtherm.domain.results import SteadyResult, TransientResult
    from radtherm.plant.commands import Command
    from radtherm.plant.config import PlantConfig
    from radtherm.plant.runtime import PlantRuntime, TrendSample
    from radtherm.plant.scenarios import ScenarioResult
    from radtherm.plant.state import HotRodStatus, PlantState
    from radtherm.plant3d.engine import Engine, EngineInfo, FrameStats
    from radtherm.plant3d.info import ValueHistory
    from radtherm.plant3d.interaction import Interaction
    from radtherm.plant3d.layout import CameraPreset
    from radtherm.plant3d.mapping import VisualState
    from radtherm.plant3d.navigation import Navigator
    from radtherm.plant3d.panda_input import PandaInput
    from radtherm.plant3d.world import PlantWorld

__all__ = [
    "LEVELS",
    "NAV_MODES",
    "PLANT_DISCLAIMER",
    "QUALITY_NAMES",
    "QUALITY_PRESETS",
    "SYSTEMS",
    "ZONES",
    "Callout",
    "CardValue",
    "InfoCard",
    "MapShape",
    "NavInput",
    "NavMode",
    "PlantSession",
    "PlantView3D",
    "Pose",
    "QualityName",
    "QualityPreset",
    "SavedView",
    "TourTimeline",
    "ViewMode",
    "breadcrumbs",
    "list_plant_scenarios",
    "minimap_shapes",
    "parent_level",
    "plant3d_availability",
    "resolve_quality",
    "run_plant_scenario",
    "teleport_names",
]

_log = logging.getLogger(__name__)

PLANT_DISCLAIMER = (
    "Generic educational PWR — simplified model — not for operator training or safety analysis."
)
"""Honesty label shown on the splash, About, the plant tab and the 3D watermark."""

ViewMode = Literal["embedded", "offscreen", "window"]
ZoneName = Literal["site", "containment", "vessel", "assembly", "turbine_hall", "control_room"]
ZONES: tuple[ZoneName, ...] = (
    "site",
    "containment",
    "vessel",
    "assembly",
    "turbine_hall",
    "control_room",
)
"""The 3D zones, coarse to fine (the single rod is the PyVista hand-off, M7)."""
TOUR_FPS = 24
"""Default frame rate of the tour video."""
LABEL_W_PX = 150.0
"""Callout label width."""
LABEL_H_PX = 20.0
"""Callout label height."""
CAMERA_NEAR_M = 0.05
CAMERA_FAR_M = 6000.0
WALK_NEAR_M = 0.05


@dataclass(frozen=True)
class SavedView:
    """Where the 3D camera was: zone, pose and navigation mode (restored after a hand-off)."""

    zone: ZoneName
    pose: Pose
    mode: NavMode


@dataclass(frozen=True)
class MapShape:
    """One outline on the minimap (m, world frame): a rectangle or a circle."""

    kind: Literal["rect", "circle"]
    x0: float
    y0: float
    x1: float = 0.0
    y1: float = 0.0
    radius: float = 0.0
    name: str = ""


def minimap_shapes(zone: ZoneName) -> tuple[tuple[float, float, float, float], list[MapShape]]:
    """Map extent (x0, y0, x1, y1) and outlines of the zone's walk obstacles, for the minimap."""
    from radtherm.plant3d.layout import walk_world

    world = walk_world(zone)
    shapes = [
        MapShape("rect", b.lo[0], b.lo[1], b.hi[0], b.hi[1], name=b.name) for b in world.boxes
    ]
    shapes += [
        MapShape("circle", c.centre[0], c.centre[1], radius=c.radius, name=c.name)
        for c in world.cylinders
    ]
    shapes += [
        MapShape("circle", g.centre[0], g.centre[1], radius=g.r_out, name="containment wall")
        for g in world.rings
    ]
    return world.bounds, shapes


def teleport_names() -> list[str]:
    """The teleport menu entries, in order."""
    from radtherm.plant3d.layout import TELEPORTS

    return list(TELEPORTS)


class PlantSession:
    """The running plant: a :class:`~radtherm.plant.runtime.PlantRuntime` on its threads.

    The GUI submits commands and reads :meth:`latest` from its frame timer.
    """

    def __init__(
        self,
        cfg: PlantConfig | None = None,
        *,
        hot_rod: bool = True,
        power_fraction: float = 1.0,
        rod_auto: bool = True,
    ) -> None:
        from radtherm.plant.config import load_plant_config
        from radtherm.plant.runtime import PlantRuntime

        self.cfg = cfg or load_plant_config()
        self.runtime: PlantRuntime = PlantRuntime(
            self.cfg, hot_rod=hot_rod, power_fraction=power_fraction, rod_auto=rod_auto
        )

    def start(self) -> None:
        """Start the physics (and hot-rod) threads."""
        self.runtime.start()

    def stop(self) -> None:
        """Stop the threads."""
        self.runtime.stop()

    @property
    def running(self) -> bool:
        """Whether the physics thread is alive."""
        return self.runtime.running

    def submit(self, command: Command) -> None:
        """Queue a plant or time-control command."""
        self.runtime.submit(command)

    def latest(self) -> PlantState:
        """The newest published snapshot."""
        return self.runtime.bus.latest()

    def trends(self) -> list[TrendSample]:
        """The trend ring buffer (1 Hz plant time), oldest first."""
        return self.runtime.bus.trends()

    def events(self) -> list[tuple[float, str]]:
        """The event log (plant time, text), oldest first."""
        return self.runtime.bus.events()

    def write_log(self, out_dir: Path) -> list[Path]:
        """Write the session trends and events as CSV into ``out_dir``.

        Raises:
            ExportError: If the files cannot be written.
        """
        from radtherm.plant.logbook import write_session_log

        return write_session_log(self.trends(), self.events(), out_dir)

    def hot_rod_result(self) -> tuple[SteadyResult | TransientResult, HotRodStatus] | None:
        """The hot rod's latest field result and its status (None without the hot rod).

        This is what "Enter fuel rod" shows in the PyVista rod scene and Ride the Flow; the
        status's peaks come from the same result.
        """
        return self.runtime.hot_rod_result()


def list_plant_scenarios() -> list[tuple[str, str]]:
    """``(stem, name)`` of the bundled plant scenarios, sorted by stem.

    Raises:
        PlantConfigError: If a bundled scenario does not validate.
    """
    from radtherm.plant.scenarios import list_scenarios

    return list_scenarios()


def run_plant_scenario(
    name_or_path: str | Path,
    out_dir: Path | None = None,
    *,
    hot_rod: bool = False,
    config: Path | None = None,
) -> tuple[ScenarioResult, list[Path]]:
    """Load and run a scenario headless; write its CSV files if ``out_dir`` is given.

    Args:
        name_or_path: A bundled scenario stem or the path of a TOML scenario file.
        out_dir: Folder for ``trends.csv``, ``events.csv`` and ``checks.csv`` (None: no files).
        hot_rod: Also run the hot-rod fuel-channel solver alongside the plant.
        config: Plant TOML (None: the bundled generic 4-loop PWR).

    Raises:
        PlantConfigError: Unknown or invalid scenario or plant configuration.
        PlantError: If the model leaves its range during the run.
        ExportError: If the files cannot be written.
    """
    from radtherm.plant.config import load_plant_config
    from radtherm.plant.scenarios import load_scenario, run_scenario, write_scenario_result

    scenario = load_scenario(name_or_path)
    cfg = load_plant_config(config)
    _log.info("plant scenario %r: %.0f s", scenario.name, scenario.duration_s)
    result = run_scenario(scenario, cfg, hot_rod=hot_rod)
    files = write_scenario_result(result, out_dir) if out_dir is not None else []
    return result, files


def plant3d_availability() -> tuple[bool, str]:
    """``(True, "")`` if Panda3D and the plant extras are installed, else ``(False, reason)``."""
    from radtherm.plant3d import availability

    return availability()


class PlantView3D:
    """The one 3D plant view of the process (Panda3D allows a single engine).

    Typical use from Qt: :meth:`open` with the host widget's handle, call :meth:`step` from a
    timer, :meth:`resize` on resize events, :meth:`close` when the tab or window closes.
    """

    def __init__(self) -> None:
        self._engine: Engine | None = None
        self.instances = 0
        self.world: PlantWorld | None = None
        self.zone: ZoneName = "site"
        self.visual: VisualState | None = None
        self._last_time_s: float | None = None
        self.nav: Navigator | None = None
        self._panda_input: PandaInput | None = None
        self.interaction: Interaction | None = None
        self.state: PlantState | None = None
        self.history: ValueHistory | None = None
        self.quality: QualityPreset = QUALITY_PRESETS[DEFAULT_QUALITY]

    @property
    def is_open(self) -> bool:
        """Whether the 3D view has a render target."""
        return self._engine is not None and self._engine.is_open

    @property
    def info(self) -> EngineInfo | None:
        """Renderer, mode and size of the open view."""
        return self._engine.info if self._engine is not None else None

    def open(
        self,
        mode: ViewMode,
        size: tuple[int, int],
        *,
        parent_handle: int | None = None,
        pbr: bool | None = None,
        shadows: bool | None = None,
        work_dir: Path | None = None,
        cfg: PlantConfig | None = None,
        quality: QualityName = DEFAULT_QUALITY,
    ) -> EngineInfo:
        """Open the engine's render target and build the plant world.

        Args:
            mode: Embedded in ``parent_handle``, off-screen buffer, or own window.
            size: Width, height (px).
            parent_handle: Native window handle for ``"embedded"``.
            pbr: simplepbr shading (None: from the quality preset; False: fixed function). If
                the PBR pipeline cannot start, the view falls back to fixed-function shading.
            shadows: Sun shadows (None: from the quality preset; needs ``pbr``).
            work_dir: Folder for the generated assets (``<work_dir>/assets``); default: the
                per-user asset cache.
            cfg: Plant configuration (default: the bundled generic 4-loop PWR).
            quality: Render quality preset (MSAA, LOD distances, frame interval; see
                :mod:`radtherm.plant3d.quality`).

        Raises:
            PlantRuntimeError: If Panda3D is missing or the driver refuses the window.
            PlantConfigError: If the plant or asset configuration is invalid.
            ExportError: If the assets cannot be generated.
        """
        ok, reason = plant3d_availability()
        if not ok:
            raise PlantRuntimeError(reason)
        from radtherm.plant.config import load_plant_config
        from radtherm.plant3d.assets import ensure_assets
        from radtherm.plant3d.engine import get_engine
        from radtherm.plant3d.sky import make_environment
        from radtherm.plant3d.world import SKY, SUN_HPR, PlantWorld

        self.cfg = cfg or load_plant_config()
        assets = ensure_assets(work_dir / "assets" if work_dir is not None else None)
        engine = get_engine()
        if engine.is_open:
            engine.close()
        preset = QUALITY_PRESETS[quality]
        use_pbr = preset.pbr if pbr is None else pbr
        use_shadows = preset.shadows if shadows is None else shadows
        try:
            info = engine.open(
                mode,
                size,
                parent_handle=parent_handle,
                pbr=use_pbr,
                shadows=use_shadows,
                msaa=preset.msaa,
            )
        except PlantRuntimeError as exc:
            if not use_pbr or "PBR" not in str(exc):
                raise
            _log.warning("3D view: %s; falling back to fixed-function shading", exc)
            use_pbr = False
            info = engine.open(
                mode, size, parent_handle=parent_handle, pbr=False, shadows=False, msaa=preset.msaa
            )
        self.quality = preset
        self._engine = engine
        if self.world is not None:
            self.world.destroy()
        self.world = PlantWorld(
            engine.base.loader,
            engine.base.render,
            assets,
            tuple(b.name for b in self.cfg.rod_banks),
            self.cfg.loops,
        )
        self.world.add_lights()
        engine.base.setBackgroundColor(*SKY)
        if info.pbr:
            env = make_environment(SUN_HPR)
            engine.set_environment(env.env_map)
            self.world.add_sky(env)
        self.instances = sum(self.world.counts.values())
        self._last_time_s = None
        from radtherm.plant3d.info import ValueHistory
        from radtherm.plant3d.interaction import Interaction

        self.interaction = Interaction(self.world, engine.base)
        self.history = ValueHistory()
        from radtherm.plant3d.layout import preset_pose, walk_world
        from radtherm.plant3d.navigation import Navigator

        self.nav = Navigator(preset_pose("site"), walk_world("site"))
        if mode != "offscreen":
            from radtherm.plant3d.panda_input import PandaInput

            self._panda_input = PandaInput(engine.base)
        engine.base.camLens.setNearFar(CAMERA_NEAR_M, CAMERA_FAR_M)
        self.world.set_lod_scale(preset.lod_scale)
        engine.set_watermark(PLANT_DISCLAIMER)
        self.set_zone("site")
        return info

    @property
    def recommended_quality(self) -> QualityName | None:
        """The quality the GPU probe suggests for the open view (None if closed)."""
        info = self.info
        return recommend_quality(info.renderer, info.gl_version) if info is not None else None

    def _need_open(self) -> tuple[PlantWorld, Navigator]:
        if self.world is None or self._engine is None or self.nav is None:
            raise PlantRuntimeError("the 3D plant view is not open")
        return self.world, self.nav

    def _show_pose(self, pose: Pose) -> None:
        assert self._engine is not None
        cam = self._engine.base.cam
        cam.setPos(*pose.pos)
        cam.lookAt(*pose.target)

    def _world_zone(self, world: PlantWorld, zone: ZoneName) -> CameraPreset:
        preset = world.set_zone(zone)
        if self.interaction is not None:  # the zone resets shells: keep the user's cutaways
            for key in tuple(self.interaction.cut):
                self.interaction.set_cutaway(key, True)
        return preset

    def set_zone(self, zone: ZoneName, *, animate: bool = False) -> None:
        """Show a zone and move the camera to its default view (smoothly if ``animate``).

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        from radtherm.plant3d.layout import walk_world

        world, nav = self._need_open()
        preset = self._world_zone(world, zone)
        pose = Pose(preset.pos, preset.target)
        self.zone = zone
        if animate:
            nav.go_to(pose, walk_world(zone))
        else:
            nav.world = walk_world(zone)
            if nav.mode == "walk":
                nav.mode = "orbit"
            nav.jump_to(pose)
        self._show_pose(nav.pose)

    def up_one_level(self) -> ZoneName | None:
        """Go to the zoom level above the current zone (None at the site).

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        up = parent_level(self.zone)
        if up is None:
            return None
        self.set_zone(up, animate=True)  # type: ignore[arg-type]
        return self.zone

    def teleport(self, name: str) -> None:
        """Jump to a named place of the teleport menu (zone, pose and navigation mode).

        Raises:
            PlantRuntimeError: If the view is closed.
            KeyError: For an unknown name.
        """
        from radtherm.plant3d.layout import TELEPORTS, walk_world

        world, nav = self._need_open()
        place = TELEPORTS[name]
        self._world_zone(world, place.zone)
        self.zone = place.zone
        nav.world = walk_world(place.zone)
        nav.mode = place.mode
        nav.jump_to(place.pose)
        self._show_pose(nav.pose)

    def go_to_xy(self, x: float, y: float) -> None:
        """Move over the map point (x, y): walk there, or slide the orbit / fly view over it.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        _, nav = self._need_open()
        pose = nav.pose
        if nav.mode == "walk":
            d = pose.direction
            eye = (x, y, pose.pos[2])
            nav.jump_to(Pose(eye, (x + float(d[0]), y + float(d[1]), eye[2] + float(d[2]))))
        else:
            dx, dy = x - pose.target[0], y - pose.target[1]
            moved = Pose(
                (pose.pos[0] + dx, pose.pos[1] + dy, pose.pos[2]),
                (x, y, pose.target[2]),
            )
            nav.go_to(moved)
        self._show_pose(nav.pose)

    def set_nav_mode(self, mode: NavMode) -> None:
        """Orbit, fly or walk from the current view.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        _, nav = self._need_open()
        nav.set_mode(mode)
        self._show_pose(nav.pose)

    @property
    def nav_mode(self) -> NavMode:
        """The current navigation mode."""
        return self.nav.mode if self.nav is not None else "orbit"

    def navigate(self, inp: NavInput | None, dt_s: float) -> Pose | None:
        """Move the camera for one frame of input (None: poll the Panda3D window, if any).

        Returns:
            The new pose (None when closed).
        """
        if self.nav is None or not self.is_open:
            return None
        if inp is None:
            inp = self._panda_input.take() if self._panda_input is not None else NavInput()
        pose = self.nav.update(inp, dt_s)
        self._show_pose(pose)
        return pose

    def camera_pose(self) -> Pose | None:
        """The camera pose (None when closed)."""
        return self.nav.pose if self.nav is not None else None

    def save_view(self) -> SavedView | None:
        """Zone, pose and mode, to come back to after the rod hand-off."""
        if self.nav is None:
            return None
        return SavedView(self.zone, self.nav.pose, self.nav.mode)

    def restore_view(self, view: SavedView) -> None:
        """Return to a saved view exactly.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        from radtherm.plant3d.layout import walk_world

        world, nav = self._need_open()
        self._world_zone(world, view.zone)
        self.zone = view.zone
        nav.world = walk_world(view.zone)
        nav.mode = view.mode
        nav.jump_to(view.pose)
        self._show_pose(nav.pose)

    def update(self, state: PlantState) -> VisualState:
        """Show a plant snapshot (call before :meth:`step`); animations advance by plant time.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        if self.world is None:
            raise PlantRuntimeError("the 3D plant view is not open")
        from radtherm.plant3d.mapping import visual_state

        vis = visual_state(state, self.cfg)
        last = self._last_time_s
        dt = max(state.time_s - last, 0.0) if last is not None else 0.0
        self.world.apply(vis, dt)
        self._last_time_s = state.time_s
        self.visual = vis
        self.state = state
        if self.history is not None and self.interaction is not None:
            keys = self.interaction.selected[:1]
            if keys:
                self.history.add(state.time_s, self.card(keys[0]).values)
        return vis

    # -- interaction (M8) ---------------------------------------------------------------------
    def _need_interaction(self) -> Interaction:
        if self.interaction is None or not self.is_open:
            raise PlantRuntimeError("the 3D plant view is not open")
        return self.interaction

    def pick(self, nx: float, ny: float) -> str | None:
        """Pickable part under a view point (−1 … 1 left→right, bottom→top), or None.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        return self._need_interaction().pick(nx, ny)

    def hover(self, key: str | None) -> None:
        """Tint the part under the mouse (None clears; no-op when closed)."""
        if self.interaction is not None:
            self.interaction.hover(key)

    def card(self, key: str) -> InfoCard:
        """Info card of a part for the last shown snapshot.

        Raises:
            PlantRuntimeError: Before the first :meth:`update`.
            KeyError: For an unknown part.
        """
        if self.state is None:
            raise PlantRuntimeError("no plant state shown yet")
        from radtherm.plant3d.info import info_card

        return info_card(key, self.state, self.cfg, self.visual)

    def select(self, key: str | None) -> InfoCard | None:
        """Select a part (tint it, start its sparklines) and return its card; None clears.

        Raises:
            PlantRuntimeError: If the view is closed, or before the first :meth:`update`.
        """
        ix = self._need_interaction()
        if key is None:
            ix.select(())
            return None
        card = self.card(key)
        if ix.selected[:1] != (key,):
            assert self.history is not None
            self.history.clear()
            assert self.state is not None
            self.history.add(self.state.time_s, card.values)
        ix.select([key])
        return card

    def highlight_system(self, system: str | None) -> tuple[str, ...]:
        """Tint every part of a system (None clears); returns the parts.

        Raises:
            PlantRuntimeError: If the view is closed.
            ValueError: For an unknown system.
        """
        ix = self._need_interaction()
        if system is None:
            ix.select(())
            return ()
        if system not in SYSTEMS:
            raise ValueError(f"unknown system {system!r}; expected one of {SYSTEMS}")
        from radtherm.plant3d.info import system_keys

        keys = system_keys(system, self.cfg)
        ix.select(keys)
        return keys

    def card_history(self) -> dict[str, tuple[float, ...]]:
        """Sparkline series of the selected card's values."""
        if self.history is None or self.state is None or self.interaction is None:
            return {}
        keys = self.interaction.selected[:1]
        if not keys:
            return {}
        return {v.key: self.history.series(v.key) for v in self.card(keys[0]).values}

    def set_xray(self, on: bool) -> None:
        """See-through outer shells.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        self._need_interaction().set_xray(on)

    @property
    def xray(self) -> bool:
        """Whether x-ray is on."""
        return self.interaction is not None and self.interaction.xray

    def has_cutaway(self, key: str) -> bool:
        """The part can be shown cut open (False when closed)."""
        return self.interaction is not None and self.interaction.has_cutaway(key)

    def is_cut(self, key: str) -> bool:
        """The part is shown cut open."""
        return self.interaction is not None and key in self.interaction.cut

    def set_cutaway(self, key: str, on: bool) -> bool:
        """Show a part cut open or whole; False if it has no cutaway.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        return self._need_interaction().set_cutaway(key, on)

    def focus(self, key: str, *, animate: bool = True) -> Pose | None:
        """Fly the camera to frame a part (orbit mode); returns the target pose.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        ix = self._need_interaction()
        _, nav = self._need_open()
        pose = ix.focus_pose(key, nav.pose)
        if pose is None:
            return None
        if nav.mode == "walk":
            nav.mode = "orbit"
        if animate:
            nav.go_to(pose)
        else:
            nav.jump_to(pose)
        self._show_pose(nav.pose)
        return pose

    def take_pointer(self) -> tuple[tuple[float, float] | None, tuple[float, float] | None]:
        """Click and pointer position in the Panda3D window (−1 … 1, y up); mirror mode: None."""
        if self._panda_input is None:
            return None, None
        return self._panda_input.take_click(), self._panda_input.pointer()

    def show_labels(
        self, on: bool, label_w: float = LABEL_W_PX, label_h: float = LABEL_H_PX
    ) -> int:
        """Draw (or clear) callout labels for the current zone's major parts; returns the count.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        from radtherm.plant3d.info import zone_label_keys

        ix = self._need_interaction()
        shown = (
            self.callouts(list(zone_label_keys(self.zone, self.cfg)), label_w, label_h)
            if on
            else []
        )
        ix.draw_callouts(shown)
        return len(shown)

    # -- guided tour (M9) -----------------------------------------------------------------------
    def tour_poses(self, timeline: TourTimeline) -> list[Pose]:
        """Camera pose of every stop: the zone's own view, or framing the stop's part.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        from radtherm.plant3d.layout import preset_pose

        ix = self._need_interaction()
        poses = []
        for stop in timeline.stops:
            base = preset_pose(stop.zone)  # type: ignore[arg-type]
            framed = ix.focus_pose(stop.key, base) if stop.key is not None else None
            poses.append(framed or base)
        return poses

    def show_tour(self, timeline: TourTimeline, poses: list[Pose], t_s: float) -> str:
        """Put the camera and caption where the tour is at ``t_s``; returns the caption.

        The caption is filled from the last shown snapshot (see :meth:`update`).

        Raises:
            PlantRuntimeError: If the view is closed or nothing was shown yet.
        """
        from radtherm.plant3d.layout import walk_world
        from radtherm.plant3d.tour import caption, tour_pose

        ix = self._need_interaction()
        world, nav = self._need_open()
        if self.state is None:
            raise PlantRuntimeError("no plant state shown yet")
        i, pose = tour_pose(timeline, poses, t_s)
        stop = timeline.stops[i]
        if stop.zone != self.zone:
            zone: ZoneName = stop.zone  # type: ignore[assignment]
            self._world_zone(world, zone)
            self.zone = zone
            nav.world = walk_world(zone)
        if nav.mode == "walk":
            nav.mode = "orbit"
        nav.jump_to(pose)
        self._show_pose(pose)
        text = caption(stop, self.state)
        if text != ix.caption:
            ix.draw_caption(text)
        return text

    def end_tour(self) -> None:
        """Clear the tour caption (no-op when closed)."""
        if self.interaction is not None:
            self.interaction.draw_caption("")

    def export_tour(
        self,
        path: Path,
        state_at: Callable[[float], PlantState],
        *,
        fps: int = TOUR_FPS,
        timeline: TourTimeline | None = None,
        progress: Callable[[int, int], None] | None = None,
    ) -> int:
        """Render the guided tour to an MP4 file; returns the number of frames written.

        Args:
            path: The ``.mp4`` file.
            state_at: The plant snapshot to show at each tour time (e.g. a fixed snapshot,
                or a recorded scenario).
            fps: Frames per second.
            timeline: The tour (default: the bundled one).
            progress: Called with (frame, total) after every frame.

        Raises:
            PlantRuntimeError: If the view is closed.
            ExportError: If the video cannot be written.
        """
        from radtherm.visualization.recording import Recorder

        self._need_open()
        tl = timeline or TourTimeline()
        times = tl.frame_times(fps)
        saved = self.save_view()
        frames = 0
        try:
            self.update(state_at(0.0))
            poses = self.tour_poses(tl)
            with Recorder(path, fps=fps) as rec:
                for t in times:
                    self.update(state_at(t))
                    self.show_tour(tl, poses, t)
                    self.step()
                    rec.add_frame(self.frame_rgb())
                    frames += 1
                    if progress is not None:
                        progress(frames, len(times))
        finally:
            self.end_tour()
            if saved is not None and self.is_open:
                self.restore_view(saved)
        _log.info("tour video %s: %d frames at %g fps", path, frames, fps)
        return frames

    def callouts(self, keys: list[str], label_w: float, label_h: float) -> list[Callout]:
        """Non-overlapping labels with leader lines for parts, in view pixels.

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        from radtherm.plant3d.callouts import layout_callouts
        from radtherm.plant3d.info import pickable

        ix = self._need_interaction()
        titles = {k: pickable(k, self.cfg).title for k in keys}
        win = ix.base.win
        anchors = ix.anchors(keys, titles)
        return layout_callouts(anchors, win.getXSize(), win.getYSize(), label_w, label_h)

    def step(self) -> None:
        """Render one frame (no-op when closed)."""
        if self.is_open and self._engine is not None:
            self._engine.step()

    def resize(self, size: tuple[int, int]) -> None:
        """Follow the host widget size."""
        if self._engine is not None:
            self._engine.resize(size)

    def stats(self) -> FrameStats | None:
        """Frame-time statistics, or None when closed."""
        return self._engine.stats() if self.is_open and self._engine is not None else None

    def frame_rgb(self) -> NDArray[np.uint8]:
        """The last frame as an ``(h, w, 3)`` array (for mirroring into Qt and for tests).

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        if not self.is_open or self._engine is None:
            raise PlantRuntimeError("the 3D plant view is not open")
        return self._engine.frame_rgb()

    def frame_bgra(self) -> tuple[memoryview, int, int] | None:
        """The last frame as raw BGRA rows (bottom row first) and its size: the Qt mirror's path.

        Returns:
            None while no frame is in RAM yet (the mirror keeps its previous image).

        Raises:
            PlantRuntimeError: If the view is closed.
            ExportError: If the view is not off-screen.
        """
        if not self.is_open or self._engine is None:
            raise PlantRuntimeError("the 3D plant view is not open")
        return self._engine.frame_bgra()

    def screenshot(self, path: Path) -> Path:
        """Save the last frame (PNG / JPG by suffix).

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        if not self.is_open or self._engine is None:
            raise PlantRuntimeError("the 3D plant view is not open")
        return self._engine.screenshot(path)

    def close(self) -> None:
        """Close the render target and drop the scene."""
        if self._panda_input is not None:
            self._panda_input.close()
            self._panda_input = None
        self.nav = None
        if self.interaction is not None:
            self.interaction.destroy()
            self.interaction = None
        self.history = None
        self.state = None
        if self.world is not None:
            self.world.destroy()
            self.world = None
        if self._engine is not None:
            self._engine.close()
        self._engine = None
        self.visual = None
