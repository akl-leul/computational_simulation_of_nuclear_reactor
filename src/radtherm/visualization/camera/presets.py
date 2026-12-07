"""Camera presets with smooth transitions (master prompt §4B.1).

Presets are computed from the scene bounds (display coordinates), so they follow the axial
scale and the assembly toggle. Transitions interpolate position, focal point, view-up and view
angle with smoothstep easing; the caller (the GUI timer) applies one state per frame.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import numpy as np
from numpy.typing import NDArray

__all__ = [
    "DEFAULT_TRANSITION_FRAMES",
    "DEFAULT_VIEW_ANGLE_DEG",
    "CameraPreset",
    "CameraState",
    "apply_camera",
    "interpolate",
    "preset_state",
    "smoothstep",
    "transition",
]

DEFAULT_VIEW_ANGLE_DEG = 30.0
DEFAULT_TRANSITION_FRAMES = 30
FRAMING_MARGIN = 1.15
"""Distance factor so the framed object does not touch the window edge."""
ISOMETRIC_DIRECTION = (1.0, -1.0, 0.8)
SIDE_DIRECTION = (0.0, -1.0, 0.0)
GAP_VIEW_DIRECTION = (0.35, -1.0, 0.25)
"""Camera direction for the gap close-up: from the removed quarter onto the θ = 0 cut face."""
GAP_FRAME_FACTOR = 4.0
"""The gap close-up frames this many times the clad outer radius (pellet rim, gap, clad)."""


class CameraPreset(StrEnum):
    """Named camera views."""

    ISOMETRIC = "isometric"
    TOP = "top-down cross-section"
    SIDE = "side elevation"
    GAP_CLOSE_UP = "gap close-up"
    ASSEMBLY = "assembly overview"


@dataclass(frozen=True)
class CameraState:
    """A camera pose (display coordinates)."""

    position: tuple[float, float, float]
    focal_point: tuple[float, float, float]
    view_up: tuple[float, float, float]
    view_angle_deg: float = DEFAULT_VIEW_ANGLE_DEG

    def as_pyvista(self) -> list[tuple[float, float, float]]:
        """``[position, focal_point, view_up]`` for ``Plotter.camera_position``."""
        return [self.position, self.focal_point, self.view_up]


def _vec(v: Sequence[float]) -> NDArray[np.float64]:
    return np.asarray(v, dtype=np.float64)


def _tuple(v: NDArray[np.float64]) -> tuple[float, float, float]:
    return (float(v[0]), float(v[1]), float(v[2]))


def _orthonormal_up(up: NDArray[np.float64], view: NDArray[np.float64]) -> NDArray[np.float64]:
    """``up`` made perpendicular to ``view`` and unit length."""
    v = view / np.linalg.norm(view)
    u = up - np.dot(up, v) * v
    norm = float(np.linalg.norm(u))
    if norm < 1e-12:  # up parallel to the view: pick any perpendicular
        u = np.cross(v, np.array([1.0, 0.0, 0.0]))
        if np.linalg.norm(u) < 1e-12:
            u = np.cross(v, np.array([0.0, 1.0, 0.0]))
        norm = float(np.linalg.norm(u))
    return np.asarray(u / norm, dtype=np.float64)


def _state(
    focal: NDArray[np.float64],
    direction: Sequence[float],
    distance: float,
    up: Sequence[float],
    view_angle: float = DEFAULT_VIEW_ANGLE_DEG,
) -> CameraState:
    d = _vec(direction)
    d = d / np.linalg.norm(d)
    position = focal + d * distance
    view_up = _orthonormal_up(_vec(up), focal - position)
    return CameraState(_tuple(position), _tuple(focal), _tuple(view_up), view_angle)


def _distance_for(size: float, view_angle: float = DEFAULT_VIEW_ANGLE_DEG) -> float:
    """Distance at which an object of ``size`` fills the view (with margin)."""
    return FRAMING_MARGIN * 0.5 * size / math.tan(math.radians(view_angle) / 2.0)


def preset_state(
    preset: CameraPreset,
    bounds: Sequence[float],
    *,
    hot_z: float | None = None,
    gap_radii: tuple[float, float] | None = None,
) -> CameraState:
    """Camera state of ``preset`` for a scene with ``bounds`` (xmin, xmax, ymin, ymax, zmin, zmax).

    Args:
        preset: The preset.
        bounds: Scene bounds in display coordinates.
        hot_z: Display z of the hottest slice (TOP and GAP_CLOSE_UP); default the centre.
        gap_radii: (R_f, r_co) for GAP_CLOSE_UP.

    Raises:
        ValueError: If GAP_CLOSE_UP is requested without ``gap_radii``.
    """
    b = _vec(bounds)
    lo, hi = b[0::2], b[1::2]
    centre = (lo + hi) / 2.0
    extent = hi - lo
    diagonal = float(np.linalg.norm(extent)) or 1.0
    z_focus = centre[2] if hot_z is None else hot_z
    if preset in (CameraPreset.ISOMETRIC, CameraPreset.ASSEMBLY):
        return _state(centre, ISOMETRIC_DIRECTION, _distance_for(diagonal), (0.0, 0.0, 1.0))
    if preset is CameraPreset.SIDE:
        size = float(max(extent[0], extent[2]))
        return _state(centre, SIDE_DIRECTION, _distance_for(size), (0.0, 0.0, 1.0))
    if preset is CameraPreset.TOP:
        focal = np.array([centre[0], centre[1], z_focus])
        size = float(max(extent[0], extent[1]))
        distance = _distance_for(size)  # the scene clips everything above the focal plane
        return _state(focal, (0.0, 0.0, 1.0), distance, (0.0, 1.0, 0.0))
    if gap_radii is None:
        raise ValueError("the gap close-up needs gap_radii = (R_f, r_co)")
    r_f, r_co = gap_radii
    focal = np.array([(r_f + r_co) / 2.0, 0.0, z_focus])
    distance = _distance_for(GAP_FRAME_FACTOR * r_co)
    return _state(focal, GAP_VIEW_DIRECTION, distance, (0.0, 0.0, 1.0))


def smoothstep(t: float) -> float:
    """Ease-in-out 3t² − 2t³ on [0, 1] (clamped)."""
    s = min(max(t, 0.0), 1.0)
    return s * s * (3.0 - 2.0 * s)


def interpolate(a: CameraState, b: CameraState, t: float) -> CameraState:
    """Eased interpolation between two camera states (t = 0 → a, t = 1 → b)."""
    if t <= 0.0:
        return a
    if t >= 1.0:
        return b
    s = smoothstep(t)
    position = _vec(a.position) + s * (_vec(b.position) - _vec(a.position))
    focal = _vec(a.focal_point) + s * (_vec(b.focal_point) - _vec(a.focal_point))
    up = _vec(a.view_up) + s * (_vec(b.view_up) - _vec(a.view_up))
    view = focal - position
    if float(np.linalg.norm(view)) < 1e-15:
        view = _vec(b.focal_point) - _vec(b.position)
    angle = a.view_angle_deg + s * (b.view_angle_deg - a.view_angle_deg)
    return CameraState(_tuple(position), _tuple(focal), _tuple(_orthonormal_up(up, view)), angle)


def transition(a: CameraState, b: CameraState, n_frames: int) -> list[CameraState]:
    """``n_frames`` states from ``a`` to ``b`` inclusive (n_frames ≥ 2)."""
    if n_frames < 2:
        raise ValueError(f"a transition needs at least 2 frames, got {n_frames}")
    return [interpolate(a, b, k / (n_frames - 1)) for k in range(n_frames)]


def apply_camera(plotter: Any, state: CameraState) -> None:
    """Set a PyVista plotter's camera to ``state``."""
    plotter.camera_position = state.as_pyvista()
    plotter.camera.view_angle = state.view_angle_deg
    plotter.reset_camera_clipping_range()
