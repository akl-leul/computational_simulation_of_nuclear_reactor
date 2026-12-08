"""The plant asset manifest, the asset build and loading assets with LOD switching.

``configs/plant/assets/manifest.toml`` lists every asset (id, triangle budgets, LOD switch
distances). :func:`build_assets` runs the generators of :mod:`radtherm.plant3d.assetlib` and
writes one ``<id>.glb`` per asset with groups ``lod0`` … ``lod2``. Generated files are never
committed: :func:`ensure_assets` (re)builds them into a cache folder when the stamp is missing or
stale. :func:`load_asset` (Panda3D) turns the groups into a ``LODNode``.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import json
import logging
import time
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from radtherm.plant3d.assetlib import GENERATORS, LEVELS, MATERIALS, build_lods
from radtherm.plant3d.meshgen import TEXTURE_FOLDER, read_glb_json, write_lod_glb
from radtherm.plant3d.textures import DEFAULT_SIZE as TEXTURE_SIZE
from radtherm.plant3d.textures import write_texture_set
from radtherm.utils import paths
from radtherm.utils.exceptions import ExportError, PlantConfigError
from radtherm.version import __version__

TEXTURE_ANISOTROPY = 8
"""Anisotropic filtering degree of the asset textures (grazing views of floors, walls)."""

__all__ = [
    "AssetEntry",
    "AssetManifest",
    "BuiltAsset",
    "bam_path",
    "build_assets",
    "default_asset_dir",
    "ensure_assets",
    "glb_lod_triangles",
    "load_asset",
    "load_manifest",
    "manifest_path",
]

_log = logging.getLogger(__name__)

STAMP_FILE = "stamp.json"
ASSET_CACHE_DIR = "plant-assets"
Zone = Literal["site", "containment", "vessel", "assembly", "turbine_hall", "control_room", "any"]


class AssetEntry(BaseModel):
    """One asset of the manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    title: str
    zone: Zone
    budget: tuple[int, int, int]
    switch_m: tuple[float, float, float]
    instanced: bool = False
    description: str

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.id not in GENERATORS:
            raise ValueError(f"no generator for asset {self.id!r}")
        if not self.budget[0] > self.budget[1] > self.budget[2] > 0:
            raise ValueError(f"{self.id}: budgets must decrease from LOD0 to LOD2 and be > 0")
        if not 0.0 < self.switch_m[0] < self.switch_m[1] < self.switch_m[2]:
            raise ValueError(f"{self.id}: switch distances must increase and be > 0")
        return self


