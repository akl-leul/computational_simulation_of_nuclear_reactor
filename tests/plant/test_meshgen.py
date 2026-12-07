"""Procedural meshes and the .glb writer (no GPU)."""

from __future__ import annotations

import math
import struct
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from radtherm.plant3d.meshgen import (
    Material,
    Mesh,
    MeshNode,
    box,
    cylinder,
    lathe,
    merge,
    read_glb_json,
    write_glb,
)
from radtherm.utils.exceptions import ExportError


def _closed_volume(mesh: Mesh) -> float:
    """Signed volume by the divergence theorem (outward winding → positive)."""
    p = mesh.positions[mesh.indices.reshape(-1, 3)]
    return float(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6.0)


def test_box_volume_normals_and_counts() -> None:
    m = box((2.0, 3.0, 4.0), center=(1.0, 0.0, 0.0))
    assert m.triangle_count == 12
    assert _closed_volume(m) == pytest.approx(24.0, rel=1e-12)
    np.testing.assert_allclose(np.linalg.norm(m.normals, axis=1), 1.0)
    lo, hi = m.bounds()
    np.testing.assert_allclose(lo, [0.0, -1.5, -2.0])
    np.testing.assert_allclose(hi, [2.0, 1.5, 2.0])


@settings(max_examples=25, deadline=None)
@given(
    r=st.floats(0.01, 10.0),
    h=st.floats(0.01, 10.0),
    n=st.integers(3, 96),
)
def test_cylinder_volume_matches_the_polygon_prism(r: float, h: float, n: int) -> None:
    m = cylinder(r, h, n)
    polygon_area = 0.5 * n * r * r * math.sin(2.0 * math.pi / n)
    assert _closed_volume(m) == pytest.approx(polygon_area * h, rel=1e-9)
    np.testing.assert_allclose(np.linalg.norm(m.normals, axis=1), 1.0, atol=1e-12)


def test_lathe_side_normals_point_outwards() -> None:
    m = lathe([(1.0, 0.0), (1.0, 2.0)], segments=16)
    radial = m.positions[:, :2] / np.linalg.norm(m.positions[:, :2], axis=1, keepdims=True)
    np.testing.assert_allclose(m.normals[:, :2], radial, atol=1e-12)
    np.testing.assert_allclose(m.normals[:, 2], 0.0, atol=1e-12)


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda: lathe([(1.0, 0.0)]), "two"),
        (lambda: lathe([(1.0, 0.0), (1.0, 1.0)], segments=2), "segments"),
        (lambda: lathe([(-1.0, 0.0), (1.0, 1.0)]), "radii"),
        (lambda: cylinder(0.0, 1.0), "> 0"),
        (lambda: box((1.0, 0.0, 1.0)), "> 0"),
        (lambda: merge([]), "nothing"),
        (lambda: Mesh(np.zeros((3, 2)), np.zeros((3, 2)), np.zeros(3, np.uint32)), "shape"),
        (lambda: Mesh(np.zeros((3, 3)), np.zeros((2, 3)), np.zeros(3, np.uint32)), "normals"),
        (lambda: Mesh(np.zeros((3, 3)), np.zeros((3, 3)), np.zeros(4, np.uint32)), "triangles"),
        (
            lambda: Mesh(np.zeros((3, 3)), np.zeros((3, 3)), np.array([0, 1, 3], np.uint32)),
            "past",
        ),
    ],
)
def test_bad_geometry_is_rejected(call: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        call()  # type: ignore[operator]


def test_merge_and_translate() -> None:
    a = box((1.0, 1.0, 1.0))
    b = a.translated((3.0, 0.0, 0.0))
    m = merge([a, b])
    assert m.triangle_count == 24
    assert int(m.indices.max()) == len(m.positions) - 1
    assert _closed_volume(m) == pytest.approx(2.0)


def test_glb_layout_and_y_up_conversion(tmp_path: Path) -> None:
    steel = Material("steel", metallic=1.0, roughness=0.3)
    glass = Material("glass", (0.5, 0.7, 1.0, 0.3), emissive=(0.1, 0.0, 0.0))
    path = write_glb(
        [
            MeshNode("a", box((1.0, 2.0, 3.0)), steel, translation=(1.0, 2.0, 3.0)),
            MeshNode("b", cylinder(0.5, 1.0, 8), glass, extras={"pickable": "b"}),
            MeshNode("c", box((1.0, 1.0, 1.0)), steel),
        ],
        tmp_path / "x.glb",
    )
    raw = path.read_bytes()
    magic, version, total = struct.unpack_from("<III", raw, 0)
    assert (magic, version, total) == (0x46546C67, 2, len(raw))
    doc = read_glb_json(path)
    assert [n["name"] for n in doc["nodes"]] == ["a", "b", "c"]  # type: ignore[index]
    assert doc["nodes"][0]["translation"] == [1.0, 3.0, -2.0]  # type: ignore[index]
    assert doc["nodes"][1]["extras"] == {"pickable": "b"}  # type: ignore[index]
    assert len(doc["materials"]) == 2  # type: ignore[arg-type]
    assert doc["materials"][1]["alphaMode"] == "BLEND"  # type: ignore[index]
    pos = doc["accessors"][0]  # type: ignore[index]
    # box 1 x 2 x 3 (Z up) → glTF Y up: x ±0.5, y = z ±1.5, z = -y ±1
    assert pos["min"] == pytest.approx([-0.5, -1.5, -1.0])
    assert pos["max"] == pytest.approx([0.5, 1.5, 1.0])
    for view in doc["bufferViews"]:  # type: ignore[attr-defined]
        assert view["byteOffset"] % 4 == 0


def test_glb_errors(tmp_path: Path) -> None:
    with pytest.raises(ExportError, match="at least one"):
        write_glb([], tmp_path / "x.glb")
    bad = tmp_path / "bad.glb"
    bad.write_bytes(b"not a glb at all, really")
    with pytest.raises(ExportError, match="not a glTF"):
        read_glb_json(bad)
    short = tmp_path / "short.glb"
    short.write_bytes(b"glTF")
    with pytest.raises(ExportError, match="too short"):
        read_glb_json(short)
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(ExportError, match="could not write"):
        write_glb([MeshNode("a", box((1, 1, 1)), Material("m"))], blocker / "sub" / "x.glb")
