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


# --- M5 primitives ---------------------------------------------------------------------------
from radtherm.plant3d.meshgen import (  # noqa: E402
    extrude,
    heightfield,
    rotation,
    shell,
    strut,
    triangulate_polygon,
    tube,
    write_lod_glb,
)

WALL_OUT = [(2.0, 0.0), (2.0, 3.0)]
WALL_IN = [(1.0, 0.0), (1.0, 3.0)]
ANNULUS = math.pi * (4.0 - 1.0) * 3.0


@pytest.mark.parametrize(("start", "sweep"), [(0.0, 360.0), (90.0, 270.0), (45.0, 90.0)])
def test_shell_is_closed_with_capped_cuts(start: float, sweep: float) -> None:
    n = 512
    m = shell(WALL_OUT, WALL_IN, n, start_deg=start, sweep_deg=sweep)
    expected = ANNULUS * sweep / 360.0
    assert _closed_volume(m) == pytest.approx(expected, rel=2e-4)
    np.testing.assert_allclose(np.linalg.norm(m.normals, axis=1), 1.0, atol=1e-12)


def test_hemispherical_shell_volume() -> None:
    def dome(r: float) -> list[tuple[float, float]]:
        return [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(0, math.pi / 2, 96)]

    m = shell(dome(2.0), dome(1.0), 256)
    assert _closed_volume(m) == pytest.approx(2.0 / 3.0 * math.pi * (8.0 - 1.0), rel=2e-3)


def test_shell_and_lathe_reject_bad_input() -> None:
    with pytest.raises(ValueError, match="same number"):
        shell(WALL_OUT, [(1.0, 0.0)])
    with pytest.raises(ValueError, match="sweep_deg"):
        lathe(WALL_OUT, 8, sweep_deg=0.0)


def test_tube_volume_and_orientation() -> None:
    straight = tube([(0, 0, 0), (5, 0, 0)], 0.5, 256)
    assert _closed_volume(straight) == pytest.approx(math.pi * 0.25 * 5.0, rel=1e-3)
    bent = tube([(0, 0, 0), (0, 0, 1), (0, 1, 2), (0, 2, 2)], 0.1, 32)
    assert _closed_volume(bent) > 0.0
    open_tube = tube([(0, 0, 0), (0, 0, 1)], 0.1, 8, capped=False)
    assert open_tube.triangle_count == 16


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda: tube([(0, 0, 0)], 0.1), "two"),
        (lambda: tube([(0, 0, 0), (1, 0, 0)], 0.0), "radius"),
        (lambda: tube([(0, 0, 0), (1, 0, 0)], 0.1, 2), "segments"),
        (lambda: triangulate_polygon([(0, 0), (1, 0)]), "3 points"),
        (lambda: triangulate_polygon([(0, 0), (1, 0), (2, 0)]), "degenerate"),
        (lambda: triangulate_polygon([(0, 0), (2, 2), (2, 0), (0, 2)]), "degenerate"),
        (
            lambda: triangulate_polygon([(0, 0), (2, 0), (2, 2), (1, 1), (1, 1), (0, 2)]),
            "no ear left",
        ),
        (lambda: extrude([(0, 0), (1, 0), (0, 1)], 0.0), "height"),
        (lambda: strut((0, 0, 0), (0, 0, 0), 0.1), "distinct"),
        (lambda: heightfield(0.0, 4), "size_m"),
        (lambda: heightfield(1.0, 2, np.zeros((2, 2))), "shape"),
        (lambda: rotation("w", 10.0), "axis"),
    ],
)
def test_m5_primitives_reject_bad_input(call: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        call()  # type: ignore[operator]


@pytest.mark.parametrize("ccw", [True, False])
def test_extrude_non_convex_polygon(ccw: bool) -> None:
    poly = [(0, 0), (4, 0), (4, 1), (1, 1), (1, 3), (0, 3)]
    m = extrude(poly if ccw else poly[::-1], 2.0, z0=1.0)
    assert _closed_volume(m) == pytest.approx(12.0, rel=1e-12)
    lo, hi = m.bounds()
    assert lo[2] == 1.0 and hi[2] == 3.0


def test_triangulation_covers_area() -> None:
    poly = np.array([(0, 0), (4, 0), (4, 1), (1, 1), (1, 3), (0, 3)], dtype=float)
    tri = triangulate_polygon(poly).reshape(-1, 3)
    assert len(tri) == len(poly) - 2
    p = poly[tri]
    areas = 0.5 * (
        (p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1])
        - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])
    )
    assert np.all(areas > 0.0)
    assert areas.sum() == pytest.approx(6.0)


