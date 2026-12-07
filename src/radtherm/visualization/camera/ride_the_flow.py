"""Ride the Flow: a camera attached to a tracer particle, with a HUD (master prompt §4B.4).

The camera sits at the ridden particle (display coordinates) and looks up the channel (+z),
tilted slightly toward the rod, with the radial direction as view-up so the rod stays below
the horizon. Yaw/pitch look-around offsets come from keys or the mouse. ``release`` gives the
camera back. ``jump_to(z)`` moves the ridden particle.

The HUD shows the :mod:`radtherm.visualization.hud` values at the particle, a mini-map (channel
plus particle marker) and a sparkline of T_b travelled since the particle entered.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pyvista as pv
from numpy.typing import NDArray

from radtherm.visualization.camera.presets import CameraState, apply_camera
from radtherm.visualization.flow_visualization import FlowAnimation
from radtherm.visualization.hud import HudState, hud_lines, hud_state
from radtherm.visualization.reactor_3d import TEXT_COLOR, TEXT_SIZE

__all__ = ["LOOK_LIMIT_DEG", "RideTheFlow"]

TILT_TOWARD_ROD_DEG = 8.0
"""The view leans this much toward the rod axis."""
LOOK_LIMIT_DEG = 80.0
"""Largest pitch offset (yaw is free)."""
LOOK_STEP_DEG = 5.0
"""Look-around step per key press."""
MOUSE_DEG_PER_PIXEL = 0.25
LOOK_DISTANCE_PITCH = 4.0
"""The focal point is this many pitches ahead of the camera."""
NEAR_CLIP_M = 1e-5
RIDE_VIEW_ANGLE_DEG = 70.0
"""Wide angle: inside the subchannel the walls are close."""
HUD_POSITION = (0.01, 0.55)
MINIMAP_LOC = (0.70, 0.05)
MINIMAP_SIZE = (0.15, 0.40)
SPARK_LOC = (0.40, 0.28)
SPARK_SIZE = (0.28, 0.20)
RIDE_AXIAL_SCALE = 1.0
"""While riding, the scene is shown at true axial scale: the channel is a long corridor, as a
particle would see it (the 1:20 overview scale is restored on release)."""


def _unit(v: NDArray[np.float64]) -> NDArray[np.float64]:
    return np.asarray(v / np.linalg.norm(v), dtype=np.float64)


class RideTheFlow:
    """Camera mode that rides one particle of a :class:`FlowAnimation`.

    Args:
        animation: The running flow animation.
        particle: Index of the particle to ride (default: the most upstream particle near the
            middle of the water gap).
        text_hud: Draw the HUD text inside the 3D view (the GUI shows it in a Qt panel instead).
    """

    def __init__(
        self, animation: FlowAnimation, particle: int | None = None, *, text_hud: bool = True
    ) -> None:
        self.animation = animation
        self.text_hud = text_hud
        self.plotter: Any = animation.plotter
        ps = animation.particles
        if particle is None:
            middle = np.abs(ps.eta - 0.5) < 0.1
            candidates = np.flatnonzero(middle) if middle.any() else np.arange(ps.count)
            particle = int(candidates[np.argmin(ps.z_m[candidates])])
        if not 0 <= particle < ps.count:
            raise IndexError(f"particle {particle} does not exist (0–{ps.count - 1})")
        self.index = particle
        self.yaw_deg = 0.0
        self.pitch_deg = 0.0
        self.attached = False
        self._saved_camera: list[Any] | None = None
        self._saved_view_angle = 30.0
        self._saved_axial_scale = animation.scene.axial_scale
        self._band_was_visible = True
        self._history_z: list[float] = []
        self._history_T: list[float] = []
        self._laps = int(ps.laps[particle])
        self._charts: list[Any] = []
        self._hud_actor: Any = None
        self._marker: Any = None
        self._spark: Any = None
        self._mouse_last: tuple[int, int] | None = None
        self._observers: list[int] = []

    # -- state --------------------------------------------------------------------------------
    def hud(self) -> HudState:
        """HUD values at the ridden particle now."""
        ps = self.animation.particles
        z = float(np.clip(ps.z_m[self.index], 0.0, self.animation.flow.length_m))
        return hud_state(self.animation.flow, ps.snapshot, z, float(ps.age_s[self.index]))

    def camera_state(self) -> CameraState:
        """The ride camera pose for the particle's current position and look offsets."""
        scale = self.animation.scene.axial_scale
        position = self.animation.particles.positions(scale)[self.index]
        radial = np.array([position[0], position[1], 0.0])
        outward = _unit(radial) if np.linalg.norm(radial) > 0.0 else np.array([1.0, 0.0, 0.0])
        tilt = math.radians(TILT_TOWARD_ROD_DEG + self.pitch_deg)
        forward = _unit(np.array([0.0, 0.0, 1.0]) * math.cos(tilt) - outward * math.sin(tilt))
        yaw = math.radians(self.yaw_deg)
        c, s = math.cos(yaw), math.sin(yaw)
        rotate = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        forward = rotate @ forward
        up = rotate @ outward
        up = _unit(up - np.dot(up, forward) * forward)
        distance = LOOK_DISTANCE_PITCH * self.animation.flow.case.geometry.rod_pitch_m
        focal = position + forward * distance
        return CameraState(
            tuple(map(float, position)),  # type: ignore[arg-type]
            tuple(map(float, focal)),  # type: ignore[arg-type]
            tuple(map(float, up)),  # type: ignore[arg-type]
            RIDE_VIEW_ANGLE_DEG,
        )

    # -- attach / release ---------------------------------------------------------------------
    def attach(self) -> None:
        """Take the camera, show the HUD and follow the particle every frame."""
        if self.attached:
            return
        self._saved_camera = list(self.plotter.camera_position)
        self._saved_view_angle = float(self.plotter.camera.view_angle)
        scene = self.animation.scene
        self._saved_axial_scale = scene.axial_scale
        if scene.axial_scale != RIDE_AXIAL_SCALE:
            scene.set_axial_scale(RIDE_AXIAL_SCALE)
            self.animation.refresh()
        self.attached = True
        self._band_was_visible = self.animation.wall_band_visible
        self.animation.set_wall_band_visible(False)
        self._reset_history()
        self._add_hud()
        self.animation.frame_callbacks.append(self._on_frame)
        self.update()

    def release(self) -> None:
        """Give the camera back (restores the pose from before :meth:`attach`)."""
        if not self.attached:
            return
        self.attached = False
        if self._on_frame in self.animation.frame_callbacks:
            self.animation.frame_callbacks.remove(self._on_frame)
        self._remove_hud()
        self.animation.set_wall_band_visible(self._band_was_visible)
        scene = self.animation.scene
        if scene.axial_scale != self._saved_axial_scale:
            scene.set_axial_scale(self._saved_axial_scale)
            self.animation.refresh()
        if self._saved_camera is not None:
            self.plotter.camera_position = self._saved_camera
            self.plotter.camera.view_angle = self._saved_view_angle
            self.plotter.reset_camera_clipping_range()

    def look(self, d_yaw_deg: float = 0.0, d_pitch_deg: float = 0.0) -> None:
        """Look around: yaw is free, pitch is limited to ±LOOK_LIMIT_DEG."""
        self.yaw_deg = (self.yaw_deg + d_yaw_deg) % 360.0
        self.pitch_deg = float(
            np.clip(self.pitch_deg + d_pitch_deg, -LOOK_LIMIT_DEG, LOOK_LIMIT_DEG)
        )
        if self.attached:
            self.update()

    def jump_to(self, z_m: float) -> None:
        """Move the ridden particle to height ``z_m`` (m, model coordinates)."""
        self.animation.particles.jump_to(self.index, z_m)
        self._reset_history()
        if self.attached:
            self.update()

    def bind_controls(self) -> None:
        """Keys (r release, arrows look) and left-drag mouse look in an interactive window."""
        self.plotter.add_key_event("r", self.release)
        self.plotter.add_key_event("Left", lambda: self.look(LOOK_STEP_DEG, 0.0))
        self.plotter.add_key_event("Right", lambda: self.look(-LOOK_STEP_DEG, 0.0))
        self.plotter.add_key_event("Up", lambda: self.look(0.0, -LOOK_STEP_DEG))
        self.plotter.add_key_event("Down", lambda: self.look(0.0, LOOK_STEP_DEG))
        iren = getattr(self.plotter, "iren", None)
        if iren is None:
            return
        self._observers.append(iren.add_observer("LeftButtonPressEvent", self._mouse_down))
        self._observers.append(iren.add_observer("LeftButtonReleaseEvent", self._mouse_up))
        self._observers.append(iren.add_observer("MouseMoveEvent", self._mouse_move))

    def _mouse_down(self, *_: Any) -> None:
        self._mouse_last = tuple(self.plotter.iren.get_event_position())

    def _mouse_up(self, *_: Any) -> None:
        self._mouse_last = None

    def _mouse_move(self, *_: Any) -> None:
        if self._mouse_last is None or not self.attached:
            return
        x, y = self.plotter.iren.get_event_position()
        dx, dy = x - self._mouse_last[0], y - self._mouse_last[1]
        self._mouse_last = (x, y)
        self.look(-dx * MOUSE_DEG_PER_PIXEL, -dy * MOUSE_DEG_PER_PIXEL)

    # -- per frame ----------------------------------------------------------------------------
    def _on_frame(self, _: FlowAnimation) -> None:
        self.update()

    def update(self) -> None:
        """Move the camera to the particle and refresh the HUD."""
        laps = int(self.animation.particles.laps[self.index])
        if laps != self._laps:  # recycled at the inlet: a new ride starts
            self._laps = laps
            self._reset_history()
        state = self.hud()
        self._history_z.append(state.z_m)
        self._history_T.append(float(self.animation.scene.unit.convert(state.T_bulk_K)))
        pose = self.camera_state()
        apply_camera(self.plotter, pose)
        _, far = self.plotter.camera.clipping_range
        self.plotter.camera.clipping_range = (NEAR_CLIP_M, max(far, 1.0))
        self._update_hud(state)

    def _reset_history(self) -> None:
        self._history_z = []
        self._history_T = []

    # -- HUD drawing --------------------------------------------------------------------------
    def _add_hud(self) -> None:
        if self.text_hud:
            self._hud_actor = self.plotter.add_text(
                "",
                position=HUD_POSITION,
                viewport=True,
                font_size=TEXT_SIZE,
                color=TEXT_COLOR,
                name="ride_hud",
            )
        length = self.animation.flow.length_m
        minimap = pv.Chart2D(size=MINIMAP_SIZE, loc=MINIMAP_LOC, x_label="", y_label="z (m)")
        minimap.line([0.0, 0.0], [0.0, length], color="#B8BCC2", width=4.0)
        self._marker = minimap.scatter([0.0], [0.0], color="#FFD166", size=12, style="o")
        minimap.x_range = [-1.0, 1.0]
        minimap.y_range = [0.0, length]
        minimap.title = "position"
        spark = pv.Chart2D(size=SPARK_SIZE, loc=SPARK_LOC, x_label="z (m)", y_label="")
        spark.title = f"T_b travelled ({self.animation.scene.unit.value})"
        self._spark = spark.line([0.0], [0.0], color="#FFD166", width=2.0)
        lo, hi = self.animation.scene.coolant_range
        spark.x_range = [0.0, length]
        spark.y_range = [lo, hi]
        for chart in (minimap, spark):
            chart.background_color = (0.1, 0.1, 0.12, 0.6)
            self.plotter.add_chart(chart)
        self._charts = [minimap, spark]

    def _update_hud(self, state: HudState) -> None:
        if self._hud_actor is not None:
            self._hud_actor.input = "\n".join(hud_lines(state, self.animation.scene.unit))
        if self._marker is not None:
            self._marker.update([0.0], [state.z_m])
        if self._spark is not None and self._history_z:
            self._spark.update(self._history_z, self._history_T)

    def hud_text(self) -> str:
        """The HUD text on screen ('' when detached)."""
        return "" if self._hud_actor is None else str(self._hud_actor.input)

    def _remove_hud(self) -> None:
        if self._hud_actor is not None:
            self.plotter.remove_actor("ride_hud", reset_camera=False, render=False)
            self._hud_actor = None
        for chart in self._charts:
            self.plotter.remove_chart(chart)
        self._charts = []
        self._marker = None
        self._spark = None
        iren = getattr(self.plotter, "iren", None)
        for observer in self._observers:
            if iren is not None:
                iren.remove_observer(observer)
        self._observers = []
