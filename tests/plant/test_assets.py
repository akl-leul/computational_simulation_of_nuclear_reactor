"""Plant 3D assets: manifest, generators, budgets, the build and loading (no GPU needed)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from radtherm.plant3d.assetlib import GENERATORS, LEVELS, MATERIALS, Parts, build_lods
from radtherm.plant3d.assets import (
    STAMP_FILE,
    AssetManifest,
    build_assets,
    default_asset_dir,
    ensure_assets,
    glb_lod_triangles,
    load_asset,
    load_manifest,
    manifest_path,
)
from radtherm.plant3d.meshgen import box, read_glb_json
from radtherm.utils.exceptions import ExportError, PlantConfigError

MANIFEST = load_manifest()
IDS = [a.id for a in MANIFEST.asset]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    folder = tmp_path_factory.mktemp("assets")
    return {b.entry.id: b for b in build_assets(folder)} | {"_dir": folder}


def test_manifest_covers_every_generator() -> None:
    assert sorted(IDS) == sorted(GENERATORS)
    assert len(IDS) == 28


@pytest.mark.parametrize("asset_id", IDS)
def test_lods_within_budget_and_decreasing(asset_id: str, built: dict[str, Any]) -> None:
    b = built[asset_id]
    assert len(b.triangles) == LEVELS
    for tris, cap in zip(b.triangles, b.entry.budget, strict=True):
        assert 0 < tris <= cap
    assert b.triangles[0] > b.triangles[1] > b.triangles[2]
    assert glb_lod_triangles(b.path) == list(b.triangles)  # read back from the file


@pytest.mark.parametrize("asset_id", IDS)
def test_geometry_is_finite_with_unit_normals(asset_id: str) -> None:
    for level in build_lods(asset_id):
        for node in level:
            m = node.mesh
            assert np.isfinite(m.positions).all()
            np.testing.assert_allclose(np.linalg.norm(m.normals, axis=1), 1.0, atol=1e-6)
            assert node.name.split(".")[1] in MATERIALS
            assert node.extras["part"] == node.name.split(".")[0]


def test_moving_parts_present_at_every_lod() -> None:
    for asset_id, part in (("rcp", "rotor"), ("turbine", "rotor"), ("reactor_vessel", "head")):
        for level in build_lods(asset_id):
            assert any(n.name.startswith(f"{part}.") for n in level), (asset_id, part)
    for asset_id in ("containment", "reactor_vessel", "steam_generator", "pressurizer"):
        for level in build_lods(asset_id):
            parts = {n.name.split(".")[0] for n in level}
            assert {"shell", "cutaway"} <= parts, asset_id


def test_fuel_assembly_lod0_has_264_rods_and_25_tubes() -> None:
    lod0 = build_lods("fuel_assembly")[0]
    zirc = [n for n in lod0 if n.name == "static.zircaloy"]
    assert len(zirc) == 1
    # 6-segment open cylinders: 12 triangles each
    assert zirc[0].mesh.triangle_count == (264 + 25) * 12


def test_glb_metadata(built: dict[str, Any]) -> None:
    doc = read_glb_json(built["steam_generator"].path)
    extras = doc["scenes"][0]["extras"]  # type: ignore[index]
    assert extras["id"] == "steam_generator"
    assert extras["illustrative"] is True
    assert extras["switch_m"] == list(MANIFEST.entry("steam_generator").switch_m)


def test_assets_on_disk_small(built: dict[str, Any]) -> None:
    folder: Path = built["_dir"]
    total = sum(p.stat().st_size for p in folder.glob("*.glb"))
    assert total < 300e6  # PLAN §6 budget; generated assets are far smaller
    assert json.loads((folder / STAMP_FILE).read_text(encoding="utf-8"))["assets"] == sorted(IDS)


def test_ensure_assets_builds_once_and_rebuilds_when_stale(tmp_path: Path) -> None:
    folder = ensure_assets(tmp_path / "cache")
    glb = folder / "crdm.glb"
    first = glb.stat().st_mtime_ns
    assert ensure_assets(folder) == folder
    assert glb.stat().st_mtime_ns == first  # up to date: not rebuilt
    (folder / STAMP_FILE).write_text("{}", encoding="utf-8")
    ensure_assets(folder)
    assert json.loads((folder / STAMP_FILE).read_text(encoding="utf-8")) != {}
    glb.unlink()
    ensure_assets(folder)
    assert glb.is_file()


def test_partial_build_writes_no_stamp(tmp_path: Path) -> None:
    out = build_assets(tmp_path, ids=["crdm"])
    assert [b.entry.id for b in out] == ["crdm"]
    assert not (tmp_path / STAMP_FILE).exists()
    with pytest.raises(PlantConfigError, match="no asset"):
        build_assets(tmp_path, ids=["nope"])


def test_default_dir_is_per_user() -> None:
    assert default_asset_dir().name == "plant-assets"


def _manifest_data() -> dict[str, Any]:
    with manifest_path().open("rb") as fh:
        return tomllib.load(fh)


@pytest.mark.parametrize(
    ("edit", "fragment"),
    [
        (lambda d: d["asset"][0].update(id="nope"), "no generator"),
        (lambda d: d["asset"][0].update(budget=[1, 2, 3]), "budgets must decrease"),
        (lambda d: d["asset"][0].update(switch_m=[10, 5, 20]), "switch distances"),
        (lambda d: d["asset"].append(dict(d["asset"][1])), "duplicate"),
        (lambda d: d["asset"].pop(), "without a manifest entry"),
        (lambda d: d["asset"][0].update(zone="moon"), "zone"),
    ],
)
def test_manifest_validation(tmp_path: Path, edit: Any, fragment: str) -> None:
    import tomli_w

    data = _manifest_data()
    edit(data)
    path = tmp_path / "m.toml"
    path.write_bytes(tomli_w.dumps(data).encode("utf-8"))
    with pytest.raises(PlantConfigError) as info:
        load_manifest(path)
    assert any(fragment in p for p in info.value.problems), info.value.problems


def test_manifest_unreadable(tmp_path: Path) -> None:
    with pytest.raises(PlantConfigError, match="cannot read"):
        load_manifest(tmp_path / "missing.toml")
    with pytest.raises(KeyError):
        MANIFEST.entry("nope")
    assert isinstance(MANIFEST, AssetManifest)


def test_parts_reject_unknown_material() -> None:
    with pytest.raises(KeyError, match="material"):
        Parts().add(box((1, 1, 1)), "unobtainium")


def test_lod_count_error(tmp_path: Path) -> None:
    from radtherm.plant3d.meshgen import Material, MeshNode, write_glb

    flat = write_glb([MeshNode("x", box((1, 1, 1)), Material("m"))], tmp_path / "flat.glb")
    with pytest.raises(ExportError, match="not a LOD group"):
        glb_lod_triangles(flat)


def test_every_asset_loads_in_panda3d_as_lod_node(built: dict[str, Any]) -> None:
    """Loading needs no window: Panda3D's loader + panda3d-gltf only."""
    pytest.importorskip("panda3d")
    pytest.importorskip("gltf")
    from direct.showbase.Loader import Loader
    from panda3d.core import LODNode

    loader = Loader(None)
    for asset_id in IDS:
        b = built[asset_id]
        holder = load_asset(loader, b.path, b.entry)
        node = holder.node()
        assert isinstance(node, LODNode)
        assert node.getNumSwitches() == LEVELS
        assert [node.getOut(i) for i in range(LEVELS)] == [0.0, *b.entry.switch_m[:2]]
        assert [node.getIn(i) for i in range(LEVELS)] == list(b.entry.switch_m)
        assert holder.getTag("asset") == asset_id
        holder.removeNode()
