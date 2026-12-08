"""Procedural meshes and a minimal glTF 2.0 binary (``.glb``) writer ("assets as code").

Geometry is built in Panda3D's frame (right-handed, **Z up**, metres). glTF is Y up, so
:func:`write_glb` stores ``(x, z, -y)``. panda3d-gltf converts back on load, so a mesh that is
written and loaded keeps its coordinates.

Only NumPy is used, so assets can be generated and tested without a GPU.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import json
import math
import struct
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from radtherm.utils.exceptions import ExportError

__all__ = [
    "Material",
    "Mesh",
    "MeshNode",
    "box",
    "box_uvs",
    "cylinder",
    "extrude",
    "heightfield",
    "lathe",
    "merge",
    "read_glb_json",
    "rotation",
    "shell",
    "strut",
    "triangulate_polygon",
    "tube",
    "write_glb",
    "write_lod_glb",
]

FloatArray = NDArray[np.float64]
IndexArray = NDArray[np.uint32]

_GLB_MAGIC = 0x46546C67  # "glTF"
_GLB_VERSION = 2
_CHUNK_JSON = 0x4E4F534A  # "JSON"
_CHUNK_BIN = 0x004E4942  # "BIN\0"
_FLOAT = 5126
_UINT32 = 5125
_ARRAY_BUFFER = 34962
_ELEMENT_ARRAY_BUFFER = 34963
_TRIANGLES = 4
_LINEAR = 9729
_LINEAR_MIPMAP_LINEAR = 9987
_REPEAT = 10497
TEXTURE_FOLDER = "textures"
"""Folder (next to the .glb files) holding the shared texture PNGs."""
TEXTURE_KINDS = ("basecolor", "orm", "normal")
"""Maps of a texture set: base colour (sRGB), occlusion-roughness-metallic, normal (tangent)."""
_MIN_SEGMENTS = 3
_FULL_TURN_DEG = 360.0
_MIN_PATH_POINTS = 2
_PARALLEL_EPS = 1e-9
_Z_AXIS = 2


@dataclass(frozen=True)
class Material:
    """A glTF metallic-roughness material (linear RGBA base colour, factors in 0…1)."""

    name: str
    base_color: tuple[float, float, float, float] = (0.8, 0.8, 0.8, 1.0)
    metallic: float = 0.0
    roughness: float = 0.6
    emissive: tuple[float, float, float] = (0.0, 0.0, 0.0)
    texture: str | None = None
    """Texture set name (``textures/<name>_basecolor.png`` / ``_orm.png`` / ``_normal.png``)."""
    tile_m: float = 1.0
    """Size of one texture tile on the surface (m)."""

    def to_gltf(self, textures: dict[str, int] | None = None) -> dict[str, object]:
        """The glTF ``materials[]`` entry.

        Args:
            textures: glTF texture index of ``"basecolor"``, ``"orm"`` and ``"normal"`` when the
                material is textured (factors then multiply the textures).
        """
        pbr: dict[str, object] = {
            "baseColorFactor": list(self.base_color),
            "metallicFactor": self.metallic,
            "roughnessFactor": self.roughness,
        }
        out: dict[str, object] = {
            "name": self.name,
            "pbrMetallicRoughness": pbr,
            "doubleSided": True,
        }
        if textures:  # the maps hold the absolute values (made from these factors)
            pbr["baseColorFactor"] = [1.0, 1.0, 1.0, self.base_color[3]]
            pbr["metallicFactor"] = 1.0
            pbr["roughnessFactor"] = 1.0
            pbr["baseColorTexture"] = {"index": textures["basecolor"]}
            pbr["metallicRoughnessTexture"] = {"index": textures["orm"]}
            out["normalTexture"] = {"index": textures["normal"]}
            out["occlusionTexture"] = {"index": textures["orm"]}
        if any(self.emissive):
            out["emissiveFactor"] = list(self.emissive)
        if self.base_color[3] < 1.0:
            out["alphaMode"] = "BLEND"
        return out


@dataclass(frozen=True)
class Mesh:
    """An indexed triangle mesh with per-vertex normals (Z up, metres)."""

    positions: FloatArray
    normals: FloatArray
    indices: IndexArray
    uvs: FloatArray | None = None
    """Texture coordinates in metres on the surface; None: box-projected when written."""

    def __post_init__(self) -> None:
        if self.uvs is not None and self.uvs.shape != (len(self.positions), 2):
            raise ValueError("uvs must have shape (n, 2)")
        if self.positions.ndim != 2 or self.positions.shape[1] != 3:
            raise ValueError("positions must have shape (n, 3)")
        if self.normals.shape != self.positions.shape:
            raise ValueError("normals must have the same shape as positions")
        if self.indices.ndim != 1 or self.indices.size % 3:
            raise ValueError("indices must be a flat array of triangles")
        if self.indices.size and int(np.max(self.indices)) >= len(self.positions):
            raise ValueError("an index points past the last vertex")

    @property
    def triangle_count(self) -> int:
        """Number of triangles."""
        return int(self.indices.size // 3)

    def translated(self, offset: Sequence[float]) -> Mesh:
        """A copy moved by ``offset`` (m)."""
        return Mesh(
            self.positions + np.asarray(offset, dtype=np.float64),
            self.normals,
            self.indices,
            self.uvs,
        )

    def transformed(self, matrix: FloatArray, offset: Sequence[float] = (0.0, 0.0, 0.0)) -> Mesh:
        """A copy rotated by the 3 x 3 ``matrix`` (about the origin), then moved by ``offset``."""
        m = np.asarray(matrix, dtype=np.float64)
        return Mesh(
            self.positions @ m.T + np.asarray(offset, dtype=np.float64),
            _normalized(self.normals @ m.T),
            self.indices,
            self.uvs,
        )

    def flipped(self) -> Mesh:
        """The same surface facing the other way (reversed winding and normals)."""
        return Mesh(
            self.positions, -self.normals, self.indices.reshape(-1, 3)[:, ::-1].ravel(), self.uvs
        )

    def bounds(self) -> tuple[FloatArray, FloatArray]:
        """Axis-aligned bounding box (min corner, max corner)."""
        return self.positions.min(axis=0), self.positions.max(axis=0)


@dataclass(frozen=True)
class MeshNode:
    """A named node of a ``.glb``: one mesh with one material, optionally placed."""

    name: str
    mesh: Mesh
    material: Material
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    extras: dict[str, object] = field(default_factory=dict)


# --------------------------------------------------------------------------- primitives
def _normalized(v: FloatArray) -> FloatArray:
    norm = np.linalg.norm(v, axis=-1, keepdims=True)
    unit: FloatArray = np.divide(v, norm, out=np.zeros_like(v), where=norm > 0.0)
    return unit


def lathe(
    profile: Sequence[tuple[float, float]],
    segments: int = 32,
    *,
    start_deg: float = 0.0,
    sweep_deg: float = 360.0,
) -> Mesh:
    """Surface of revolution about the Z axis.

    Args:
        profile: ``(radius, z)`` points (m), in order along the surface. A radius of 0 closes it.
        segments: Divisions around the axis (≥ 3), over the whole sweep.
        start_deg: Angle where the sweep starts (from +X towards +Y).
        sweep_deg: Swept angle; less than 360 leaves an open cut (see :func:`shell`).

    Returns:
        A smooth-shaded mesh: normals follow the profile within each segment of the profile.
        Sharp corners are kept by repeating a profile point.
    """
    if segments < _MIN_SEGMENTS:
        raise ValueError(f"segments must be ≥ {_MIN_SEGMENTS}")
    prof = np.asarray(profile, dtype=np.float64)
    if prof.ndim != 2 or prof.shape[1] != 2 or len(prof) < 2:
        raise ValueError("profile needs at least two (radius, z) points")
    if np.any(prof[:, 0] < 0.0):
        raise ValueError("profile radii must be ≥ 0")
    if not 0.0 < sweep_deg <= _FULL_TURN_DEG:
        raise ValueError("sweep_deg must be in (0, 360]")
    a0 = math.radians(start_deg)
    angles = np.linspace(a0, a0 + math.radians(sweep_deg), segments + 1)
    cos, sin = np.cos(angles), np.sin(angles)
    # 2D normal of each profile point: perpendicular to its neighbouring edges, pointing outwards
    d: FloatArray = np.asarray(np.gradient(prof, axis=0), dtype=np.float64)
    n2 = _normalized(np.stack([d[:, 1], -d[:, 0]], axis=1))
    rows = len(prof)
    pos = np.empty((rows, segments + 1, 3))
    nor = np.empty((rows, segments + 1, 3))
    pos[:, :, 0] = prof[:, :1] * cos
    pos[:, :, 1] = prof[:, :1] * sin
    pos[:, :, 2] = prof[:, 1:2]
    nor[:, :, 0] = n2[:, :1] * cos
    nor[:, :, 1] = n2[:, :1] * sin
    nor[:, :, 2] = n2[:, 1:2]
    tris = []
    for i in range(rows - 1):
        a = i * (segments + 1) + np.arange(segments)
        b = a + 1
        c = a + (segments + 1)
        d_ = c + 1
        tris.append(np.stack([a, b, d_, a, d_, c], axis=1).reshape(-1))
    indices = np.concatenate(tris).astype(np.uint32)
    # u: distance around (θ r), v: distance along the profile from its first point's height
    arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
    uv = np.empty((rows, segments + 1, 2))
    uv[:, :, 0] = float(np.max(prof[:, 0])) * (angles - a0)[None, :]  # straight seams on domes
    uv[:, :, 1] = (prof[0, 1] + arc)[:, None]
    return Mesh(pos.reshape(-1, 3), _normalized(nor.reshape(-1, 3)), indices, uv.reshape(-1, 2))


def cylinder(radius: float, height: float, segments: int = 32, *, capped: bool = True) -> Mesh:
    """A Z-axis cylinder from z = 0 to ``height`` with flat caps (sharp edges)."""
    if radius <= 0.0 or height <= 0.0:
        raise ValueError("radius and height must be > 0")
    if not capped:
        return lathe([(radius, 0.0), (radius, height)], segments)
    side = lathe([(radius, 0.0), (radius, height)], segments)
    top = _disc(radius, height, segments, up=True)
    bottom = _disc(radius, 0.0, segments, up=False)
    return merge([side, top, bottom])


def _disc(radius: float, z: float, segments: int, *, up: bool) -> Mesh:
    angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
    ring = np.stack([radius * np.cos(angles), radius * np.sin(angles), np.full(segments, z)], 1)
    pos = np.vstack([[0.0, 0.0, z], ring])
    nor = np.tile([0.0, 0.0, 1.0 if up else -1.0], (segments + 1, 1))
    i = np.arange(segments)
    j = (i + 1) % segments
    tri = (
        np.stack([np.zeros(segments, int), i + 1, j + 1], 1)
        if up
        else np.stack([np.zeros(segments, int), j + 1, i + 1], 1)
    )
    return Mesh(pos, nor, tri.reshape(-1).astype(np.uint32))


def box(size: Sequence[float], center: Sequence[float] = (0.0, 0.0, 0.0)) -> Mesh:
    """An axis-aligned box with flat-shaded faces (24 vertices, 12 triangles)."""
    sx, sy, sz = (float(v) / 2.0 for v in size)
    if min(sx, sy, sz) <= 0.0:
        raise ValueError("box sizes must be > 0")
    faces = []
    for axis in range(3):
        for sign in (-1.0, 1.0):
            n = np.zeros(3)
            n[axis] = sign
            u = np.zeros(3)
            v = np.zeros(3)
            u[(axis + 1) % 3] = 1.0
            v[(axis + 2) % 3] = 1.0
            if sign < 0:
                u, v = v, u
            corners = np.array([n - u - v, n + u - v, n + u + v, n - u + v])
            faces.append((corners * [sx, sy, sz], np.tile(n, (4, 1))))
    pos = np.vstack([f[0] for f in faces]) + np.asarray(center, dtype=np.float64)
    nor = np.vstack([f[1] for f in faces])
    base = np.arange(6)[:, None] * 4
    idx = (base + np.array([0, 1, 2, 0, 2, 3])).reshape(-1).astype(np.uint32)
    return Mesh(pos, nor, idx)


def merge(meshes: Sequence[Mesh]) -> Mesh:
    """One mesh holding all of ``meshes`` (same material)."""
    if not meshes:
        raise ValueError("nothing to merge")
    offsets = np.cumsum([0] + [len(m.positions) for m in meshes[:-1]])
    uvs = None
    if any(m.uvs is not None for m in meshes):
        uvs = np.vstack(
            [m.uvs if m.uvs is not None else box_uvs(m.positions, m.normals) for m in meshes]
        )
    return Mesh(
        np.vstack([m.positions for m in meshes]),
        np.vstack([m.normals for m in meshes]),
        np.concatenate([m.indices + np.uint32(o) for m, o in zip(meshes, offsets, strict=True)]),
        uvs,
    )


def box_uvs(positions: FloatArray, normals: FloatArray) -> FloatArray:
    """Box projection (m): each vertex is projected on the plane facing its normal's main axis.

    Walls get (horizontal, z), so vertical texture features stay vertical; floors get (x, y).
    """
    axis = np.argmax(np.abs(normals), axis=1)
    uv = np.empty((len(positions), 2))
    x, y, z = positions[:, 0], positions[:, 1], positions[:, 2]
    uv[:, 0] = np.where(axis == 0, y, x)
    uv[:, 1] = np.where(axis == _Z_AXIS, y, z)
    return uv


def rotation(axis: str, deg: float) -> FloatArray:
    """3 x 3 right-handed rotation matrix about ``"x"``, ``"y"`` or ``"z"``."""
    c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    if axis == "x":
        return np.array([[1.0, 0.0, 0.0], [0.0, c, -s_], [0.0, s_, c]])
    if axis == "y":
        return np.array([[c, 0.0, s_], [0.0, 1.0, 0.0], [-s_, 0.0, c]])
    if axis == "z":
        return np.array([[c, -s_, 0.0], [s_, c, 0.0], [0.0, 0.0, 1.0]])
    raise ValueError(f"unknown axis {axis!r}")


def _ribbon(a: FloatArray, b: FloatArray, normal: FloatArray) -> Mesh:
    """Flat strip between two polylines of equal length (one planar normal)."""
    n = len(a)
    pos = np.vstack([a, b])
    nor = np.tile(normal, (2 * n, 1))
    i = np.arange(n - 1)
    tri = np.stack([i, i + 1, n + i + 1, i, n + i + 1, n + i], axis=1).reshape(-1)
    mesh = Mesh(pos, nor, tri.astype(np.uint32))
    # wind the triangles so that they face ``normal``
    p = pos[tri[:3]]
    if float(np.dot(np.cross(p[1] - p[0], p[2] - p[0]), normal)) < 0.0:
        mesh = Mesh(pos, nor, tri.reshape(-1, 3)[:, ::-1].ravel().astype(np.uint32))
    return mesh


def shell(
    outer: Sequence[tuple[float, float]],
    inner: Sequence[tuple[float, float]],
    segments: int = 32,
    *,
    start_deg: float = 0.0,
    sweep_deg: float = 360.0,
) -> Mesh:
    """A wall of revolution (vessel, dome, casing) with thickness.

    ``outer`` and ``inner`` are ``(radius, z)`` profiles with the same number of points, point i
    of one facing point i of the other. The ends are closed by rims; a partial sweep gets flat
    **capped** cut faces, so cutaways need no boolean operations.

    Raises:
        ValueError: If the profiles differ in length or the sweep is not in (0, 360].
    """
    if len(outer) != len(inner):
        raise ValueError("outer and inner profiles need the same number of points")
    kw = {"start_deg": start_deg, "sweep_deg": sweep_deg}
    parts = [lathe(outer, segments, **kw), lathe(inner, segments, **kw).flipped()]
    o, i_ = np.asarray(outer, dtype=np.float64), np.asarray(inner, dtype=np.float64)
    for k, up in ((0, False), (-1, True)):  # rims at both ends of the profile
        if o[k, 0] > 0.0 or i_[k, 0] > 0.0:
            rim = lathe([tuple(o[k]), tuple(i_[k])], segments, **kw)
            # keep the rim facing away from the wall
            face_up = float(rim.normals[:, 2].mean()) >= 0.0
            parts.append(rim if face_up == up else rim.flipped())
    if sweep_deg < _FULL_TURN_DEG:
        for ang, sign in ((start_deg, -1.0), (start_deg + sweep_deg, 1.0)):
            a = math.radians(ang)
            d = np.array([math.cos(a), math.sin(a), 0.0])
            nrm = sign * np.array([-math.sin(a), math.cos(a), 0.0])
            pa = o[:, :1] * d + o[:, 1:2] * np.array([0.0, 0.0, 1.0])
            pb = i_[:, :1] * d + i_[:, 1:2] * np.array([0.0, 0.0, 1.0])
            parts.append(_ribbon(pa, pb, nrm))
    return merge(parts)


def _frames(path: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Rotation-minimising (parallel-transport) normal / binormal along a polyline."""
    t = np.gradient(path, axis=0)
    t = _normalized(t)
    seed = np.array([0.0, 0.0, 1.0]) if abs(t[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    n = np.empty_like(path)
    n[0] = _normalized(np.cross(t[0], seed)[None])[0]
    for k in range(1, len(path)):
        v = n[k - 1] - np.dot(n[k - 1], t[k]) * t[k]
        norm = np.linalg.norm(v)
        n[k] = v / norm if norm > _PARALLEL_EPS else n[k - 1]
    b = np.cross(t, n)
    return n, b


def tube(
    path: Sequence[Sequence[float]] | FloatArray,
    radius: float,
    segments: int = 16,
    *,
    capped: bool = True,
) -> Mesh:
    """A round tube swept along a polyline (pipes, U-tubes, cables, handrails).

    Raises:
        ValueError: For fewer than two path points, a radius ≤ 0 or < 3 segments.
    """
    pts = np.asarray(path, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 3 or len(pts) < _MIN_PATH_POINTS:
        raise ValueError("a tube path needs at least two 3D points")
    if radius <= 0.0:
        raise ValueError("radius must be > 0")
    if segments < _MIN_SEGMENTS:
        raise ValueError(f"segments must be ≥ {_MIN_SEGMENTS}")
    n, b = _frames(pts)
    ang = np.linspace(0.0, 2.0 * math.pi, segments + 1)
    ring = np.cos(ang)[None, :, None] * n[:, None, :] + np.sin(ang)[None, :, None] * b[:, None, :]
    pos = pts[:, None, :] + radius * ring
    rows = len(pts)
    tris = []
    for i in range(rows - 1):
        a = i * (segments + 1) + np.arange(segments)
        c = a + (segments + 1)
        tris.append(np.stack([a, c, c + 1, a, c + 1, a + 1], axis=1).reshape(-1))
    along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    uv = np.empty((rows, segments + 1, 2))
    uv[:, :, 0] = radius * ang[None, :]
    uv[:, :, 1] = along[:, None]
    side = Mesh(
        pos.reshape(-1, 3),
        ring.reshape(-1, 3),
        np.concatenate(tris).astype(np.uint32),
        uv.reshape(-1, 2),
    )
    if _closed_volume_sign(side) < 0.0:
        side = Mesh(
            side.positions, side.normals, side.indices.reshape(-1, 3)[:, ::-1].ravel(), side.uvs
        )
    if not capped:
        return side
    caps = []
    for k, sign in ((0, -1.0), (-1, 1.0)):
        tangent = _normalized((pts[-1] - pts[-2] if k == -1 else pts[1] - pts[0])[None])[0]
        rim = pos[k][:-1]
        centre = pts[k]
        cap_pos = np.vstack([centre, rim])
        ring_i = np.arange(segments)
        tri = np.stack(
            [np.zeros(segments, int), ring_i + 1, (ring_i + 1) % segments + 1], 1
        ).reshape(-1)
        cap = Mesh(cap_pos, np.tile(sign * tangent, (segments + 1, 1)), tri.astype(np.uint32))
        p = cap_pos[tri[:3]]
        if float(np.dot(np.cross(p[1] - p[0], p[2] - p[0]), sign * tangent)) < 0.0:
            cap = Mesh(cap.positions, cap.normals, cap.indices.reshape(-1, 3)[:, ::-1].ravel())
        caps.append(cap)
    return merge([side, *caps])


def _closed_volume_sign(mesh: Mesh) -> float:
    """Orientation test for a tube side: do the faces point along the stored normals?"""
    tri = mesh.indices.reshape(-1, 3)[0]
    p = mesh.positions[tri]
    return float(np.dot(np.cross(p[1] - p[0], p[2] - p[0]), mesh.normals[tri].sum(axis=0)))


def triangulate_polygon(polygon: Sequence[tuple[float, float]]) -> IndexArray:
    """Ear-clipping triangulation of a simple polygon (any winding); returns index triples.

    The input must be simple: self-intersections are not detected (the generators only pass
    hand-written outlines).

    Raises:
        ValueError: For fewer than 3 points, zero area, or when no ear is left (repeated or
            collinear points that leave no valid triangle).
    """
    pts = np.asarray(polygon, dtype=np.float64)
    if len(pts) < _MIN_SEGMENTS:
        raise ValueError("a polygon needs at least 3 points")
    area2 = float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
    if abs(area2) < _PARALLEL_EPS:
        raise ValueError("degenerate polygon")
    order = list(range(len(pts))) if area2 > 0 else list(range(len(pts)))[::-1]

    def cross(o: int, a: int, b: int) -> float:
        return float(
            (pts[a, 0] - pts[o, 0]) * (pts[b, 1] - pts[o, 1])
            - (pts[a, 1] - pts[o, 1]) * (pts[b, 0] - pts[o, 0])
        )

    out: list[int] = []
    guard = 0
    while len(order) > _MIN_SEGMENTS:
        m = len(order)
        for j in range(m):
            a, b, c = order[j - 1], order[j], order[(j + 1) % m]
            if cross(a, b, c) <= 0.0:
                continue
            if any(
                cross(a, b, q) >= 0.0 and cross(b, c, q) >= 0.0 and cross(c, a, q) >= 0.0
                for q in order
                if q not in (a, b, c)
            ):
                continue
            out += [a, b, c]
            order.pop(j)
            break
        else:
            raise ValueError("no ear left: repeated or collinear points")
        guard += 1
        if guard > len(pts) ** 2:  # pragma: no cover - the for/else above already catches this
            raise ValueError("triangulation did not finish")
    out += order
    return np.asarray(out, dtype=np.uint32)


def extrude(polygon: Sequence[tuple[float, float]], height: float, z0: float = 0.0) -> Mesh:
    """A vertical prism over a simple (x, y) polygon, with flat sides and caps.

    Raises:
        ValueError: For a height ≤ 0 or a bad polygon.
    """
    if height <= 0.0:
        raise ValueError("height must be > 0")
    pts = np.asarray(polygon, dtype=np.float64)
    tri = triangulate_polygon(polygon)
    area2 = float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
    if area2 < 0.0:
        pts = pts[::-1]
        tri = (len(pts) - 1 - tri.astype(np.int64)).astype(np.uint32)
    n = len(pts)
    bottom = np.column_stack([pts, np.full(n, z0)])
    top = np.column_stack([pts, np.full(n, z0 + height)])
    parts = [
        Mesh(top, np.tile([0.0, 0.0, 1.0], (n, 1)), tri),
        Mesh(bottom, np.tile([0.0, 0.0, -1.0], (n, 1)), tri.reshape(-1, 3)[:, ::-1].ravel()),
    ]
    for k in range(n):
        p0, p1 = pts[k], pts[(k + 1) % n]
        edge = p1 - p0
        nrm = _normalized(np.array([[edge[1], -edge[0], 0.0]]))[0]
        quad = np.array(
            [[*p0, z0], [*p1, z0], [*p1, z0 + height], [*p0, z0 + height]], dtype=np.float64
        )
        parts.append(
            Mesh(quad, np.tile(nrm, (4, 1)), np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32))
        )
    return merge(parts)


def strut(
    p0: Sequence[float], p1: Sequence[float], width: float, depth: float | None = None
) -> Mesh:
    """A square-section bar from ``p0`` to ``p1`` (lattice members, rails, stair stringers).

    Raises:
        ValueError: If the points coincide or the width is ≤ 0.
    """
    a, b = np.asarray(p0, dtype=np.float64), np.asarray(p1, dtype=np.float64)
    length = float(np.linalg.norm(b - a))
    if length <= 0.0 or width <= 0.0:
        raise ValueError("a strut needs two distinct points and a width > 0")
    bar = box((width, depth if depth is not None else width, length), (0.0, 0.0, length / 2.0))
    z = (b - a) / length
    seed = np.array([1.0, 0.0, 0.0]) if abs(z[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    x = np.cross(seed, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return bar.transformed(np.column_stack([x, y, z]), tuple(float(v) for v in a))


def heightfield(size_m: float, cells: int, height_m: FloatArray | None = None) -> Mesh:
    """A square grid of ``cells`` x ``cells`` quads centred on the origin.

    Args:
        size_m: Edge length (m).
        cells: Quads per edge (≥ 1).
        height_m: Optional ``(cells + 1, cells + 1)`` array of heights (m), indexed [iy, ix].

    Raises:
        ValueError: For a bad size, cell count or height array.
    """
    if size_m <= 0.0 or cells < 1:
        raise ValueError("a heightfield needs size_m > 0 and cells ≥ 1")
    xs = np.linspace(-size_m / 2.0, size_m / 2.0, cells + 1)
    gx, gy = np.meshgrid(xs, xs)
    gz = np.zeros_like(gx) if height_m is None else np.asarray(height_m, dtype=np.float64)
    if gz.shape != gx.shape:
        raise ValueError(f"height_m must have shape {gx.shape}")
    pos = np.column_stack([gx.ravel(), gy.ravel(), gz.ravel()])
    dzdy, dzdx = np.gradient(gz, xs, xs)
    nor = _normalized(np.column_stack([-dzdx.ravel(), -dzdy.ravel(), np.ones(gz.size)]))
    w = cells + 1
    i, j = np.meshgrid(np.arange(cells), np.arange(cells))
    a = (j * w + i).ravel()
    tri = np.stack([a, a + 1, a + w + 1, a, a + w + 1, a + w], axis=1).reshape(-1)
    return Mesh(pos, nor, tri.astype(np.uint32))


# --------------------------------------------------------------------------- glb
def _to_y_up(v: FloatArray) -> FloatArray:
    return np.stack([v[:, 0], v[:, 2], -v[:, 1]], axis=1)


class _GlbBuilder:
    """Accumulates meshes, materials and nodes for one ``.glb``."""

    def __init__(self) -> None:
        self.blob = bytearray()
        self.views: list[dict[str, object]] = []
        self.accessors: list[dict[str, object]] = []
        self.materials: list[Material] = []
        self.meshes: list[dict[str, object]] = []
        self.nodes: list[dict[str, object]] = []
        self.images: list[dict[str, object]] = []
        self.textures: list[dict[str, object]] = []
        self._texture_sets: dict[str, dict[str, int]] = {}

    def texture_set(self, name: str) -> dict[str, int]:
        """The glTF texture indices of a texture set (external, shared PNG images)."""
        if name not in self._texture_sets:
            ids = {}
            for kind in TEXTURE_KINDS:
                self.images.append({"uri": f"{TEXTURE_FOLDER}/{name}_{kind}.png"})
                self.textures.append({"source": len(self.images) - 1, "sampler": 0})
                ids[kind] = len(self.textures) - 1
            self._texture_sets[name] = ids
        return self._texture_sets[name]

    def _view(self, data: bytes, target: int) -> int:
        while len(self.blob) % 4:
            self.blob.append(0)
        self.views.append(
            {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data), "target": target}
        )
        self.blob.extend(data)
        return len(self.views) - 1

    def add_node(self, node: MeshNode) -> int:
        if node.material not in self.materials:
            self.materials.append(node.material)
        pos = _to_y_up(node.mesh.positions).astype(np.float32)
        nor = _to_y_up(node.mesh.normals).astype(np.float32)
        idx = node.mesh.indices.astype(np.uint32)
        uv_src = node.mesh.uvs
        if uv_src is None:
            uv_src = box_uvs(node.mesh.positions, node.mesh.normals)
        # glTF v runs down the image: flip so that +v (up on walls) is up in the texture
        uv = np.column_stack([uv_src[:, 0], -uv_src[:, 1]]) / node.material.tile_m
        p_acc = len(self.accessors)
        self.accessors.append(
            {
                "bufferView": self._view(pos.tobytes(), _ARRAY_BUFFER),
                "componentType": _FLOAT,
                "count": len(pos),
                "type": "VEC3",
                "min": pos.min(axis=0).tolist(),
                "max": pos.max(axis=0).tolist(),
            }
        )
        self.accessors.append(
            {
                "bufferView": self._view(nor.tobytes(), _ARRAY_BUFFER),
                "componentType": _FLOAT,
                "count": len(nor),
                "type": "VEC3",
            }
        )
        self.accessors.append(
            {
                "bufferView": self._view(uv.astype(np.float32).tobytes(), _ARRAY_BUFFER),
                "componentType": _FLOAT,
                "count": len(uv),
                "type": "VEC2",
            }
        )
        self.accessors.append(
            {
                "bufferView": self._view(idx.tobytes(), _ELEMENT_ARRAY_BUFFER),
                "componentType": _UINT32,
                "count": len(idx),
                "type": "SCALAR",
            }
        )
        self.meshes.append(
            {
                "name": node.name,
                "primitives": [
                    {
                        "attributes": {
                            "POSITION": p_acc,
                            "NORMAL": p_acc + 1,
                            "TEXCOORD_0": p_acc + 2,
                        },
                        "indices": p_acc + 3,
                        "material": self.materials.index(node.material),
                        "mode": _TRIANGLES,
                    }
                ],
            }
        )
        t = node.translation
        entry: dict[str, object] = {"name": node.name, "mesh": len(self.meshes) - 1}
        if any(t):
            entry["translation"] = [t[0], t[2], -t[1]]
        if node.extras:
            entry["extras"] = node.extras
        self.nodes.append(entry)
        return len(self.nodes) - 1

    def add_group(self, name: str, children: list[int], extras: dict[str, object]) -> int:
        entry: dict[str, object] = {"name": name, "children": children}
        if extras:
            entry["extras"] = extras
        self.nodes.append(entry)
        return len(self.nodes) - 1

    def write(
        self,
        path: Path,
        roots: list[int],
        generator: str,
        scene_extras: dict[str, object] | None = None,
    ) -> Path:
        while len(self.blob) % 4:
            self.blob.append(0)
        scene: dict[str, object] = {"nodes": roots}
        if scene_extras:
            scene["extras"] = scene_extras
        doc = {
            "asset": {"version": "2.0", "generator": generator},
            "scene": 0,
            "scenes": [scene],
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": [
                m.to_gltf(self.texture_set(m.name) if m.texture else None) for m in self.materials
            ],
            "accessors": self.accessors,
            "bufferViews": self.views,
            "buffers": [{"byteLength": len(self.blob)}],
        }
        if self.textures:
            doc["images"] = self.images
            doc["textures"] = self.textures
            doc["samplers"] = [
                {
                    "magFilter": _LINEAR,
                    "minFilter": _LINEAR_MIPMAP_LINEAR,
                    "wrapS": _REPEAT,
                    "wrapT": _REPEAT,
                }
            ]
        text = json.dumps(doc, separators=(",", ":")).encode("utf-8")
        text += b" " * (-len(text) % 4)
        total = 12 + 8 + len(text) + 8 + len(self.blob)
        out = struct.pack("<III", _GLB_MAGIC, _GLB_VERSION, total)
        out += struct.pack("<II", len(text), _CHUNK_JSON) + text
        out += struct.pack("<II", len(self.blob), _CHUNK_BIN) + bytes(self.blob)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(out)
        except OSError as exc:
            raise ExportError(f"could not write {path}: {exc}") from exc
        return path


def write_glb(nodes: Sequence[MeshNode], path: Path, *, generator: str = "radtherm") -> Path:
    """Write ``nodes`` as a single-scene glTF 2.0 binary.

    Raises:
        ExportError: If ``nodes`` is empty or the file cannot be written.
    """
    if not nodes:
        raise ExportError("a .glb needs at least one node")
    b = _GlbBuilder()
    roots = [b.add_node(n) for n in nodes]
    return b.write(path, roots, generator)


def write_lod_glb(
    lods: Sequence[Sequence[MeshNode]],
    path: Path,
    *,
    generator: str = "radtherm",
    extras: dict[str, object] | None = None,
) -> Path:
    """Write levels of detail as root group nodes ``lod0``, ``lod1``, … (finest first).

    Each group carries ``extras = {"lod": i}``; ``extras`` goes on the scene (asset metadata).
    The engine builds a Panda3D ``LODNode`` from the groups.

    Raises:
        ExportError: If there is no level, a level is empty, or the file cannot be written.
    """
    if not lods or any(not level for level in lods):
        raise ExportError("every level of detail needs at least one node")
    b = _GlbBuilder()
    roots = []
    for i, level in enumerate(lods):
        children = [b.add_node(n) for n in level]
        roots.append(b.add_group(f"lod{i}", children, {"lod": i}))
    return b.write(path, roots, generator, extras)


def read_glb_json(path: Path) -> dict[str, object]:
    """The JSON chunk of a ``.glb`` (for tests and the asset manifest check).

    Raises:
        ExportError: If the file is not a glTF 2.0 binary.
    """
    data = path.read_bytes()
    if len(data) < 20:
        raise ExportError(f"{path} is too short to be a .glb")
    magic, version, total = struct.unpack_from("<III", data, 0)
    if magic != _GLB_MAGIC or version != _GLB_VERSION or total != len(data):
        raise ExportError(f"{path} is not a glTF 2.0 binary")
    length, kind = struct.unpack_from("<II", data, 12)
    if kind != _CHUNK_JSON:
        raise ExportError(f"{path}: first chunk is not JSON")
    doc: dict[str, object] = json.loads(data[20 : 20 + length])
    return doc
