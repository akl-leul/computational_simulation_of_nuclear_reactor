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
    "cylinder",
    "lathe",
    "merge",
    "read_glb_json",
    "write_glb",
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
_MIN_SEGMENTS = 3


@dataclass(frozen=True)
class Material:
    """A glTF metallic-roughness material (linear RGBA base colour, factors in 0…1)."""

    name: str
    base_color: tuple[float, float, float, float] = (0.8, 0.8, 0.8, 1.0)
    metallic: float = 0.0
    roughness: float = 0.6
    emissive: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def to_gltf(self) -> dict[str, object]:
        """The glTF ``materials[]`` entry."""
        out: dict[str, object] = {
            "name": self.name,
            "pbrMetallicRoughness": {
                "baseColorFactor": list(self.base_color),
                "metallicFactor": self.metallic,
                "roughnessFactor": self.roughness,
            },
            "doubleSided": True,
        }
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

    def __post_init__(self) -> None:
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
            self.positions + np.asarray(offset, dtype=np.float64), self.normals, self.indices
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
    return np.divide(v, norm, out=np.zeros_like(v), where=norm > 0.0)


def lathe(profile: Sequence[tuple[float, float]], segments: int = 32) -> Mesh:
    """Surface of revolution about the Z axis.

    Args:
        profile: ``(radius, z)`` points (m), in order along the surface. A radius of 0 closes it.
        segments: Divisions around the axis (≥ 3).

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
    angles = np.linspace(0.0, 2.0 * math.pi, segments + 1)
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
    return Mesh(pos.reshape(-1, 3), _normalized(nor.reshape(-1, 3)), indices)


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
    return Mesh(
        np.vstack([m.positions for m in meshes]),
        np.vstack([m.normals for m in meshes]),
        np.concatenate([m.indices + np.uint32(o) for m, o in zip(meshes, offsets, strict=True)]),
    )


# --------------------------------------------------------------------------- glb
def _to_y_up(v: FloatArray) -> FloatArray:
    return np.stack([v[:, 0], v[:, 2], -v[:, 1]], axis=1)


def write_glb(nodes: Sequence[MeshNode], path: Path, *, generator: str = "radtherm") -> Path:
    """Write ``nodes`` as a single-scene glTF 2.0 binary.

    Raises:
        ExportError: If ``nodes`` is empty or the file cannot be written.
    """
    if not nodes:
        raise ExportError("a .glb needs at least one node")
    blob = bytearray()
    views: list[dict[str, object]] = []
    accessors: list[dict[str, object]] = []

    def add(data: bytes, target: int) -> int:
        while len(blob) % 4:
            blob.append(0)
        views.append(
            {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target}
        )
        blob.extend(data)
        return len(views) - 1

    materials: list[Material] = []
    meshes_json: list[dict[str, object]] = []
    nodes_json: list[dict[str, object]] = []
    for node in nodes:
        if node.material not in materials:
            materials.append(node.material)
        pos = _to_y_up(node.mesh.positions).astype(np.float32)
        nor = _to_y_up(node.mesh.normals).astype(np.float32)
        idx = node.mesh.indices.astype(np.uint32)
        p_acc = len(accessors)
        accessors.append(
            {
                "bufferView": add(pos.tobytes(), _ARRAY_BUFFER),
                "componentType": _FLOAT,
                "count": len(pos),
                "type": "VEC3",
                "min": pos.min(axis=0).tolist(),
                "max": pos.max(axis=0).tolist(),
            }
        )
        accessors.append(
            {
                "bufferView": add(nor.tobytes(), _ARRAY_BUFFER),
                "componentType": _FLOAT,
                "count": len(nor),
                "type": "VEC3",
            }
        )
        accessors.append(
            {
                "bufferView": add(idx.tobytes(), _ELEMENT_ARRAY_BUFFER),
                "componentType": _UINT32,
                "count": len(idx),
                "type": "SCALAR",
            }
        )
        meshes_json.append(
            {
                "name": node.name,
                "primitives": [
                    {
                        "attributes": {"POSITION": p_acc, "NORMAL": p_acc + 1},
                        "indices": p_acc + 2,
                        "material": materials.index(node.material),
                        "mode": _TRIANGLES,
                    }
                ],
            }
        )
        t = node.translation
        entry: dict[str, object] = {"name": node.name, "mesh": len(meshes_json) - 1}
        if any(t):
            entry["translation"] = [t[0], t[2], -t[1]]
        if node.extras:
            entry["extras"] = node.extras
        nodes_json.append(entry)
    while len(blob) % 4:
        blob.append(0)
    doc = {
        "asset": {"version": "2.0", "generator": generator},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes_json)))}],
        "nodes": nodes_json,
        "meshes": meshes_json,
        "materials": [m.to_gltf() for m in materials],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    text = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(blob)
    out = struct.pack("<III", _GLB_MAGIC, _GLB_VERSION, total)
    out += struct.pack("<II", len(text), _CHUNK_JSON) + text
    out += struct.pack("<II", len(blob), _CHUNK_BIN) + bytes(blob)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(out)
    except OSError as exc:
        raise ExportError(f"could not write {path}: {exc}") from exc
    return path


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