@settings(max_examples=20, deadline=None)
@given(
    p0=st.tuples(st.floats(-5, 5), st.floats(-5, 5), st.floats(-5, 5)),
    p1=st.tuples(st.floats(-5, 5), st.floats(-5, 5), st.floats(-5, 5)),
)
def test_strut_volume_and_ends(
    p0: tuple[float, float, float], p1: tuple[float, float, float]
) -> None:
    length = math.dist(p0, p1)
    if length < 1e-3:
        return
    m = strut(p0, p1, 0.1, 0.2)
    assert _closed_volume(m) == pytest.approx(0.02 * length, rel=1e-9)
    centre = m.positions.mean(axis=0)
    np.testing.assert_allclose(centre, (np.add(p0, p1)) / 2.0, atol=1e-9)


def test_rotation_and_transform() -> None:
    r = rotation("z", 90.0)
    np.testing.assert_allclose(r @ [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], atol=1e-15)
    for axis in "xyz":
        q = rotation(axis, 37.0)
        np.testing.assert_allclose(q @ q.T, np.eye(3), atol=1e-15)
    b = box((1.0, 2.0, 3.0)).transformed(rotation("x", 90.0), (0.0, 0.0, 5.0))
    lo, hi = b.bounds()
    np.testing.assert_allclose(lo, [-0.5, -1.5, 4.0], atol=1e-12)
    np.testing.assert_allclose(hi, [0.5, 1.5, 6.0], atol=1e-12)
    assert _closed_volume(b) == pytest.approx(6.0)
    assert _closed_volume(b.flipped()) == pytest.approx(-6.0)


def test_heightfield_normals_follow_slope() -> None:
    xs = np.linspace(-5.0, 5.0, 11)
    gx, _ = np.meshgrid(xs, xs)
    m = heightfield(10.0, 10, 0.5 * gx)  # z = 0.5 x
    assert m.triangle_count == 200
    expected = np.array([-0.5, 0.0, 1.0]) / math.sqrt(1.25)
    np.testing.assert_allclose(m.normals, np.tile(expected, (len(m.normals), 1)), atol=1e-12)


def test_lod_glb_layout(tmp_path: Path) -> None:
    mat = Material("m")
    lods = [
        [
            MeshNode("static.m", cylinder(1.0, 1.0, 32), mat),
            MeshNode("rotor.m", box((1, 1, 1)), mat),
        ],
        [MeshNode("static.m", cylinder(1.0, 1.0, 8), mat)],
        [MeshNode("static.m", box((2, 2, 1)), mat)],
    ]
    path = write_lod_glb(lods, tmp_path / "a.glb", extras={"id": "a"})
    doc = read_glb_json(path)
    nodes = doc["nodes"]  # type: ignore[index]
    roots = doc["scenes"][0]["nodes"]  # type: ignore[index]
    assert [nodes[r]["name"] for r in roots] == ["lod0", "lod1", "lod2"]
    assert [nodes[r]["extras"]["lod"] for r in roots] == [0, 1, 2]
    assert len(nodes[roots[0]]["children"]) == 2
    assert doc["scenes"][0]["extras"] == {"id": "a"}  # type: ignore[index]
    assert len(doc["materials"]) == 1  # type: ignore[arg-type]


