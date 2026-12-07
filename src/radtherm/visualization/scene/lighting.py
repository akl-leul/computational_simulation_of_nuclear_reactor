"""Three-point lighting and a procedural environment cubemap (master prompt §4B.1).

The environment is generated in code (sky → horizon → ground gradient along +z) so that no
HDRI has to be downloaded or bundled (Phase 10, Q1). It drives PBR reflections only; the
background stays the plotter's background colour.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pyvista as pv
from numpy.typing import NDArray

__all__ = [
    "ENVIRONMENT_FACE_PX",
    "LIGHT_RIG",
    "environment_cubemap",
    "three_point_lights",
]

ENVIRONMENT_FACE_PX = 64
SKY_RGB = (0.62, 0.74, 0.90)
HORIZON_RGB = (0.92, 0.92, 0.90)
GROUND_RGB = (0.22, 0.21, 0.20)

LIGHT_RIG: dict[str, tuple[tuple[float, float, float], float]] = {
    "key": ((1.0, -1.2, 1.0), 0.85),
    "fill": ((-1.2, -0.4, 0.35), 0.35),
    "rim": ((0.2, 1.4, 0.8), 0.55),
}
"""Light name → (direction from the scene centre, intensity)."""
LIGHT_DISTANCE_DIAGONALS = 3.0
"""Lights sit this many bounding-box diagonals from the scene centre."""


def _gradient(up: NDArray[np.float64]) -> NDArray[np.uint8]:
    """RGB for direction z-components ``up`` in [-1, 1] (sky above, ground below)."""
    sky = np.array(SKY_RGB)
    horizon = np.array(HORIZON_RGB)
    ground = np.array(GROUND_RGB)
    t = np.clip(up, -1.0, 1.0)[..., None]
    above = horizon + (sky - horizon) * np.sqrt(np.clip(t, 0.0, 1.0))
    below = horizon + (ground - horizon) * np.sqrt(np.clip(-t, 0.0, 1.0))
    rgb = np.where(t >= 0.0, above, below)
    return np.asarray(np.round(rgb * 255.0), dtype=np.uint8)


def _face_directions(face: int, n: int) -> NDArray[np.float64]:
    """Unit directions (n, n, 3) of a cubemap face (OpenGL order +X, −X, +Y, −Y, +Z, −Z)."""
    a = (np.arange(n) + 0.5) / n * 2.0 - 1.0
    u, v = np.meshgrid(a, -a)  # v runs top → bottom
    one = np.ones_like(u)
    faces = (
        (one, v, -u),
        (-one, v, u),
        (u, one, -v),
        (u, -one, v),
        (u, v, one),
        (-u, v, -one),
    )
    x, y, z = faces[face]
    d = np.stack([x, y, z], axis=-1)
    return np.asarray(d / np.linalg.norm(d, axis=-1, keepdims=True), dtype=np.float64)


def environment_cubemap(size_px: int = ENVIRONMENT_FACE_PX) -> pv.Texture:
    """Procedural sky/ground cubemap texture with +z up."""
    texture = pv.Texture()  # type: ignore[no-untyped-call]  # PyVista stub gap
    texture.mipmap = True
    texture.interpolate = True
    texture.color_mode = "direct"
    texture.cube_map = True
    for face in range(6):
        rgb = _gradient(_face_directions(face, size_px)[..., 2])
        image = pv.ImageData(dimensions=(size_px, size_px, 1))
        image.point_data["rgb"] = rgb[::-1].reshape(-1, 3)
        texture.SetInputDataObject(face, image)
    return texture


def three_point_lights(bounds: Sequence[float]) -> list[pv.Light]:
    """Key, fill and rim scene lights placed around ``bounds`` (xmin, xmax, ymin, ...)."""
    b = np.asarray(bounds, dtype=float)
    centre = np.array([(b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0, (b[4] + b[5]) / 2.0])
    diagonal = float(np.linalg.norm(b[1::2] - b[0::2])) or 1.0
    lights: list[pv.Light] = []
    for name, (direction, intensity) in LIGHT_RIG.items():
        d = np.asarray(direction, dtype=float)
        position = centre + d / np.linalg.norm(d) * LIGHT_DISTANCE_DIAGONALS * diagonal
        light = pv.Light(
            position=tuple(position),
            focal_point=tuple(centre),
            intensity=intensity,
            light_type="scene light",
        )
        light.positional = False
        lights.append(light)
        del name
    return lights