class AssetManifest(BaseModel):
    """The whole manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    generator_version: int = Field(ge=1)
    asset: tuple[AssetEntry, ...]

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids = [a.id for a in self.asset]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate asset ids: {', '.join(dupes)}")
        missing = sorted(set(GENERATORS) - set(ids))
        if missing:
            raise ValueError(f"generators without a manifest entry: {', '.join(missing)}")
        return self

    def entry(self, asset_id: str) -> AssetEntry:
        """The entry of ``asset_id``.

        Raises:
            KeyError: For an unknown id.
        """
        for a in self.asset:
            if a.id == asset_id:
                return a
        raise KeyError(asset_id)


@dataclass(frozen=True)
class BuiltAsset:
    """A written asset and its measured triangle counts per LOD."""

    entry: AssetEntry
    path: Path
    triangles: tuple[int, ...]
    draws: tuple[int, ...]


def manifest_path() -> Path:
    """The bundled manifest."""
    return paths.configs_dir() / "plant" / "assets" / "manifest.toml"


def load_manifest(path: Path | None = None) -> AssetManifest:
    """Read and validate the manifest.

    Raises:
        PlantConfigError: If it cannot be read or does not validate.
    """
    src = path or manifest_path()
    try:
        with src.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise PlantConfigError(f"cannot read the asset manifest {src}: {exc}") from exc
    try:
        return AssetManifest.model_validate(data)
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(p) for p in e['loc']) or 'manifest'}: "
            f"{str(e['msg']).removeprefix('Value error, ')}"
            for e in exc.errors(include_url=False)
        ]
        raise PlantConfigError(f"Invalid asset manifest {src}", problems=problems) from exc


def default_asset_dir() -> Path:
    """Per-user cache folder for generated assets (not created here)."""
    return paths.user_data_dir() / ASSET_CACHE_DIR


def _stamp(manifest: AssetManifest) -> dict[str, object]:
    return {
        "radtherm": __version__,
        "generator_version": manifest.generator_version,
        "texture_size": TEXTURE_SIZE,
        "assets": sorted(a.id for a in manifest.asset),
    }


def build_assets(
    out_dir: Path,
    manifest: AssetManifest | None = None,
    ids: Iterable[str] | None = None,
    texture_size: int = TEXTURE_SIZE,
) -> list[BuiltAsset]:
    """Generate assets into ``out_dir`` and write the stamp.

    Args:
        out_dir: Destination folder (created).
        manifest: The manifest (default: the bundled one).
        ids: Only these assets (default: all; the stamp is written only for a full build).
        texture_size: Edge of the generated texture maps (px).

    Raises:
        PlantConfigError: For an unknown id or an invalid manifest.
        ExportError: If a file cannot be written.
    """
    man = manifest or load_manifest()
    wanted = list(ids) if ids is not None else [a.id for a in man.asset]
    built = []
    used: set[str] = set()
    t0 = time.perf_counter()
    for asset_id in wanted:
        try:
            entry = man.entry(asset_id)
        except KeyError:
            raise PlantConfigError(f"no asset {asset_id!r} in the manifest") from None
        lods = build_lods(asset_id)
        used.update(n.material.name for level in lods for n in level)
        tris = tuple(sum(n.mesh.triangle_count for n in level) for level in lods)
        extras: dict[str, object] = {
            "id": entry.id,
            "title": entry.title,
            "switch_m": list(entry.switch_m),
            "budget": list(entry.budget),
            "triangles": list(tris),
            "generator_version": man.generator_version,
            "illustrative": True,
        }
        path = write_lod_glb(lods, out_dir / f"{asset_id}.glb", extras=extras)
        built.append(BuiltAsset(entry, path, tris, tuple(len(level) for level in lods)))
    for name in sorted(used):
        mat = MATERIALS[name]
        if mat.texture is not None:
            write_texture_set(mat, out_dir / TEXTURE_FOLDER, texture_size)
    if ids is None:
        try:
            (out_dir / STAMP_FILE).write_text(json.dumps(_stamp(man)), encoding="utf-8")
        except OSError as exc:
            raise ExportError(f"could not write the asset stamp in {out_dir}: {exc}") from exc
    _log.info(
        "built %d plant assets in %.2f s into %s", len(built), time.perf_counter() - t0, out_dir
    )
    return built


def ensure_assets(out_dir: Path | None = None, manifest: AssetManifest | None = None) -> Path:
    """The asset folder, (re)built if its stamp is missing or stale.

    Raises:
        PlantConfigError: For an invalid manifest.
        ExportError: If the assets cannot be written.
    """
    folder = out_dir or default_asset_dir()
    man = manifest or load_manifest()
    stamp = folder / STAMP_FILE
    try:
        current = json.loads(stamp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        current = None
    if current != _stamp(man) or any(not (folder / f"{a.id}.glb").is_file() for a in man.asset):
        build_assets(folder, man)
    return folder


def glb_lod_triangles(path: Path) -> list[int]:
    """Triangles per ``lodN`` group of a written asset (read back from the file).

    Raises:
        ExportError: If the file is not a glTF binary with LOD groups.
    """
    doc: dict[str, Any] = read_glb_json(path)
    nodes: list[dict[str, Any]] = doc["nodes"]
    accessors: list[dict[str, Any]] = doc["accessors"]
    meshes: list[dict[str, Any]] = doc["meshes"]
    roots: Sequence[int] = doc["scenes"][0]["nodes"]
    out = []
    for r in roots:
        group = nodes[r]
        if not str(group.get("name", "")).startswith("lod"):
            raise ExportError(f"{path}: root node {group.get('name')!r} is not a LOD group")
        count = 0
        for c in group.get("children", []):
            for prim in meshes[nodes[c]["mesh"]]["primitives"]:
                count += int(accessors[prim["indices"]]["count"]) // 3
        out.append(count)
    return out


def bam_path(glb: Path) -> Path:
    """The Panda3D model cache of a ``.glb`` (same folder, ``.bam`` suffix)."""
    return glb.with_suffix(".bam")


def _load_cached(loader: Any, path: Path) -> Any:
    """Load ``path`` from its ``.bam`` cache, or convert the ``.glb`` and write the cache.

    The glTF converter computes tangents in Python (about 0.1 s per asset); a ``.bam`` file is
    Panda3D's own format and loads in milliseconds. The cache is used only while it is newer than
    its ``.glb`` (a rebuilt asset invalidates it). Texture paths in it are stored relative to the
    folder (Panda3D's default ``bam-texture-mode``). Failing to write it is not an error.
    """
    from panda3d.core import Filename

    bam = bam_path(path)
    if bam.is_file() and bam.stat().st_mtime >= path.stat().st_mtime:
        model = loader.loadModel(Filename.fromOsSpecific(str(bam)), noCache=True)
        if model is not None and not model.isEmpty():
            return model
        _log.warning("model cache %s is unreadable; converting %s again", bam.name, path.name)
    model = loader.loadModel(Filename.fromOsSpecific(str(path)), noCache=True)
    if model is None or model.isEmpty():
        raise ExportError(f"Panda3D could not load {path}")
    if not model.writeBamFile(Filename.fromOsSpecific(str(bam))):
        _log.warning("could not write the model cache %s", bam)
    return model


def load_asset(loader: Any, path: Path, entry: AssetEntry) -> Any:
    """Load a ``.glb`` and return a NodePath holding a ``LODNode`` (Panda3D).

    The ``lodN`` group is shown from ``switch_m[N-1]`` (0 for LOD0) out to ``switch_m[N]``.

    Raises:
        ExportError: If Panda3D cannot load the file or it lacks the LOD groups.
    """
    from panda3d.core import LODNode, NodePath, SamplerState

    model = _load_cached(loader, path)
    lod = LODNode(f"{entry.id}_lod")
    holder = NodePath(lod)
    near = 0.0
    for i in range(LEVELS):
        group = model.find(f"**/lod{i}")
        if group.isEmpty():
            raise ExportError(f"{path} has no lod{i} group")
        group.reparentTo(holder)
        lod.addSwitch(entry.switch_m[i], near)
        near = entry.switch_m[i]
    for tex in holder.findAllTextures():  # trilinear + anisotropic: no shimmer at a distance
        tex.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        tex.setAnisotropicDegree(TEXTURE_ANISOTROPY)
    holder.setTag("asset", entry.id)
    return holder