def test_lod_glb_errors(tmp_path: Path) -> None:
    with pytest.raises(ExportError, match="every level"):
        write_lod_glb([], tmp_path / "a.glb")
    with pytest.raises(ExportError, match="every level"):
        write_lod_glb([[MeshNode("a", box((1, 1, 1)), Material("m"))], []], tmp_path / "a.glb")


# --------------------------------------------------------------------------- UVs and textures
from radtherm.plant3d.meshgen import (  # noqa: E402
    TEXTURE_FOLDER,
    TEXTURE_KINDS,
    box_uvs,
)


def test_box_uvs_project_on_the_facing_plane() -> None:
    pos = np.array([[1.0, 2.0, 3.0], [1.0, 2.0, 3.0], [1.0, 2.0, 3.0]])
    nrm = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]])
    uv = box_uvs(pos, nrm)
    assert uv.tolist() == [[2.0, 3.0], [1.0, 3.0], [1.0, 2.0]]


def test_lathe_uvs_are_metres_along_the_surface() -> None:
    r, h = 2.0, 5.0
    m = lathe([(r, 0.0), (r, h)], 32)
    assert m.uvs is not None and m.uvs.shape == (len(m.positions), 2)
    assert m.uvs[:, 0].max() == pytest.approx(2.0 * math.pi * r)  # u: arc around the axis
    assert m.uvs[:, 1].max() - m.uvs[:, 1].min() == pytest.approx(h)  # v: along the profile


def test_tube_uvs_follow_the_path() -> None:
    m = tube([(0.0, 0.0, 0.0), (0.0, 0.0, 4.0), (3.0, 0.0, 4.0)], 0.5, 12)
    assert m.uvs is not None
    assert m.uvs[:, 1].max() == pytest.approx(7.0, rel=1e-6)


def test_uvs_survive_transforms_and_merge_fills_missing_ones() -> None:
    textured = cylinder(1.0, 2.0, 16, capped=False)
    plain = Mesh(textured.positions, textured.normals, textured.indices)
    assert plain.uvs is None
    moved = textured.translated((5.0, 0.0, 0.0))
    assert moved.uvs is not None and np.array_equal(moved.uvs, textured.uvs)
    merged = merge([textured, plain])
    assert merged.uvs is not None and len(merged.uvs) == len(merged.positions)
    assert np.array_equal(
        merged.uvs[len(textured.positions) :], box_uvs(plain.positions, plain.normals)
    )
    with pytest.raises(ValueError, match="uvs"):
        Mesh(textured.positions, textured.normals, textured.indices, np.zeros((3, 2)))


def test_textured_material_writes_maps_and_texcoords(tmp_path: Path) -> None:
    mat = Material("rusty", (0.5, 0.4, 0.3, 1.0), 0.7, 0.6, texture="mottled", tile_m=2.0)
    node = MeshNode("pipe", cylinder(1.0, 2.0, 16), mat)
    path = write_glb([node], tmp_path / "t.glb")
    doc = read_glb_json(path)
    (material,) = doc["materials"]  # type: ignore[misc]
    pbr = material["pbrMetallicRoughness"]
    assert pbr["baseColorFactor"] == [1.0, 1.0, 1.0, 1.0]
    assert pbr["metallicFactor"] == 1.0 and pbr["roughnessFactor"] == 1.0
    assert "normalTexture" in material and "occlusionTexture" in material
    uris = sorted(img["uri"] for img in doc["images"])  # type: ignore[attr-defined]
    assert uris == sorted(f"{TEXTURE_FOLDER}/rusty_{k}.png" for k in TEXTURE_KINDS)
    prim = doc["meshes"][0]["primitives"][0]  # type: ignore[index]
    assert "TEXCOORD_0" in prim["attributes"]


def test_untextured_material_keeps_its_factors() -> None:
    mat = Material("glass", (0.6, 0.7, 0.8, 0.3), 0.0, 0.05)
    out = mat.to_gltf()
    assert out["pbrMetallicRoughness"]["baseColorFactor"] == [0.6, 0.7, 0.8, 0.3]  # type: ignore[index]
    assert out["alphaMode"] == "BLEND" and "normalTexture" not in out
