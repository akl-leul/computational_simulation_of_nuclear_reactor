"""Guided tour: inlet → hottest fuel region → gap close-up → outlet (master prompt §4B.4).

Each stop has a camera pose and a short caption. Captions are templates filled from the
result: no number in them is hard-coded. Stops are linked by the eased camera transitions of
:mod:`.presets`.

Owner: Siyam S. Buzuneh · Geleta S. Jarso (fuel and gap captions).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import textwrap

import numpy as np

from radtherm.visualization.camera.presets import (
    CameraPreset,
    CameraState,
    apply_camera,
    preset_state,
    transition,
)
from radtherm.visualization.flow.field import FlowField
from radtherm.visualization.reactor_3d import TEXT_COLOR, TEXT_SIZE, ChannelScene
from radtherm.visualization.snapshots import field_at

__all__ = ["CAPTION_POSITION", "GuidedTour", "TourStop", "guided_tour"]

END_VIEW_DIRECTION = (1.0, -1.0, 0.35)
"""Inlet/outlet views look at the channel end from this direction."""
END_FRAME_PITCHES = 6.0
"""Inlet/outlet views frame this many pitches."""
CAPTION_POSITION = (0.02, 0.90)
CAPTION_WIDTH_CHARS = 60
"""Captions are wrapped at this many characters so they fit the view."""
DEFAULT_HOLD_FRAMES = 60
DEFAULT_TRANSITION_FRAMES = 45


@dataclass(frozen=True)
class TourStop:
    """One stop: name, camera pose, caption and the model height it shows (m)."""

    name: str
    camera: CameraState
    caption: str
    z_m: float


def _end_view(scene: ChannelScene, z_display: float) -> CameraState:
    pitch = scene.case.geometry.rod_pitch_m
    direction = np.asarray(END_VIEW_DIRECTION) / np.linalg.norm(END_VIEW_DIRECTION)
    distance = END_FRAME_PITCHES * pitch
    focal = np.array([0.0, 0.0, z_display])
    position = focal + direction * distance
    view = focal - position
    up = np.array([0.0, 0.0, 1.0]) - np.dot([0.0, 0.0, 1.0], view) / np.dot(view, view) * view
    up = up / np.linalg.norm(up)
    return CameraState(
        (float(position[0]), float(position[1]), float(position[2])),
        (0.0, 0.0, float(z_display)),
        (float(up[0]), float(up[1]), float(up[2])),
    )


def guided_tour(scene: ChannelScene, flow: FlowField | None = None) -> list[TourStop]:
    """The four tour stops for the scene's result (at the scene's time for a transient)."""
    flow = flow or FlowField(scene.result)
    time_s = scene.time_s if scene.time_s is not None else 0.0
    snap = flow.at(time_s)
    field = field_at(scene.result, scene.time_s)
    unit, sym = scene.unit, scene.unit.value
    g = scene.case.geometry
    scale = scene.axial_scale
    length = flow.length_m

    def temp(kelvin: float) -> float:
        return float(unit.convert(kelvin))

    t_in = float(snap.T_bulk_nodes_K[0])
    t_out = float(snap.T_bulk_nodes_K[-1])
    inlet = TourStop(
        "inlet",
        _end_view(scene, 0.0),
        f"Inlet: coolant enters at {temp(t_in):.1f} {sym}, u = {snap.velocity_m_s[0]:.2f} m/s, "
        f"Re = {snap.reynolds[0]:,.0f} ({snap.regimes[0]}).",
        0.0,
    )
    k = int(np.argmax(field.T_fuel_K[:, 0]))
    z_hot = float(flow.z_cells_m[k])
    hot_state = preset_state(
        CameraPreset.ISOMETRIC,
        (-g.rod_pitch_m, g.rod_pitch_m, -g.rod_pitch_m, g.rod_pitch_m,
         z_hot * scale - 4 * g.rod_pitch_m, z_hot * scale + 4 * g.rod_pitch_m),
    )  # fmt: skip
    hottest = TourStop(
        "hottest fuel region",
        hot_state,
        f"Peak centreline temperature here: {temp(field.T_fuel_K[k, 0]):.0f} {sym} at "
        f"z = {z_hot:.2f} m ({100.0 * z_hot / length:.0f} % of L).",
        z_hot,
    )
    gap_state = preset_state(
        CameraPreset.GAP_CLOSE_UP,
        scene.plotter.bounds,
        hot_z=z_hot * scale,
        gap_radii=(g.fuel_radius_m, g.clad_outer_radius_m),
    )
    t_fs = float(field.T_fuel_K[k, -1])
    t_ci = float(field.T_clad_K[k, 0])
    gap_um = (g.clad_inner_radius_m - g.fuel_radius_m) * 1e6
    gap = TourStop(
        "gap close-up",
        gap_state,
        f"Across the {gap_um:.0f} µm gap the temperature drops {t_fs - t_ci:.0f} K "
        f"(fuel surface {temp(t_fs):.0f} {sym} to clad inner {temp(t_ci):.0f} {sym}).",
        z_hot,
    )
    dp_kPa = float(snap.pressure_faces_Pa[0] - snap.pressure_faces_Pa[-1]) / 1e3
    outlet = TourStop(
        "outlet",
        _end_view(scene, length * scale),
        f"Outlet: coolant leaves at {temp(t_out):.1f} {sym} (+{t_out - t_in:.1f} K); "
        f"channel pressure drop {dp_kPa:.1f} kPa.",
        length,
    )
    return [inlet, hottest, gap, outlet]


class GuidedTour:
    """Plays the tour on a scene: eased transitions between stops, caption on screen.

    Args:
        scene: The channel scene.
        stops: Tour stops (default :func:`guided_tour`).
    """

    def __init__(self, scene: ChannelScene, stops: list[TourStop] | None = None) -> None:
        self.scene = scene
        self.plotter: Any = scene.plotter
        self.stops = stops if stops is not None else guided_tour(scene)
        self.caption = ""

    def show(self, index: int) -> TourStop:
        """Jump to stop ``index`` and show its caption."""
        stop = self.stops[index]
        apply_camera(self.plotter, stop.camera)
        self._caption(stop.caption)
        return stop

    def frames(
        self,
        *,
        hold: int = DEFAULT_HOLD_FRAMES,
        transition_frames: int = DEFAULT_TRANSITION_FRAMES,
    ) -> list[tuple[CameraState, str]]:
        """(camera, caption) per frame: hold at each stop, eased moves between them."""
        out: list[tuple[CameraState, str]] = []
        for k, stop in enumerate(self.stops):
            out += [(stop.camera, stop.caption)] * hold
            if k + 1 < len(self.stops):
                nxt = self.stops[k + 1]
                out += [
                    (s, nxt.caption)
                    for s in transition(stop.camera, nxt.camera, transition_frames)[1:-1]
                ]
        return out

    def apply_frame(self, frame: tuple[CameraState, str]) -> None:
        """Show one frame from :meth:`frames`."""
        camera, caption = frame
        apply_camera(self.plotter, camera)
        self._caption(caption)

    def _caption(self, text: str) -> None:
        if text == self.caption and "tour_caption" in self.plotter.actors:
            return
        self.plotter.add_text(
            textwrap.fill(text, CAPTION_WIDTH_CHARS),
            position=CAPTION_POSITION,
            viewport=True,
            font_size=TEXT_SIZE + 2,
            color=TEXT_COLOR,
            name="tour_caption",
        )
        self.caption = text

    def close(self) -> None:
        """Remove the caption."""
        if "tour_caption" in self.plotter.actors:
            self.plotter.remove_actor("tour_caption", reset_camera=False, render=False)
        self.caption = ""
