"""Fly-through: a free camera kept inside the coolant region (master prompt §4B.4).

Pure state: a position in display coordinates plus yaw (about +z) and pitch. W/S move along the
view direction; A/D and Q/E (or the mouse) turn. Every move is clamped to the coolant domain:

- 0 ≤ z ≤ L · axial_scale;
- |x|, |y| ≤ p/2 − margin (the subchannel box);
- r ≥ r_co + margin (outside the rod: pushed radially out).

The margin is a fraction of the water gap p/2 − r_co.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from numpy.typing import NDArray

from radtherm.config import RadthermCase
from radtherm.visualization.camera.presets import CameraState, apply_camera

__all__ = ["FlyThroughCamera"]

MARGIN_FRACTION = 0.1
"""Collision margin as a fraction of the water gap p/2 − r_co."""
MOVE_STEP_FRACTION = 0.02
"""W/S step as a fraction of the displayed heated length."""
TURN_STEP_DEG = 5.0
PITCH_LIMIT_DEG = 85.0
FLY_VIEW_ANGLE_DEG = 70.0
NEAR_CLIP_M = 1e-5


class FlyThroughCamera:
    """Free camera confined to the coolant.

    Args:
        case: The case (geometry).
        axial_scale: Display z per model z.
    """

    def __init__(self, case: RadthermCase, axial_scale: float) -> None:
        g = case.geometry
        self.r_co = float(g.clad_outer_radius_m)
        self.half_pitch = float(g.rod_pitch_m) / 2.0
        self.margin = MARGIN_FRACTION * (self.half_pitch - self.r_co)
        self.top = float(g.heated_length_m) * axial_scale
        start_x = 0.5 * (self.r_co + self.half_pitch)
        self.position: NDArray[np.float64] = np.array([start_x, 0.0, 0.0])
        self.yaw_deg = 90.0  # facing +y …
        self.pitch_deg = 60.0  # … and mostly up the channel
        self.step_m = MOVE_STEP_FRACTION * self.top
        self.clamp()

    def direction(self) -> NDArray[np.float64]:
        """Unit view direction from yaw and pitch."""
        yaw, pitch = math.radians(self.yaw_deg), math.radians(self.pitch_deg)
        return np.array(
            [math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch)]
        )

    def contains(self, point: NDArray[np.float64], *, tol: float = 1e-12) -> bool:
        """True if ``point`` is inside the allowed (clamped) region."""
        x, y, z = (float(v) for v in point)
        limit = self.half_pitch - self.margin + tol
        return (
            -tol <= z <= self.top + tol
            and abs(x) <= limit
            and abs(y) <= limit
            and math.hypot(x, y) >= self.r_co + self.margin - tol
        )

    def clamp(self) -> None:
        """Push the position back into the allowed region."""
        x, y, z = self.position
        limit = self.half_pitch - self.margin
        x = float(np.clip(x, -limit, limit))
        y = float(np.clip(y, -limit, limit))
        z = float(np.clip(z, 0.0, self.top))
        r = math.hypot(x, y)
        r_min = self.r_co + self.margin
        if r < r_min:
            if r == 0.0:
                x, y = r_min, 0.0
            else:
                x, y = x * r_min / r, y * r_min / r
        self.position = np.array([x, y, z])

    def move(self, steps: float = 1.0) -> None:
        """Move ``steps`` steps along the view direction (negative: backwards)."""
        self.position = self.position + self.direction() * self.step_m * steps
        self.clamp()

    def turn(self, d_yaw_deg: float = 0.0, d_pitch_deg: float = 0.0) -> None:
        """Turn; pitch is limited to ±85°."""
        self.yaw_deg = (self.yaw_deg + d_yaw_deg) % 360.0
        self.pitch_deg = float(
            np.clip(self.pitch_deg + d_pitch_deg, -PITCH_LIMIT_DEG, PITCH_LIMIT_DEG)
        )

    def state(self) -> CameraState:
        """The camera pose (view-up stays as close to +z as the pitch allows)."""
        forward = self.direction()
        up = np.array([0.0, 0.0, 1.0]) - forward[2] * forward
        up = up / np.linalg.norm(up)
        focal = self.position + forward * self.step_m
        return CameraState(
            (float(self.position[0]), float(self.position[1]), float(self.position[2])),
            (float(focal[0]), float(focal[1]), float(focal[2])),
            (float(up[0]), float(up[1]), float(up[2])),
            FLY_VIEW_ANGLE_DEG,
        )

    def apply(self, plotter: Any) -> None:
        """Set ``plotter``'s camera to this pose (tiny near plane: the walls are close)."""
        apply_camera(plotter, self.state())
        _, far = plotter.camera.clipping_range
        plotter.camera.clipping_range = (NEAR_CLIP_M, max(far, 1.0))

    def bind_keys(self, plotter: Any) -> None:
        """W/S move, A/D yaw, Q/E pitch in an interactive PyVista window."""

        def act(fn: Any) -> Any:
            def run() -> None:
                fn()
                self.apply(plotter)
                plotter.render()

            return run

        plotter.add_key_event("w", act(lambda: self.move(1.0)))
        plotter.add_key_event("s", act(lambda: self.move(-1.0)))
        plotter.add_key_event("a", act(lambda: self.turn(TURN_STEP_DEG, 0.0)))
        plotter.add_key_event("d", act(lambda: self.turn(-TURN_STEP_DEG, 0.0)))
        plotter.add_key_event("q", act(lambda: self.turn(0.0, TURN_STEP_DEG)))
        plotter.add_key_event("e", act(lambda: self.turn(0.0, -TURN_STEP_DEG)))
