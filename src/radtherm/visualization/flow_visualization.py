"""Coolant flow animation on the 3D channel scene (master prompt §4B.3, §4B.5).

:class:`FlowAnimation` adds tracer particles, optional trails, velocity arrows, the near-wall T_w
band and the wall pressure band to a :class:`~radtherm.visualization.reactor_3d.ChannelScene`. It
also shows the flow state, a mass-flow gauge, the event timeline and the playback speed. Each
frame updates point coordinates and scalars in place; nothing is rebuilt. Everything is labelled
"Flow visualization from 1D model — not CFD".

Time: the animation clock is simulation time. A frame of wall time Δt_wall advances it by
Δt_wall × speed (0.01–1, default 0.05, shown as "Slow motion 20×"). For a transient result the
clock runs over [0, t_end] (looping or stopping at the end). The particles, their colours and
the scene's solid colours follow the snapshot nearest the clock.

No Qt: the GUI (Phase 12) calls :meth:`FlowAnimation.advance` from its timer.

Owner: Siyam S. Buzuneh · Leul A. Kassahun (API for the Flow tab).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pyvista as pv
from numpy.typing import NDArray

from radtherm.visualization.flow.field import FlowField, FlowSnapshot
from radtherm.visualization.flow.glyphs import (
    BAND_LABEL,
    pressure_band,
    update_wall_band,
    velocity_glyphs,
    wall_band,
)
from radtherm.visualization.flow.particles import JITTER_LABEL, ParticleSettings, ParticleSystem
from radtherm.visualization.reactor_3d import (
    COOLANT_COLORMAP,
    TEXT_COLOR,
    TEXT_SIZE,
    ChannelScene,
    theta_nodes,
)
from radtherm.visualization.scene.quality import QualityLevel
from radtherm.visualization.snapshots import hottest_slice
from radtherm.visualization.timeline import (
    FlowState,
    TimelineEvent,
    flow_state,
    timeline_events,
)

__all__ = [
    "DEFAULT_SPEED",
    "FLOW_LABEL",
    "FRAME_DT_S",
    "SPEED_RANGE",
    "FlowAnimation",
    "speed_indicator",
]

FLOW_LABEL = "Flow visualization from 1D model — not CFD"
DEFAULT_SPEED = 0.05
SPEED_RANGE = (0.01, 1.0)
FRAME_DT_S = 1.0 / 30.0
"""Wall time of one frame for :meth:`FlowAnimation.step` and recordings (30 fps)."""
PARTICLE_POINT_SIZE = {QualityLevel.HIGH: 6.0, QualityLevel.MEDIUM: 5.0, QualityLevel.LOW: 3.0}
GAUGE_WIDTH = 20
"""Characters in the text mass-flow gauge."""
GAUGE_MAX_FRACTION = 1.5
"""The gauge is full at this multiple of the nominal ṁ."""
GLYPH_LENGTH_PITCH = 0.6
"""Display length of the fastest arrow, in pitches."""
BAND_OPACITY = 0.45
PRESSURE_BAND_OPACITY = 0.25
TRAIL_OPACITY = 0.5
STATUS_POSITION = (0.01, 0.87)
LABEL_POSITION = (0.01, 0.05)
SPEED_POSITION = (0.40, 0.95)
EVENTS_POSITION = (0.01, 0.10)
JITTER_POSITION = (0.01, 0.15)
BAND_LABEL_POSITION = (0.01, 0.20)


def speed_indicator(speed: float) -> str:
    """On-screen playback text: "Real time" at 1×, else "Slow motion N×"."""
    if speed >= 1.0:
        return "Real time"
    return f"Slow motion {1.0 / speed:.3g}×"


def _gauge(fraction: float) -> str:
    filled = round(GAUGE_WIDTH * min(max(fraction / GAUGE_MAX_FRACTION, 0.0), 1.0))
    return "[" + "#" * filled + "-" * (GAUGE_WIDTH - filled) + "]"


class FlowAnimation:
    """Tracer-particle animation driven by a result's computed flow.

    Args:
        scene: The Phase 10 channel scene (its result is animated).
        settings: Particle options.
        speed: Playback speed (simulation s per wall s), 0.01–1.
        loop: For transients: restart at t = 0 after t_end (else pause there).
        trails: Draw particle trails.
        glyphs: Draw velocity arrows on a slice at the hottest fuel height.
        wall_band: Draw the near-wall T_w band.
        pressure: Draw the wall pressure band.
        hide_coolant: Hide the translucent coolant volume so particles are visible.
    """

    def __init__(
        self,
        scene: ChannelScene,
        settings: ParticleSettings | None = None,
        *,
        speed: float = DEFAULT_SPEED,
        loop: bool = True,
        trails: bool = False,
        glyphs: bool = False,
        wall_band: bool = True,
        pressure: bool = False,
        hide_coolant: bool = True,
    ) -> None:
        self.scene = scene
        self.plotter: Any = scene.plotter
        self._labels: dict[str, str] = {}
        self._actors: list[str] = []
        self._text_actors: dict[str, Any] = {}
        self.flow = FlowField(scene.result)
        start = scene.time_s if scene.time_s is not None else 0.0
        if self.flow.is_transient:
            start = float(self.flow.times_s[0]) if scene.time_s is None else start
        self.particles = ParticleSystem(self.flow, settings, time_s=start)
        self.time_s = float(start)
        self.speed = DEFAULT_SPEED
        self.set_speed(speed)
        self.loop = loop
        self.playing = False
        self.show_trails = trails
        self.show_glyphs = glyphs
        self.show_wall_band = wall_band
        self.show_pressure = pressure
        self.wall_band_visible = True
        self.events: tuple[TimelineEvent, ...] = timeline_events(scene.case)
        self.frame_callbacks: list[Callable[[FlowAnimation], None]] = []
        self._previous_mass_flow = self.particles.snapshot.mass_flow_kg_s
        self._geometry_key: tuple[Any, ...] | None = None
        self.particle_mesh = pv.PolyData(self.particles.positions(scene.axial_scale))
        self.trail_mesh = self._trail_polydata()
        self.band_mesh: pv.PolyData | None = None
        if hide_coolant:
            scene.set_coolant_visible(False)
        self._add_particles()
        self._refresh_geometry()
        self._update_frame_data()
        self._draw_labels()

    # -- public API ---------------------------------------------------------------------------
    @property
    def snapshot(self) -> FlowSnapshot:
        """The flow snapshot in use."""
        return self.particles.snapshot

    @property
    def state(self) -> FlowState:
        """Current flow state from the computed ṁ."""
        return flow_state(
            self.snapshot.mass_flow_kg_s,
            self.flow.nominal_mass_flow_kg_s,
            self._previous_mass_flow,
        )

    def set_speed(self, speed: float) -> None:
        """Playback speed (simulation s per wall s).

        Raises:
            ValueError: Outside 0.01–1.
        """
        lo, hi = SPEED_RANGE
        if not lo <= speed <= hi:
            raise ValueError(f"playback speed must be in [{lo}, {hi}], got {speed}")
        self.speed = float(speed)
        if self._labels:
            self._draw_labels()

    def play(self) -> None:
        """Start the clock (the GUI timer calls :meth:`advance`)."""
        self.playing = True

    def pause(self) -> None:
        """Stop the clock."""
        self.playing = False

    def set_wall_band_visible(self, on: bool) -> None:
        """Show or hide the near-wall band (hidden while riding, so the rod stays in view)."""
        self.wall_band_visible = on
        if "flow_wall_band" in self.plotter.actors:
            self.plotter.actors["flow_wall_band"].SetVisibility(on)
        label = self._text_actors.get("flow_band_label")
        if label is not None:
            label.SetVisibility(on)

    def refresh(self) -> None:
        """Redraw without advancing (after a scene change such as the axial scale)."""
        self._update_frame_data()
        self._draw_labels()

    def step(self, n_frames: int = 1) -> None:
        """Advance ``n_frames`` frames of ``FRAME_DT_S`` wall time, playing or not."""
        for _ in range(n_frames):
            self._advance_sim(FRAME_DT_S * self.speed)

    def advance(self, dt_wall_s: float) -> None:
        """Timer tick: advance by ``dt_wall_s`` × speed of simulation time if playing."""
        if self.playing:
            self._advance_sim(dt_wall_s * self.speed)

    def set_time(self, time_s: float) -> None:
        """Jump the clock (transients: also the scene's solid colours)."""
        if self.flow.is_transient:
            lo, hi = float(self.flow.times_s[0]), self.flow.end_time_s
            if not lo <= time_s <= hi:
                raise ValueError(f"t = {time_s:g} s is outside the run [{lo:g}, {hi:g}] s")
        self._set_clock(float(time_s))
        self._update_frame_data()
        self._draw_labels()

    def jump_to_event(self, index: int) -> TimelineEvent:
        """Jump to event ``index`` of the timeline.

        Raises:
            IndexError: If there is no such event.
        """
        event = self.events[index]
        self.set_time(event.time_s)
        return event

    def next_event(self) -> TimelineEvent | None:
        """Jump to the first event after the clock (None if there is none)."""
        for k, event in enumerate(self.events):
            if event.time_s > self.time_s + 1e-12:
                return self.jump_to_event(k)
        return None

    def previous_event(self) -> TimelineEvent | None:
        """Jump to the last event before the clock (None if there is none)."""
        for k in range(len(self.events) - 1, -1, -1):
            if self.events[k].time_s < self.time_s - 1e-12:
                return self.jump_to_event(k)
        return None

    def bind_keys(self) -> None:
        """Keys in an interactive PyVista window: space play/pause, s step, n / p events."""
        self.plotter.add_key_event("space", lambda: self.pause() if self.playing else self.play())
        self.plotter.add_key_event("s", self.step)
        self.plotter.add_key_event("n", self.next_event)
        self.plotter.add_key_event("p", self.previous_event)

    def texts(self) -> list[str]:
        """Every visible on-screen flow label (for tests and accessibility)."""
        return [
            text
            for name, text in self._labels.items()
            if name not in self._text_actors or self._text_actors[name].GetVisibility()
        ]

    # -- clock --------------------------------------------------------------------------------
    def _set_clock(self, time_s: float) -> None:
        previous_snapshot = self.particles.snapshot
        self.time_s = time_s
        self.particles.set_time(time_s)
        if self.particles.snapshot is not previous_snapshot:
            self._previous_mass_flow = previous_snapshot.mass_flow_kg_s
            if self.flow.is_transient:
                self.scene.set_time(time_s)

    def _advance_sim(self, dt_sim: float) -> None:
        if self.flow.is_transient:
            t = self.time_s + dt_sim
            end = self.flow.end_time_s
            if t > end:
                if self.loop:
                    t = float(self.flow.times_s[0]) + (t - end)
                    t = min(t, end)
                else:
                    t = end
                    self.playing = False
            self._set_clock(t)
        else:
            self.time_s += dt_sim
        self.particles.advance(dt_sim)
        self._update_frame_data()
        self._draw_labels()
        for callback in self.frame_callbacks:
            callback(self)

    # -- drawing ------------------------------------------------------------------------------
    def _add(self, name: str, mesh: pv.DataSet, **kwargs: Any) -> None:
        self.plotter.add_mesh(mesh, name=name, reset_camera=False, **kwargs)
        if name not in self._actors:
            self._actors.append(name)

    def _remove(self, name: str) -> None:
        if name in self._actors:
            self.plotter.remove_actor(name, reset_camera=False, render=False)
            self._actors.remove(name)

    def _add_particles(self) -> None:
        quality = self.scene.quality
        self.particle_mesh.point_data["T_b"] = self.scene.unit.convert(
            self.particles.bulk_temperature_K()
        )
        self._add(
            "flow_particles",
            self.particle_mesh,
            scalars="T_b",
            cmap=COOLANT_COLORMAP,
            clim=self.scene.coolant_range,
            show_scalar_bar=False,
            point_size=PARTICLE_POINT_SIZE[quality],
            render_points_as_spheres=quality is not QualityLevel.LOW,
            lighting=False,
        )
        if self.show_trails:
            self._add(
                "flow_trails",
                self.trail_mesh,
                scalars="T_b",
                cmap=COOLANT_COLORMAP,
                clim=self.scene.coolant_range,
                show_scalar_bar=False,
                opacity=TRAIL_OPACITY,
                lighting=False,
            )

    def _trail_polydata(self) -> pv.PolyData:
        k, n = self.particles.trail.shape[:2]
        points = self.particles.trail.reshape(k * n, 3).copy()
        ids = np.arange(k * n).reshape(k, n).T  # (n, k): particle i's points, oldest first
        lines = np.column_stack([np.full(n, k), ids]).ravel()
        mesh = pv.PolyData(points, lines=lines)
        mesh.point_data["T_b"] = np.zeros(k * n)
        return mesh

    def _refresh_geometry(self) -> None:
        """Rebuild the bands and arrows when the scene's scale or cut changes."""
        scene = self.scene
        key = (scene.axial_scale, scene.cutaway or scene.exploded, scene.quality, id(self.snapshot))
        if key == self._geometry_key:
            return
        geometry_changed = self._geometry_key is None or key[:3] != self._geometry_key[:3]
        self._geometry_key = key
        theta = theta_nodes(scene.settings.angular_resolution, cutaway=key[1])
        if self.show_wall_band:
            if geometry_changed or self.band_mesh is None:
                self.band_mesh = wall_band(self.flow, self.snapshot, theta, scene.axial_scale)
                self._paint_band()
                self._add(
                    "flow_wall_band",
                    self.band_mesh,
                    scalars="T_wall_K_display",
                    cmap=COOLANT_COLORMAP,
                    clim=self.scene.coolant_range,
                    show_scalar_bar=False,
                    opacity=BAND_OPACITY,
                    lighting=False,
                )
                self.plotter.actors["flow_wall_band"].SetVisibility(self.wall_band_visible)
            else:
                update_wall_band(self.band_mesh, self.flow, self.snapshot, scene.axial_scale)
                self._paint_band()
        if self.show_pressure:
            band = pressure_band(self.flow, self.snapshot, theta, scene.axial_scale)
            band.point_data["p_MPa"] = band.point_data["pressure_Pa"] / 1e6
            self._add(
                "flow_pressure_band",
                band,
                scalars="p_MPa",
                cmap="viridis",
                show_scalar_bar=False,
                opacity=PRESSURE_BAND_OPACITY,
                lighting=False,
            )
        if self.show_glyphs:
            field_index = hottest_slice(self._field())
            z = float(self.flow.z_cells_m[field_index])
            arrows = velocity_glyphs(
                self.flow,
                self.snapshot,
                self.particles.constants,
                z,
                scene.axial_scale,
                arrow_length_m=GLYPH_LENGTH_PITCH * self.flow.case.geometry.rod_pitch_m,
            )
            self._add("flow_glyphs", arrows, color=TEXT_COLOR, lighting=False)

    def _paint_band(self) -> None:
        assert self.band_mesh is not None
        kelvin = np.asarray(self.band_mesh.point_data["T_wall_K"])
        self.band_mesh.point_data["T_wall_K_display"] = self.scene.unit.convert(kelvin)

    def _field(self) -> Any:
        from radtherm.visualization.snapshots import field_at

        return field_at(self.scene.result, self.time_s if self.flow.is_transient else None)

    def _update_frame_data(self) -> None:
        """In-place update of the particle (and trail) coordinates and colours."""
        self._refresh_geometry()
        scale = self.scene.axial_scale
        positions = self.particles.positions(scale)
        self.particle_mesh.points = positions
        temps = self.scene.unit.convert(self.particles.bulk_temperature_K())
        self.particle_mesh.point_data["T_b"] = temps
        if self.show_trails:
            trail = self.particles.trail.copy()
            trail[..., 2] *= scale
            k, n = trail.shape[:2]
            self.trail_mesh.points = trail.reshape(k * n, 3)
            self.trail_mesh.point_data["T_b"] = np.tile(temps, k)

    def _text(self, name: str, text: str, position: tuple[float, float], size: int) -> None:
        """Add a label once; afterwards only change its text when it changes (cheap per frame)."""
        if self._labels.get(name) == text:
            return
        actor = self._text_actors.get(name)
        if actor is not None and name in self.plotter.actors:
            actor.input = text
        else:
            self._text_actors[name] = self.plotter.add_text(
                text,
                position=position,
                viewport=True,
                font_size=size,
                color=TEXT_COLOR,
                name=name,
            )
        self._labels[name] = text
        if name not in self._actors:
            self._actors.append(name)

    def _draw_labels(self) -> None:
        snap = self.snapshot
        fraction = snap.mass_flow_kg_s / self.flow.nominal_mass_flow_kg_s
        status = (
            f"{self.state.value}   mass flow {snap.mass_flow_kg_s:.3f} kg/s "
            f"({100.0 * fraction:.0f} %) "
            f"{_gauge(fraction)}"
        )
        self._text("flow_status", status, STATUS_POSITION, TEXT_SIZE)
        self._text("flow_label", FLOW_LABEL, LABEL_POSITION, TEXT_SIZE)
        self._text("flow_speed", speed_indicator(self.speed), SPEED_POSITION, TEXT_SIZE + 2)
        if self.events:
            marks = "   ".join(
                ("▶ " if abs(e.time_s - self.time_s) < 1e-12 else "") + e.label for e in self.events
            )
            self._text("flow_events", f"events: {marks}", EVENTS_POSITION, TEXT_SIZE)
        if self.particles.settings.jitter > 0.0:
            self._text("flow_jitter", JITTER_LABEL, JITTER_POSITION, TEXT_SIZE)
        if self.show_wall_band:
            self._text("flow_band_label", BAND_LABEL, BAND_LABEL_POSITION, TEXT_SIZE)

    def close(self) -> None:
        """Remove every flow actor and show the coolant volume again."""
        for name in list(self._actors):
            self._remove(name)
        self._labels.clear()
        self._text_actors.clear()
        self.scene.set_coolant_visible(True)

    def velocity_samples(self) -> NDArray[np.float64]:
        """Axial speed of every particle now (m/s), for tests and the HUD."""
        return self.particles.velocities()
